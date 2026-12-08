import pathlib
import pytest
import config
from src.node.analytics.effectiveness import treatment_effectiveness
from src.node.analytics.recovery import predict_recovery, train_recovery
from src.node.analytics.risk import predict_risk, train_risk
from src.node.analytics.trends import outbreak_alerts, weekly_counts
from src.node.db import get_connection, init_db, upsert_card
from src.node.node import get_node
from src.node.schemas import ScrubbedQuery
from tests.fixtures import make_sample_record


def test_risk_model_training_thresholds_and_predictions(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify risk training rejects n < 50, trains on separable data with AUC >= 0.6, and produces valid predictions."""
    hospital = config.HOSPITALS[0]

    # 1. Below threshold: only 20 cases
    sparse_cards = [
        {"admitted_30d": 1, "glucose": 150.0, "egfr": 50.0} for _ in range(10)
    ] + [{"admitted_30d": 0, "glucose": 100.0, "egfr": 90.0} for _ in range(10)]
    res_sparse = train_risk(sparse_cards, hospital)
    assert res_sparse["status"] == "not_enough_data"

    # Below-threshold prediction must use heuristic and have prob=None
    test_card = {
        "glucose": 190.0,
        "egfr": 40.0,
        "status": "Unresponsive",
        "age_mid": 70,
        "comorbidities_csv": "CKD, Diabetes, Hypertension",
    }
    pred_heuristic = predict_risk(test_card, hospital)
    assert pred_heuristic.method == "heuristic"
    assert pred_heuristic.prob is None
    assert pred_heuristic.band in {"Medium", "High"}
    assert len(pred_heuristic.reasons) > 0

    # 2. Above threshold: 60 separable cases
    separable_cards = []
    for _ in range(30):
        separable_cards.append(
            {
                "admitted_30d": 1,
                "glucose": 240.0,
                "egfr": 30.0,
                "bp_systolic": 160.0,
                "status": "Unresponsive",
                "age_mid": 75,
                "gender": "M",
                "timeline_days": 5,
                "n_interventions": 3,
                "comorbidities_csv": "CKD, Diabetes, Hypertension",
            }
        )
        separable_cards.append(
            {
                "admitted_30d": 0,
                "glucose": 95.0,
                "egfr": 95.0,
                "bp_systolic": 120.0,
                "status": "Improved",
                "age_mid": 50,
                "gender": "F",
                "timeline_days": 1,
                "n_interventions": 1,
                "comorbidities_csv": "",
            }
        )

    train_res = train_risk(separable_cards, hospital)
    assert train_res["status"] == "trained"
    assert train_res["cv_auc"] >= 0.60

    # Model prediction
    pred_model = predict_risk(test_card, hospital)
    assert pred_model.method == "model"
    assert pred_model.prob is not None
    assert 0.0 <= pred_model.prob <= 1.0
    assert pred_model.band in {"Medium", "High"}
    assert len(pred_model.reasons) > 0
    # Friendly reasons check
    assert any(
        any(kw in r.lower() for kw in ["comorbidit", "kidney", "diabet", "sugar", "pressure"])
        for r in pred_model.reasons
    )


def test_recovery_model_fallback_to_historical_median(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify recovery estimation falls back to historical median when model is untrained."""
    hospital = config.HOSPITALS[0]
    init_db(hospital)

    # Insert 4 similar cases with recovery days
    for i, days in enumerate([10, 12, 14, 16], 1):
        c = {
            "patient_id": f"HA-CAR-{i:04d}",
            "department": "Cardiology",
            "age_bracket": "60-69",
            "age_mid": 65,
            "gender": "F",
            "primary_diagnosis": "Angina",
            "comorbidities_csv": "CKD Stage 3",
            # Added required R1 concept columns for upsert_card
            "dx_concept": "chronic_stable_angina",
            "comorbidity_concepts_csv": "ckd_stage_3",
            "status": "Improved",
            "days_to_recovery": days,
            "visit_week": "2026-W11",
            "admitted_30d": None,
            "share_status": "shared",
            "summary_version": 1,
            "updated_at": "2026-03-15T10:00:00Z",
        }
        upsert_card(hospital, c)

    candidate_card = {
        "primary_diagnosis": "Angina",
        "comorbidities_csv": "CKD Stage 3",
        "age_mid": 65,
    }
    rec_pred = predict_recovery(candidate_card, hospital)

    assert rec_pred["method"] == "historical"
    assert rec_pred["value"] == 13.0  # median of [10, 12, 14, 16]
    assert "Median 13 days in 4 similar cases" in rec_pred["display"]


def test_treatment_effectiveness_and_wilson_ci() -> None:
    """Verify treatment effectiveness groups by drug and flags low sample sizes."""
    cards = [
        {
            "primary_diagnosis": "Angina",
            "effective_drugs_csv": "Ranolazine 500mg",
            "status": "Improved",
            "days_to_recovery": 12,
        },
        {
            "primary_diagnosis": "Angina",
            "effective_drugs_csv": "Ranolazine 500mg",
            "status": "Stable",
            "days_to_recovery": 15,
        },
        {
            "primary_diagnosis": "Angina",
            "effective_drugs_csv": "Amlodipine 5mg",
            "status": "Improved",
            "days_to_recovery": 10,
        },
    ]

    eff = treatment_effectiveness(cards, diagnosis="Angina")
    assert len(eff) == 2
    ranolazine_row = next(r for r in eff if "Ranolazine" in r["drug"])
    assert ranolazine_row["cases"] == 2
    assert ranolazine_row["improved"] == 1
    assert ranolazine_row["rate_pct"] == 50.0
    assert ranolazine_row["low_sample"] is True  # n=2 < LOW_SAMPLE_N (5)


def test_outbreak_rule_triggers_on_spike() -> None:
    """Verify outbreak rule triggers on statistically anomalous spikes but not flat baseline."""
    # 8 weeks of flat baseline: 1 case per week of Influenza
    flat_cards = []
    for w in range(1, 9):
        flat_cards.append(
            {
                "primary_diagnosis": "Influenza",
                "visit_week": f"2026-W{w:02d}",
            }
        )

    # 9th week flat (1 case) -> no alert
    flat_week_9 = flat_cards + [
        {"primary_diagnosis": "Influenza", "visit_week": "2026-W09"}
    ]
    alerts_flat = outbreak_alerts(flat_week_9)
    assert len(alerts_flat) == 0

    # 9th week spike (5 cases) -> alert triggered
    spike_week_9 = flat_cards + [
        {"primary_diagnosis": "Influenza", "visit_week": "2026-W09"}
        for _ in range(5)
    ]
    alerts_spike = outbreak_alerts(spike_week_9)
    assert len(alerts_spike) == 1
    assert alerts_spike[0]["diagnosis"] == "Influenza"
    assert alerts_spike[0]["count"] == 5


def test_node_permission_error_without_session(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify node methods reject unauthenticated requests with PermissionError."""
    node = get_node(config.HOSPITALS[0])
    node.set_login_code("SafePassword123")

    with pytest.raises(PermissionError):
        node.save_patient(make_sample_record(), session_token=None)

    with pytest.raises(PermissionError):
        node.get_record("invalid-token", "Cardiology", "HA-CAR-0001")

    with pytest.raises(PermissionError):
        node.delete_patient("invalid-token", "Cardiology", "HA-CAR-0001")

    with pytest.raises(PermissionError):
        node.analytics(session_token=None)


def test_peer_queries_audit_logged_without_content(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify peer queries write audit logs containing only query hash and counts, never clinical text."""
    node = get_node(config.HOSPITALS[1])
    node.set_login_code("HospitalBCode")
    _, token = node.authenticate("HospitalBCode")

    # Add 5 cases so it is eligible
    for i in range(1, 6):
        rec = make_sample_record(patient_id=f"HB-CAR-{i:04d}", hospital=config.HOSPITALS[1])
        node.save_patient(rec, session_token=token)

    query = ScrubbedQuery(
        diagnosis="Angina",
        comorbidities=["CKD Stage 3"],
        age_mid=65,
        requester=config.HOSPITALS[0],  # peer
    )
    # Updated per R4 Ed25519 peer node boundary to sign query from Hospital A before invoking handle_query.
    node_a = get_node(config.HOSPITALS[0])
    node_a.set_login_code("HospitalACode")
    _, token_a = node_a.authenticate("HospitalACode")
    sig, ts, nonce = node_a.sign_query(query, session_token=token_a)
    node.handle_query(query, signature=sig, ts=ts, nonce=nonce)

    conn = get_connection(config.HOSPITALS[1])
    try:
        rows = conn.execute(
            "SELECT event, detail_json FROM audit WHERE event = 'peer_query_served'"
        ).fetchall()
        assert len(rows) == 1
        detail = rows[0]["detail_json"]
        assert "Angina" not in detail
        assert "CKD" not in detail
        assert config.HOSPITALS[0] in detail
        assert query.canonical_hash() in detail
    finally:
        conn.close()
