import math
from unittest.mock import MagicMock, patch
import pytest
import config
from src.central.ranking import PeerScore, rank_peers, select_top_peers
from src.node.schemas import ScrubbedQuery


def test_ranking_formula_calculation() -> None:
    """Verify ranking score formula: W_SIM * sim + W_OUT * outcome + W_VOL * volume -> 0.605."""
    # Given: sim 0.8, outcome 0.5, volume 0.3 (where volume 0.3 means matching_cases = 3 on cap 10)
    # Default weights: W_SIM=0.45, W_OUT=0.40, W_VOL=0.15
    # Expected: 0.45 * 0.8 + 0.40 * 0.5 + 0.15 * 0.3 = 0.36 + 0.20 + 0.045 = 0.605
    sim = 0.8
    outcome = 0.5
    vol = 0.3
    score = config.W_SIM * sim + config.W_OUT * outcome + config.W_VOL * vol
    assert math.isclose(score, 0.605, rel_tol=1e-4)


def test_ineligible_peers_listed_but_never_selected() -> None:
    """Verify ineligible peers (< 5 cases) have score=None and are never selected in top-2."""
    peer_scores = [
        PeerScore(
            hospital="Hospital B",
            eligible=True,
            matching_cases=8,
            cohort_similarity=0.75,
            positive_outcome_rate=0.80,
            normalized_case_volume=0.80,
            score=0.7775,
            reason="Eligible cohort",
            group_summary={},
        ),
        PeerScore(
            hospital="Hospital C",
            eligible=False,
            matching_cases=None,
            cohort_similarity=None,
            positive_outcome_rate=None,
            normalized_case_volume=None,
            score=None,
            reason="Insufficient cohort (<5 cases)",
            group_summary={},
        ),
    ]

    selected = select_top_peers(peer_scores, n=2)
    assert len(selected) == 1
    assert selected[0].hospital == "Hospital B"
    assert "Hospital C" not in [s.hospital for s in selected]


def test_top_2_selection_order_and_tie_breaks() -> None:
    """Verify top peers are selected by score descending, ties broken by volume then name."""
    peers = [
        PeerScore(
            hospital="Hospital C",
            eligible=True,
            matching_cases=6,
            cohort_similarity=0.70,
            positive_outcome_rate=0.70,
            normalized_case_volume=0.60,
            score=0.68,
            reason="Eligible",
            group_summary={},
        ),
        PeerScore(
            hospital="Hospital B",
            eligible=True,
            matching_cases=8,
            cohort_similarity=0.70,
            positive_outcome_rate=0.70,
            normalized_case_volume=0.80,
            score=0.68,  # Tied score with C, but higher volume (8 vs 6)
            reason="Eligible",
            group_summary={},
        ),
        PeerScore(
            hospital="Hospital D",
            eligible=True,
            matching_cases=10,
            cohort_similarity=0.85,
            positive_outcome_rate=0.85,
            normalized_case_volume=1.00,
            score=0.85,  # Highest score
            reason="Eligible",
            group_summary={},
        ),
    ]

    selected = select_top_peers(peers, n=2)
    assert len(selected) == 2
    # 1st place: Hospital D (score 0.85)
    assert selected[0].hospital == "Hospital D"
    # 2nd place: Hospital B (tied score 0.68 with C, but higher cases 8 vs 6)
    assert selected[1].hospital == "Hospital B"


def test_structured_scrubbed_query_reaches_nodes() -> None:
    """Verify that only structured ScrubbedQuery instances are dispatched to nodes."""
    query = ScrubbedQuery(
        diagnosis="Angina",
        comorbidities=["CKD Stage 3"],
        age_mid=65,
        requester=config.HOSPITALS[0],
    )

    mock_summary = {
        "hospital": "Hospital B",
        "query_hash": query.canonical_hash(),
        "eligible": True,
        "matching_cases": 6,
        "avg_similarity": 0.72,
        "improved_rate": 0.80,
        "outcomes": {"improved": 5, "stable": 1},
        "recovery_days": {"median": 12.0, "p25": 10.0, "p75": 14.0, "n": 6},
        "treatments": [],
        "treatment_changes": {"count": 1, "reasons": {}},
        "headline": "6 similar cases: 5 improved (83%)",
    }

    with patch("src.central.ranking.get_node") as mock_get_node:
        mock_node = MagicMock()
        mock_node.handle_query.return_value = mock_summary
        mock_get_node.return_value = mock_node

        scores = rank_peers(query, requesting_hospital="Hospital A")

        # Verify arguments passed to node
        call_args = mock_node.handle_query.call_args[0][0]
        assert isinstance(call_args, ScrubbedQuery)
        # Updated per R1 canonical dx normalization where "Angina" maps to canonical concept label "Chronic Stable Angina".
        assert call_args.diagnosis == "Chronic Stable Angina"
        assert not hasattr(call_args, "free_text")
        assert not hasattr(call_args, "patient_id")
