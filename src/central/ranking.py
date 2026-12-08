from dataclasses import dataclass
import re
from typing import Any, Optional, Union
import config
from src.node.node import get_node
from src.node.schemas import ScrubbedQuery, validate_group_summary


def _cases_to_effective_n(cases: Optional[Union[int, str]]) -> float:
    """Convert matching_cases (numeric or band) into an effective cohort size float."""
    if cases is None:
        return 0.0
    if isinstance(cases, str):
        if "2-4" in cases:
            return 3.0
        if "5-9" in cases:
            return 7.0
        nums = re.findall(r"\d+", cases)
        return float(nums[0]) if nums else 5.0
    return float(cases)


@dataclass
class PeerScore:
    """Evaluated peer hospital cohort similarity, outcome rate, and composite ranking score."""

    hospital: str
    eligible: bool
    matching_cases: Optional[Union[int, str]]
    cohort_similarity: Optional[float]
    positive_outcome_rate: Optional[float]
    normalized_case_volume: Optional[float]
    score: Optional[float]
    reason: str
    group_summary: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """Convert PeerScore instance to dictionary."""
        return {
            "hospital": self.hospital,
            "eligible": self.eligible,
            "matching_cases": self.matching_cases,
            "cohort_similarity": self.cohort_similarity,
            "positive_outcome_rate": self.positive_outcome_rate,
            "normalized_case_volume": self.normalized_case_volume,
            "score": self.score,
            "reason": self.reason,
            "group_summary": self.group_summary,
        }

    @classmethod
    def from_group_summary(cls, summary: dict[str, Any]) -> "PeerScore":
        """Compute ranking score and PeerScore from a GroupSummary dictionary."""
        eligible = bool(summary.get("eligible", False))
        cases = summary.get("matching_cases")
        sim = summary.get("avg_similarity")
        outcome = summary.get("outcome_lcb")
        if outcome is None:
            outcome = summary.get("improved_rate")

        if not eligible or cases is None or sim is None:
            return cls(
                hospital=summary.get("hospital", "Unknown"),
                eligible=False,
                matching_cases=None,
                cohort_similarity=None,
                positive_outcome_rate=None,
                normalized_case_volume=None,
                score=None,
                reason=summary.get("headline") or (f"Insufficient cohort (<{config.K_MIN_SHARE} cases)" if not eligible else "Incomplete cohort data"),
                group_summary=summary,
            )

        effective_n = _cases_to_effective_n(cases)
        vol_norm = min(1.0, effective_n / float(config.VOLUME_CAP))
        if outcome is not None:
            outcome_val = float(outcome)
            composite_score = round(
                config.W_SIM * float(sim)
                + config.W_OUT * outcome_val
                + config.W_VOL * vol_norm,
                4,
            )
            pos_outcome = round(outcome_val, 4)
        else:
            # When outcomes are withheld for small cohorts (n < 5 in DEMO_MODE),
            # rank primarily on cohort similarity and normalized volume
            composite_score = round(
                config.W_SIM * float(sim)
                + config.W_OUT * 0.5
                + config.W_VOL * vol_norm,
                4,
            )
            pos_outcome = None

        return cls(
            hospital=summary.get("hospital", "Unknown"),
            eligible=True,
            matching_cases=cases,
            cohort_similarity=round(float(sim), 4),
            positive_outcome_rate=pos_outcome,
            normalized_case_volume=round(vol_norm, 4),
            score=composite_score,
            reason="Eligible cohort",
            group_summary=summary,
        )


def rank_peers(
    query: ScrubbedQuery,
    requesting_hospital: str,
    session_token: Optional[str] = None,
) -> list[PeerScore]:
    """Query all peer nodes, validate schemas, and calculate federated ranking scores."""
    scores: list[PeerScore] = []
    req_node = get_node(requesting_hospital)

    # Obtain signature from requesting node
    try:
        sig, ts, nonce = req_node.sign_query(query, session_token=session_token)
    except Exception:
        sig, ts, nonce = None, None, None

    for hospital_name in config.HOSPITALS:
        if hospital_name == requesting_hospital:
            continue

        node = get_node(hospital_name)
        # Send standardized structured ScrubbedQuery with Ed25519 signature
        try:
            raw_summary = node.handle_query(
                query, signature=sig, ts=ts, nonce=nonce
            )
        except Exception:
            raw_summary = {
                "hospital": hospital_name,
                "query_hash": query.canonical_hash(),
                "eligible": False,
                "matching_cases": None,
                "headline": "Peer query rejected or unavailable",
            }

        # Validate adherence to GroupSummary whitelist contract
        validate_group_summary(raw_summary)

        score_obj = PeerScore.from_group_summary(raw_summary)
        scores.append(score_obj)

    return scores


def select_top_peers(
    scores: list[PeerScore], n: int = config.TOP_PEERS
) -> list[PeerScore]:
    """Select up to n top-scoring eligible peers sorted by score desc, volume desc, and name asc."""
    eligible_peers = [s for s in scores if s.eligible and s.score is not None]

    # Ineligible peers are never selected
    sorted_peers = sorted(
        eligible_peers,
        key=lambda x: (
            -(x.score or 0.0),
            -_cases_to_effective_n(x.matching_cases),
            x.hospital,
        ),
    )
    return sorted_peers[:n]
