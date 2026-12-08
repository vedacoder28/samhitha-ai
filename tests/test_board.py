import re
from typing import Any
import pytest
import config
from src.central.chat.board import build_board
from src.central.chat.state import ConversationState, Turn
from src.central.chat.orchestrator import handle_message
from src.central.public.pubmed import PubmedDoc
from src.node.schemas import validate_group_summary
from src.ui.components import board_column, peer_card, literature_card


def _sample_local_summary() -> dict[str, Any]:
    return {
        "hospital": config.HOSPITALS[0],
        "query_hash": "abc12345",
        "eligible": True,
        "matching_cases": 14,
        "avg_similarity": 0.88,
        "improved_rate": 0.714,
        "treatments": [{"drug": "Metoprolol", "cases": 10, "improved": 8}],
        "recovery_days": {"median": 12.0, "p25": 8.0, "p75": 16.0, "n": 14},
        "headline": "14 similar cases: 10 improved (71%); median recovery 12 days",
        "local_cases": [
            {
                "patient_id": f"P00{i}",
                "headline": f"Patient {i} Case",
                "badges": "Cardiology | eGFR: 45-59",
                "similarity": 0.92 - (i * 0.05),
            }
            for i in range(5)  # 5 cases, board must truncate to max 3
        ],
    }


def _sample_peer_summaries() -> list[dict[str, Any]]:
    return [
        {
            "hospital": config.HOSPITALS[1],
            "query_hash": "peerhash1",
            "eligible": True,
            "matching_cases": "5-9",
            "avg_similarity": 0.91,
            "outcome_lcb": 0.52,
            "rate_band": "High >70%",
            "outcomes": {"improved": "Suppressed", "unresponsive": "Suppressed"},
            "recovery_days": {},
            "treatments": [{"drug": "Metoprolol", "cases": "5-9", "improved": "Suppressed", "rate_band": "High >70%"}],
            "treatment_changes": {"count": "<3", "reasons": {}},
            "headline": "5-9 similar cases: High >70% improved; recovery time withheld; most used: Metoprolol (5-9 cases); treatment changed in <3 cases.",
        },
        {
            "hospital": config.HOSPITALS[2],
            "query_hash": "peerhash2",
            "eligible": False,
            "matching_cases": None,
            "avg_similarity": None,
            "outcome_lcb": None,
            "rate_band": None,
            "outcomes": None,
            "recovery_days": None,
            "treatments": [],
            "treatment_changes": {"count": 0, "reasons": {}},
            "headline": "Cohort size below sharing threshold (<5 cases)",
        },
    ]


def _sample_peer_ranking() -> list[dict[str, Any]]:
    return [
        {
            "hospital": config.HOSPITALS[1],
            "score": 0.8123,
            "eligible": True,
            "matching_cases": "5-9",
            "reason": "Eligible cohort",
            "group_summary": _sample_peer_summaries()[0],
        },
        {
            "hospital": config.HOSPITALS[2],
            "score": None,
            "eligible": False,
            "matching_cases": None,
            "reason": "Insufficient cohort (<5 cases)",
            "group_summary": _sample_peer_summaries()[1],
        },
    ]


def _sample_pubmed_docs() -> list[dict[str, Any]]:
    return [
        {
            "pmid": "31000001",
            "title": "Clinical Efficacy of Beta Blockers in Angina",
            "journal": "Lancet Cardiology",
            "year": "2023",
            "abstract": "A" * 500,  # 500 chars to test 300 char truncation
            "url": "https://pubmed.ncbi.nlm.nih.gov/31000001/",
        },
        {
            "pmid": "31000002",
            "title": "Treatment Strategies for Angina Comorbid with CKD",
            "journal": "JACC",
            "year": "2024",
            "abstract": "Short abstract under 300 chars.",
            "url": "https://pubmed.ncbi.nlm.nih.gov/31000002/",
        },
    ]


def _sample_medquad_docs() -> list[dict[str, Any]]:
    return [
        {
            "id": "MQ-001",
            "question": "What are the common medical treatments for chronic angina?",
            "answer": "B" * 450,  # 450 chars to test 300 char truncation
            "url": "https://medlineplus.gov/angina.html",
        }
    ]


# ---------------------------------------------------------------------------
# Test 1: Three sections, local max 3 cases, peers sorted and capped at TOP_PEERS
# ---------------------------------------------------------------------------
def test_build_board_returns_three_sections_and_limits() -> None:
    board = build_board(
        local_summary=_sample_local_summary(),
        peer_ranking=_sample_peer_ranking(),
        peer_summaries=_sample_peer_summaries(),
        pubmed_docs=_sample_pubmed_docs(),
        medquad_docs=_sample_medquad_docs(),
        status_info={"pubmed": "ok", "medquad": "ok"},
    )
    assert set(board.keys()) == {"local", "peers", "public"}
    assert len(board["local"]["cases"]) <= 3
    assert len(board["local"]["cases"]) == 3  # Truncated from 5 to 3

    # Peers: eligible first, then ineligible
    peers = board["peers"]
    assert len(peers) >= 1
    eligible_peers = [p for p in peers if p["eligible"]]
    assert len(eligible_peers) <= config.TOP_PEERS
    assert peers[0]["eligible"] is True
    assert peers[0]["rank"] == 1
    assert peers[0]["score"] == 0.8123


# ---------------------------------------------------------------------------
# Test 2: Ineligible peer has no numeric fields, strings preserved
# ---------------------------------------------------------------------------
def test_ineligible_peer_has_no_numerics_and_strings_preserved() -> None:
    board = build_board(
        local_summary=_sample_local_summary(),
        peer_ranking=_sample_peer_ranking(),
        peer_summaries=_sample_peer_summaries(),
        pubmed_docs=_sample_pubmed_docs(),
        medquad_docs=_sample_medquad_docs(),
        status_info={"pubmed": "ok", "medquad": "ok"},
    )
    ineligible = next(p for p in board["peers"] if not p["eligible"])
    assert ineligible["score"] is None
    assert ineligible["rank"] is None
    assert ineligible["empty_reason"] is not None
    assert "Insufficient" in ineligible["empty_reason"] or "<5" in ineligible["empty_reason"]

    # In eligible peer: band and "Suppressed" remain strings
    eligible = board["peers"][0]
    pub = eligible["published"]
    assert isinstance(pub["matching_cases"], str)
    assert pub["matching_cases"] == "5-9"
    assert pub["outcomes"]["improved"] == "Suppressed"


# ---------------------------------------------------------------------------
# Test 3: No forbidden case-level keys in peers; validate_group_summary passes
# ---------------------------------------------------------------------------
def test_no_patient_id_in_peers_and_validate_group_summary() -> None:
    board = build_board(
        local_summary=_sample_local_summary(),
        peer_ranking=_sample_peer_ranking(),
        peer_summaries=_sample_peer_summaries(),
        pubmed_docs=_sample_pubmed_docs(),
        medquad_docs=_sample_medquad_docs(),
        status_info={"pubmed": "ok", "medquad": "ok"},
    )
    forbidden = {"patient_id", "case_id", "local_cases", "pii", "name", "dob", "ssn"}

    def check_no_forbidden(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                assert k.lower() not in forbidden, f"Forbidden key '{k}' leaked into peer board section"
                check_no_forbidden(v)
        elif isinstance(obj, list):
            for item in obj:
                check_no_forbidden(item)

    check_no_forbidden(board["peers"])
    for p in board["peers"]:
        validate_group_summary(p["published"])


# ---------------------------------------------------------------------------
# Test 4: Public section status and 300 char excerpt truncation
# ---------------------------------------------------------------------------
def test_public_section_offline_status_and_excerpt_limit() -> None:
    board_offline = build_board(
        local_summary=_sample_local_summary(),
        peer_ranking=_sample_peer_ranking(),
        peer_summaries=_sample_peer_summaries(),
        pubmed_docs=[],
        medquad_docs=[],
        status_info={"pubmed": "offline", "medquad": "not_indexed"},
    )
    pub = board_offline["public"]
    assert pub["status"]["pubmed"] == "offline"
    assert pub["status"]["medquad"] == "not_indexed"
    assert pub["empty_reason"] is not None

    board_ok = build_board(
        local_summary=_sample_local_summary(),
        peer_ranking=_sample_peer_ranking(),
        peer_summaries=_sample_peer_summaries(),
        pubmed_docs=_sample_pubmed_docs(),
        medquad_docs=_sample_medquad_docs(),
        status_info={"pubmed": "ok", "medquad": "ok"},
    )
    for doc in board_ok["public"]["pubmed"]:
        assert len(doc["excerpt"]) <= 300
    for doc in board_ok["public"]["medquad"]:
        assert len(doc["excerpt"]) <= 300


# ---------------------------------------------------------------------------
# Test 5: summary_line contains only numbers present in the published data
# ---------------------------------------------------------------------------
def test_summary_line_contains_only_published_numbers() -> None:
    board = build_board(
        local_summary=_sample_local_summary(),
        peer_ranking=_sample_peer_ranking(),
        peer_summaries=_sample_peer_summaries(),
        pubmed_docs=_sample_pubmed_docs(),
        medquad_docs=_sample_medquad_docs(),
        status_info={"pubmed": "ok", "medquad": "ok"},
    )
    # Check local summary_line
    loc_line = board["local"]["summary_line"]
    loc_nums = [int(n) for n in re.findall(r"\b\d+\b", loc_line)]
    # All numbers in summary_line must exist in matching_cases, pct, or median
    allowed_loc = {14, 71, 12}
    for n in loc_nums:
        assert n in allowed_loc, f"Number {n} in local summary_line '{loc_line}' was not in published source"

    # Check peer summary_line
    peer_line = board["peers"][0]["summary_line"]
    peer_nums = [int(n) for n in re.findall(r"\b\d+\b", peer_line)]
    for n in peer_nums:
        assert n in {5, 9, 70}, f"Number {n} in peer summary_line '{peer_line}' was not in published source"


# ---------------------------------------------------------------------------
# Test 6: no_response turns have board is None; public_only has empty local/peers
# ---------------------------------------------------------------------------
def test_turn_board_integration_no_response_and_public_only(temp_data_dir: Any) -> None:
    # 1. Non-clinical intent (greeting)
    state = ConversationState()
    turn_greet = handle_message("hello doctor", state=state, hospital=config.HOSPITALS[0])
    assert turn_greet.board is None

    # 2. Public-only turn
    board_pub_only = build_board(
        local_summary=None,
        peer_ranking=[],
        peer_summaries=[],
        pubmed_docs=_sample_pubmed_docs(),
        medquad_docs=_sample_medquad_docs(),
        status_info={"pubmed": "ok", "medquad": "ok"},
    )
    assert board_pub_only["local"]["empty_reason"] is not None
    assert board_pub_only["local"]["matching_cases"] is None
    assert len(board_pub_only["peers"]) == 0 or all(not p["eligible"] for p in board_pub_only["peers"])
    assert len(board_pub_only["public"]["pubmed"]) > 0


# ---------------------------------------------------------------------------
# Test 7: components.py helpers return strings with expected CSS and handle empty input
# ---------------------------------------------------------------------------
def test_components_helpers_return_valid_html_and_handle_empty() -> None:
    col_html = board_column(
        title="Your Hospital",
        icon="🏥",
        accent="blue",
        count="14 cases",
        summary="14 similar cases; 71% improved",
        body_html="<div class='card'>Content</div>",
    )
    assert isinstance(col_html, str)
    assert "board-col" in col_html
    assert "Your Hospital" in col_html
    assert "accent-blue" in col_html

    # Empty inputs should not crash
    assert isinstance(board_column("", "", "", "", "", ""), str)

    p_card = peer_card(
        hospital="MS Ramaiah Hospital",
        rank=1,
        score=0.81,
        eligible=True,
        headline="5-9 similar cases: High >70% improved",
        treatment_rows=[("Metoprolol", "5-9", "withheld")],
        tag="[Peer: MS Ramaiah Hospital - Cohort #abc]",
    )
    assert isinstance(p_card, str)
    assert "peer-card" in p_card
    assert "MS Ramaiah Hospital" in p_card
    assert "withheld" in p_card

    lit_card = literature_card(
        source_type="pubmed",
        title="Clinical Study of Beta Blockers",
        subtitle="Lancet Cardiology, 2023",
        excerpt="Study on efficacy...",
        tag="[PubMed - PMID 31000001]",
        url="https://pubmed.ncbi.nlm.nih.gov/31000001/",
    )
    assert isinstance(lit_card, str)
    assert "lit-card" in lit_card
    assert "PMID 31000001" in lit_card


# ---------------------------------------------------------------------------
# Test 8: AST isolation and string literal tests pass
# ---------------------------------------------------------------------------
def test_ast_isolation_and_string_literals_still_pass() -> None:
    from tests.test_isolation import test_ast_scan_central_and_ui_module_boundaries, test_string_literal_scan_central_and_ui
    test_ast_scan_central_and_ui_module_boundaries()
    test_string_literal_scan_central_and_ui()
