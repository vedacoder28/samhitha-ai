import pathlib
import pytest
import config
from src.node.aggregate import group_summary
from src.node.schemas import ScrubbedQuery, validate_group_summary


def _make_dummy_card(
    patient_id: str,
    status: str = "Improved",
    effective_drugs: str = "Ranolazine 500mg",
    share_status: str = "shared",
    days_to_recovery: int = 12,
    treatment_changed: int = 0,
    change_reason: str = None,
) -> dict:
    return {
        "patient_id": patient_id,
        "hospital": config.HOSPITALS[1],
        "department": "Cardiology",
        "primary_diagnosis": "Angina",
        "comorbidities_csv": "CKD Stage 3, Hypertension",
        "age_bracket": "60-69",
        "age_mid": 65,
        "gender": "F",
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


def test_fewer_than_five_matches_ineligible_for_peers() -> None:
    """Verify peer summary returns eligible=False with fields suppressed when matches < K_MIN_SHARE."""
    # Explicit 4 cards (fewer than default K_MIN_SHARE=5)
    cards = [_make_dummy_card(f"HB-CAR-{i:04d}") for i in range(1, 5)]
    query = ScrubbedQuery(
        diagnosis="Angina",
        comorbidities=["CKD Stage 3"],
        age_mid=65,
        requester=config.HOSPITALS[0],  # peer
    )

    res = group_summary(cards, query, requester_is_self=False)

    assert res["eligible"] is False
    assert res["matching_cases"] is None
    assert res["avg_similarity"] is None
    assert res["improved_rate"] is None
    assert res["outcomes"] is None
    assert res["recovery_days"] is None
    assert res["treatments"] == []
    validate_group_summary(res)


def test_peer_view_cell_suppression_and_no_case_fields() -> None:
    """Verify peer summary replaces sub-counts < 3 with '<3' and contains zero case-level identifiers."""
    # 6 cards (> 5): 5 Improved, 1 Adverse Reaction (which has count 1 < 3)
    cards = [
        _make_dummy_card(f"HB-CAR-{i:04d}", status="Improved", effective_drugs="DrugA 10mg")
        for i in range(1, 6)
    ]
    cards.append(
        _make_dummy_card("HB-CAR-0006", status="Adverse Reaction", effective_drugs="DrugB 5mg", treatment_changed=1, change_reason="Adverse reaction")
    )

    query = ScrubbedQuery(
        diagnosis="Angina",
        comorbidities=["CKD Stage 3"],
        age_mid=65,
        requester=config.HOSPITALS[0],  # peer
    )

    res = group_summary(cards, query, requester_is_self=False)

    assert res["eligible"] is True
    # R2 Task 1: 5 <= n < 10 publishes matching_cases as '5-9' band for peer views
    assert res["matching_cases"] == "5-9"

    # Adverse reaction count is suppressed for peer views
    assert res["outcomes"]["adverse"] in ("<3", "Suppressed")
    assert res["treatment_changes"]["count"] in ("<3", "Suppressed")
    assert res["treatment_changes"]["reasons"]["Adverse reaction"] in ("<3", "Suppressed")

    # DrugB has 1 case (< 3), so it must be omitted from peer treatments
    drug_names = [t["drug"] for t in res["treatments"]]
    assert "Druga" in drug_names
    assert "Drugb" not in drug_names

    # Schema must validate cleanly (no case-level fields)
    validate_group_summary(res)
    assert "local_cases" not in res
    assert "patient_id" not in res


def test_local_view_includes_own_cases_and_unsuppressed_counts() -> None:
    """Verify local view (requester == self) displays exact counts and includes up to 3 local cases."""
    cards = [
        _make_dummy_card(f"HA-CAR-{i:04d}", status="Improved", effective_drugs="DrugA")
        for i in range(1, 4)
    ]
    query = ScrubbedQuery(
        diagnosis="Angina",
        comorbidities=["CKD Stage 3"],
        age_mid=65,
        requester=config.HOSPITALS[1],  # local view for Hospital B
    )

    res = group_summary(cards, query, requester_is_self=True)

    # In local view, 3 cases is eligible for own hospital view and counts are not suppressed
    assert res["matching_cases"] == 3
    assert res["outcomes"]["improved"] == 3
    assert "local_cases" in res
    assert len(res["local_cases"]) == 3
    assert res["local_cases"][0]["patient_id"] == "HA-CAR-0001"


def test_blocked_cases_excluded_from_aggregates() -> None:
    """Verify cases with share_status='blocked' are excluded from all group summaries."""
    shared_cards = [_make_dummy_card(f"HB-CAR-{i:04d}", share_status="shared") for i in range(1, 6)]
    blocked_cards = [_make_dummy_card(f"HB-CAR-009{i}", share_status="blocked") for i in range(1, 5)]

    all_cards = shared_cards + blocked_cards
    query = ScrubbedQuery(
        diagnosis="Angina",
        comorbidities=["CKD Stage 3"],
        age_mid=65,
        requester=config.HOSPITALS[0],
    )

    res = group_summary(all_cards, query, requester_is_self=False)
    # R2 Task 1: Peer view publishes 5 <= n < 10 as band '5-9', while local view retains exact count 5
    assert res["matching_cases"] == "5-9"
    res_local = group_summary(all_cards, query, requester_is_self=True)
    assert res_local["matching_cases"] == 5
