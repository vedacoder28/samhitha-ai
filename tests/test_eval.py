import pathlib
import pytest
from src.evaluation import (
    compute_structure_metrics,
    evaluate_hospital_cases,
    evaluate_self_retrieval,
)
from src.node.node import get_node
from tests.fixtures import make_sample_record


def test_compute_structure_metrics_on_sample_text() -> None:
    """Verify structure metrics correctly detect words, tables, tags, doses, and BLUF."""
    raw_text = "Patient presented with chest pain. Started on Metoprolol 25 mg twice daily."
    chunk_md = """### Case #HA-CAR-0001 | Dept Cardiology | Status Improved
[DIAGNOSIS: Angina] [DRUG: Metoprolol 25 mg]
#### Measurements Table
| Vital | Value |
|---|---|
| BP | 120/80 |
Patient treated with Metoprolol 25 mg and improved rapidly.
"""
    metrics = compute_structure_metrics(raw_text, chunk_md)

    assert metrics["raw_words"] > 0
    assert metrics["geo_words"] > metrics["raw_words"]
    assert metrics["raw_tables"] == 0
    assert metrics["geo_tables"] == 1
    assert metrics["raw_tags"] == 0
    assert metrics["geo_tags"] >= 2
    assert metrics["bluf_present"] is True
    assert 0.0 <= metrics["geo_dose_pos_pct"] <= 100.0
    assert metrics["key_facts_in_first_400"] is True


def test_evaluate_hospital_cases_empty(temp_data_dir: pathlib.Path) -> None:
    """Verify evaluation on empty hospital returns 0 cases without error."""
    res = evaluate_hospital_cases("Hospital A")
    assert res["cases_count"] == 0
    assert res["metrics"] == {}


def test_evaluate_self_retrieval_insufficient_cases(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify self-retrieval refuses to run when fewer than 5 shareable cases exist."""
    res = evaluate_self_retrieval("Hospital A")
    assert res["eligible"] is False
    assert "minimum 5 shareable cases" in res["reason"]


def test_evaluate_self_retrieval_with_sufficient_cases(
    temp_data_dir: pathlib.Path,
) -> None:
    # Updated per R5 Task 3: evaluation groups by dx_concept requiring >= 5 cases per concept to benchmark lay-term retrieval.
    hospital = "Hospital A"
    node = get_node(hospital)
    node.set_login_code("EvalPassword123")
    _, token = node.authenticate("EvalPassword123")

    # 6 cases sharing Chronic Stable Angina concept with varied comorbidities
    conditions = [
        ("Chronic Stable Angina", ["Hypertension"]),
        ("Chronic Stable Angina", ["CKD Stage 3"]),
        ("Chronic Stable Angina", ["Atrial Fibrillation"]),
        ("Chronic Stable Angina", ["Hyperlipidemia"]),
        ("Chronic Stable Angina", ["Type 2 Diabetes"]),
        ("Chronic Stable Angina", ["Hypertension", "CKD Stage 3"]),
    ]

    for idx, (diag, comorbs) in enumerate(conditions, start=1):
        rec = make_sample_record(
            patient_id=f"HA-CAR-{idx:04d}",
            hospital=hospital,
            primary_diagnosis=diag,
            comorbidities=comorbs,
        )
        node.save_patient(rec, session_token=token)

    eval_res = evaluate_self_retrieval(hospital)
    assert eval_res["eligible"] is True
    assert eval_res["shareable_count"] >= 5
    assert 0.0 <= eval_res["raw_precision_5"] <= 1.0
    assert 0.0 <= eval_res["geo_precision_5"] <= 1.0
    assert 0.0 <= eval_res["raw_recall_5"] <= 1.0
    assert 0.0 <= eval_res["geo_recall_5"] <= 1.0
    assert "delta_mrr" in eval_res
    assert isinstance(eval_res["delta_mrr"], (int, float))
    assert eval_res["disclaimer"] == "indicative, small corpus"
    assert len(eval_res["cases"]) >= 1

    # Also verify evaluate_hospital_cases computes averages
    struct_res = evaluate_hospital_cases(hospital)
    assert struct_res["cases_count"] >= 5
    assert struct_res["metrics"]["avg_geo_words"] > 0
    assert struct_res["metrics"]["bluf_rate"] > 0.0
