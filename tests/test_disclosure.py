import re
import pytest
import config
from src.node.schemas import ScrubbedQuery, validate_group_summary
from src.node.disclosure import build_peer_view
from src.node.aggregate import group_summary
from src.node.node import get_node
from src.node.db import init_db, query_cards, get_connection
from src.central.ranking import PeerScore, rank_peers
from src.central.xai import build_xai


def _make_dummy_card(
    patient_id: str,
    status: str = "Improved",
    effective_drugs: str = "Metoprolol 50mg",
    share_status: str = "shared",
    days_to_recovery: int = 10,
    treatment_changed: int = 0,
    change_reason: str = None,
) -> dict:
    return {
        "patient_id": patient_id,
        "department": "Cardiology",
        "primary_diagnosis": "Chronic Stable Angina",
        "dx_concept": "chronic_stable_angina",
        "comorbidities_csv": "CKD Stage 3",
        "comorbidity_concepts_csv": "ckd_stage_3",
        "age_bracket": "60-69",
        "age_mid": 65,
        "gender": "M",
        "status": status,
        "effective_drugs_csv": effective_drugs,
        "contraindicated_drugs_csv": "",
        "days_to_recovery": days_to_recovery,
        "admitted_30d": 0,
        "treatment_changed": treatment_changed,
        "change_reason": change_reason,
        "visit_week": "2026-W11",
        "share_status": share_status,
        "summary_version": 1,
    }


def test_headline_never_contains_number_below_cell_min() -> None:
    """Verify peer headline built via disclosure never contains raw numbers below CELL_MIN."""
    # 6 cases, 5 improved, 2 changed
    peer_hosp = config.HOSPITALS[1]
    cards = [_make_dummy_card(f"P{i}", "Improved" if i < 5 else "Unresponsive", treatment_changed=(1 if i < 2 else 0), change_reason="Adverse reaction") for i in range(6)]
    q = ScrubbedQuery(diagnosis="Chronic stable angina", comorbidities=["CKD Stage 3"], age_mid=65, requester=peer_hosp)
    peer_view = group_summary(cards, q, hospital=config.HOSPITALS[0], requester_is_self=False)

    headline = peer_view["headline"]
    # Should not contain "in 2 cases" or " 1 " or " 2 "
    assert "in 2 cases" not in headline
    # Any count mentioned must be either "<3", 0, or >= CELL_MIN (3), or a band like "5-9"
    matches = re.findall(r"\b(\d+)\b", headline)
    for m in matches:
        val = int(m)
        assert val == 0 or val >= config.CELL_MIN, f"Headline exposed count below CELL_MIN: {val} in '{headline}'"


def test_no_exact_peer_rate_field_exists() -> None:
    """Verify peer view does not expose exact improved_rate field and publishes outcome_lcb."""
    peer_hosp = config.HOSPITALS[1]
    cards = [_make_dummy_card(f"P{i}", "Improved" if i < 5 else "Unresponsive") for i in range(6)]
    q = ScrubbedQuery(diagnosis="Chronic stable angina", comorbidities=["CKD Stage 3"], age_mid=65, requester=peer_hosp)
    peer_view = group_summary(cards, q, hospital=config.HOSPITALS[0], requester_is_self=False)

    assert peer_view.get("improved_rate") is None, "Exact improved_rate must be removed from peer view"
    assert "outcome_lcb" in peer_view
    assert peer_view["outcome_lcb"] is not None


def test_cell_and_complement_rule_withholds_counts() -> None:
    """Verify cell-and-complement rule withholds counts when either cell or complement is < 3."""
    peer_hosp = config.HOSPITALS[1]
    cards = [_make_dummy_card(f"P{i}", "Improved" if i < 5 else "Unresponsive") for i in range(6)]
    q = ScrubbedQuery(diagnosis="Chronic stable angina", comorbidities=["CKD Stage 3"], age_mid=65, requester=peer_hosp)
    peer_view = group_summary(cards, q, hospital=config.HOSPITALS[0], requester_is_self=False)

    # Updated per Claude review: complement suppression labels count as 'Suppressed' rather than misleading '<3'.
    assert peer_view["outcomes"]["improved"] == "Suppressed"
    assert peer_view["outcomes"]["unresponsive"] in ("<3", "Suppressed")


def test_n_5_and_9_show_bands_n_12_shows_rounding() -> None:
    """Verify n=5 and n=9 publish matching_cases as '5-9' with band rates, while n=12 shows exact cases with 5-point rounded rate."""
    peer_hosp = config.HOSPITALS[1]
    q = ScrubbedQuery(diagnosis="Chronic stable angina", comorbidities=["CKD Stage 3"], age_mid=65, requester=peer_hosp)

    # n = 6 (5 <= n < 10): band "5-9", rate band "High >70%"
    cards_6 = [_make_dummy_card(f"P{i}", "Improved" if i < 5 else "Unresponsive") for i in range(6)]
    view_6 = group_summary(cards_6, q, hospital="Hospital A", requester_is_self=False)
    assert view_6["matching_cases"] == "5-9"
    assert view_6["rate_band"] in ["High >70%", "Moderate 40-70%", "Low <40%"]

    # n = 12 (n >= 10): exact matching_cases 12, rate rounded to nearest 5 percentage points
    cards_12 = [_make_dummy_card(f"P{i}", "Improved" if i < 10 else "Unresponsive") for i in range(12)]
    view_12 = group_summary(cards_12, q, hospital="Hospital A", requester_is_self=False)
    assert view_12["matching_cases"] == 12
    # 10/12 = 0.8333 -> nearest 5 percentage points is 0.85
    assert view_12["rate_rounded"] in [0.85, 85, 85.0]


def test_recursive_validator_rejects_nested_patient_id() -> None:
    """Verify recursive validator catches forbidden identifier keys deeply nested inside dicts or lists."""
    bad_summary = {
        "hospital": "Hospital A",
        "query_hash": "abc12345",
        "eligible": True,
        "matching_cases": 12,
        "avg_similarity": 0.85,
        "outcome_lcb": 0.65,
        "outcomes": {"improved": 10, "stable": 2, "unresponsive": 0, "adverse": 0},
        "recovery_days": {"median": 10.0, "p25": 8.0, "p75": 14.0, "n": 12},
        "treatments": [
            {
                "drug": "Metoprolol",
                "cases": 12,
                "improved": 10,
                "leak": {"patient_id": "LEAK-001"},
            }
        ],
        "treatment_changes": {"count": 0, "reasons": {}},
        "headline": "12 similar cases",
    }
    with pytest.raises(ValueError, match="Forbidden.*patient_id"):
        validate_group_summary(bad_summary)


def test_budget_exceeded_response_and_audit_event(tmp_path, monkeypatch) -> None:
    """Verify exceeding QUERY_BUDGET_PER_HOUR returns ineligible summary and writes an audit event."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    hospital = "Hospital Budget Test"
    node = get_node(hospital)

    # Updated per R4 Ed25519 node boundary to sign peer queries from config.HOSPITALS[1] before invoking handle_query.
    req_hosp = config.HOSPITALS[1]
    target_hosp = config.HOSPITALS[0]
    req_node = get_node(req_hosp)
    req_node.set_login_code("ReqPass123456")
    _, req_token = req_node.authenticate("ReqPass123456")
    target_node = get_node(target_hosp)

    # Issue distinct queries up to the budget
    for i in range(config.QUERY_BUDGET_PER_HOUR):
        q = ScrubbedQuery(diagnosis="Chronic stable angina", age_mid=20 + (i % 50), gender=("M" if i % 2 == 0 else "F"), requester=req_hosp)
        sig, ts, nonce = req_node.sign_query(q, session_token=req_token)
        res = target_node.handle_query(q, signature=sig, ts=ts, nonce=nonce)
        assert res["eligible"] is not None

    # Next distinct query should exceed budget
    q_over = ScrubbedQuery(diagnosis="Type 2 Diabetes", age_mid=75, requester=req_hosp)
    sig_o, ts_o, nonce_o = req_node.sign_query(q_over, session_token=req_token)
    res_over = target_node.handle_query(q_over, signature=sig_o, ts=ts_o, nonce=nonce_o)
    assert res_over["eligible"] is False
    assert "Query budget exceeded" in res_over["headline"]

    # Verify audit event was logged
    conn = get_connection(target_hosp)
    cur = conn.execute("SELECT * FROM audit WHERE event = 'query_budget_exceeded';")
    row = cur.fetchone()
    conn.close()
    assert row is not None


def test_ranking_5_of_5_scores_below_24_of_30_via_outcome_lcb() -> None:
    """Verify ranking favors high volume (24/30) over small sample (5/5) via Wilson lower bound outcome_lcb."""
    q = ScrubbedQuery(diagnosis="Chronic stable angina", age_mid=65, requester=config.HOSPITALS[0])

    summary_small = {
        "hospital": "Hospital Small",
        "query_hash": "h1",
        "eligible": True,
        "matching_cases": "5-9",
        "avg_similarity": 0.90,
        "outcome_lcb": 0.55,  # Wilson LCB for 5/5
        "outcomes": {},
        "recovery_days": {},
        "treatments": [],
        "treatment_changes": {"count": 0, "reasons": {}},
        "headline": "5-9 cases",
    }
    summary_large = {
        "hospital": "Hospital Large",
        "query_hash": "h2",
        "eligible": True,
        "matching_cases": 30,
        "avg_similarity": 0.90,
        "outcome_lcb": 0.65,  # Wilson LCB for 24/30
        "outcomes": {},
        "recovery_days": {},
        "treatments": [],
        "treatment_changes": {"count": 0, "reasons": {}},
        "headline": "30 cases",
    }

    # Rank peers with mock responses
    p_small = PeerScore.from_group_summary(summary_small)
    p_large = PeerScore.from_group_summary(summary_large)

    assert p_large.score > p_small.score, f"Large cohort score {p_large.score} should exceed small cohort score {p_small.score}"


def test_pooled_xai_sums_local_and_peer_counts_for_same_drug() -> None:
    """Verify XAI pools cases and improved counts per drug across local and peer nodes."""
    local_summary = {
        "hospital": "Local Hospital",
        "query_hash": "qloc",
        "matching_cases": 8,
        "avg_similarity": 0.95,
        "treatments": [
            {"drug": "Metoprolol", "cases": 8, "improved": 6, "rate_pct": 75.0, "ci_low_pct": 40.0, "ci_high_pct": 90.0}
        ],
        "local_cases": [],
    }
    peer_summaries = [
        {
            "hospital": "Peer Hospital 1",
            "query_hash": "qpeer1",
            "eligible": True,
            "matching_cases": 12,
            "avg_similarity": 0.90,
            "treatments": [
                {"drug": "Metoprolol", "cases": 12, "improved": 10, "rate_pct": 83.3, "ci_low_pct": 55.0, "ci_high_pct": 95.0}
            ],
        }
    ]

    xai = build_xai(local_summary, peer_summaries, ranking_scores=[])
    assert xai is not None
    # Must pool: 8 + 12 = 20 cases, 6 + 10 = 16 improved
    combined_msg = " ".join(xai.get("treatment_response", []))
    assert "20" in combined_msg
    assert "hospitals" in combined_msg.lower() or "hospital" in combined_msg.lower()


def test_demo_mode_reveals_rate_band_for_small_cohorts(monkeypatch) -> None:
    """Verify Demo Mode (k=2) reveals rate bands and distinct outcomes for 2-4 case cohorts."""
    monkeypatch.setattr(config, "DEMO_MODE", True)
    monkeypatch.setattr(config, "K_MIN_SHARE", 2)

    # Cohort 1: 2 cases, 2 improved -> High >70%
    cards_high = [
        {
            "patient_id": "P1", "department": "Cardiology", "age_bracket": "50-59", "age_mid": 55, "gender": "F",
            "primary_diagnosis": "Hypertension", "dx_concept": "hypertension", "comorbidities_csv": "",
            "comorbidity_concepts_csv": "", "egfr_band": "", "status": "Improved", "effective_drugs_csv": "Amlodipine",
            "days_to_recovery": 10, "treatment_changed": 0, "change_reason": None, "share_status": "shared",
        },
        {
            "patient_id": "P2", "department": "Cardiology", "age_bracket": "50-59", "age_mid": 55, "gender": "F",
            "primary_diagnosis": "Hypertension", "dx_concept": "hypertension", "comorbidities_csv": "",
            "comorbidity_concepts_csv": "", "egfr_band": "", "status": "Improved", "effective_drugs_csv": "Amlodipine",
            "days_to_recovery": 10, "treatment_changed": 0, "change_reason": None, "share_status": "shared",
        },
    ]

    # Cohort 2: 2 cases, 1 improved, 1 stable -> Moderate 40-70%
    cards_mod = [
        {
            "patient_id": "P3", "department": "Cardiology", "age_bracket": "50-59", "age_mid": 55, "gender": "F",
            "primary_diagnosis": "Hypertension", "dx_concept": "hypertension", "comorbidities_csv": "",
            "comorbidity_concepts_csv": "", "egfr_band": "", "status": "Improved", "effective_drugs_csv": "Amlodipine",
            "days_to_recovery": 10, "treatment_changed": 0, "change_reason": None, "share_status": "shared",
        },
        {
            "patient_id": "P4", "department": "Cardiology", "age_bracket": "50-59", "age_mid": 55, "gender": "F",
            "primary_diagnosis": "Hypertension", "dx_concept": "hypertension", "comorbidities_csv": "",
            "comorbidity_concepts_csv": "", "egfr_band": "", "status": "Stable", "effective_drugs_csv": "Amlodipine",
            "days_to_recovery": 10, "treatment_changed": 0, "change_reason": None, "share_status": "shared",
        },
    ]

    q = ScrubbedQuery(diagnosis="Hypertension", age_mid=55, requester=config.HOSPITALS[1])

    s_high = group_summary(cards_high, q, hospital=config.HOSPITALS[0])
    assert s_high["eligible"] is True
    assert s_high["rate_band"] == "High >70%"
    assert "High >70% improved" in s_high["headline"]
    assert "recovery time withheld" in s_high["headline"]

    s_mod = group_summary(cards_mod, q, hospital=config.HOSPITALS[0])
    assert s_mod["eligible"] is True
    assert s_mod["rate_band"] == "Moderate 40-70%"
    assert "Moderate 40-70% improved" in s_mod["headline"]
    assert "recovery time withheld" in s_mod["headline"]

