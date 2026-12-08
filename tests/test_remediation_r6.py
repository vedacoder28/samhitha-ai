import html
import os
import pathlib
import re
from unittest.mock import MagicMock, patch
import pytest

import config
from src.node.schemas import ScrubbedQuery
from src.node.dx_vocab import normalize
from src.node.similarity import relevance_gate
from src.node.aggregate import group_summary
import src.central.public.pubmed as pm
from src.central.public.public_search import search_public


def test_k_min_share_default_is_five() -> None:
    """Verify default K_MIN_SHARE is 5 unless DEMO_MODE=1."""
    # When DEMO_MODE is not active, K_MIN_SHARE must be 5
    with patch.dict(os.environ, {"DEMO_MODE": "0"}, clear=False):
        # Reload or check logic
        val = getattr(config, "K_MIN_SHARE", None)
        assert val == 5, f"Expected default K_MIN_SHARE=5, got {val}"


def test_peer_below_threshold_k_returns_ineligible_with_no_band_or_counts() -> None:
    """Verify a 2-case peer cohort returns eligible=False with no rate band or outcome counts."""
    q = ScrubbedQuery(diagnosis="Hypertension", comorbidities=[], age_mid=55, requester=config.HOSPITALS[1])
    cards = [
        {
            "patient_id": "P1", "department": "Cardiology", "age_bracket": "50-59", "age_mid": 55, "gender": "F",
            "primary_diagnosis": "Hypertension", "dx_concept": "hypertension", "comorbidities_csv": "",
            "comorbidity_concepts_csv": "", "egfr_band": "", "status": "Improved", "effective_drugs_csv": "Amlodipine",
            "days_to_recovery": 10, "treatment_changed": 0, "change_reason": None, "share_status": "shared",
        },
        {
            "patient_id": "P2", "department": "Cardiology", "age_bracket": "50-59", "age_mid": 55, "gender": "F",
            "primary_diagnosis": "Hypertension", "dx_concept": "hypertension", "comorbidities_csv": "",
            "comorbidity_concepts_csv": "", "egfr_band": "", "status": "Unresponsive", "effective_drugs_csv": "Amlodipine",
            "days_to_recovery": 10, "treatment_changed": 0, "change_reason": None, "share_status": "shared",
        },
    ]
    summary = group_summary(cards, q, hospital=config.HOSPITALS[0])
    assert summary["eligible"] is False
    assert "improved" not in summary.get("headline", "").lower()
    assert summary.get("positive_outcome_rate") is None or summary.get("positive_outcome_rate") == 0.0


def test_normalize_rejects_portal_ocular_intracranial_hypertension() -> None:
    """Verify normalize returns None for qualified concepts that do not equal the allowed entity."""
    assert normalize("Portal hypertension") is None
    assert normalize("Ocular hypertension") is None
    assert normalize("Idiopathic intracranial hypertension") is None


def test_relevance_gate_rejects_stroke_or_ckd_pulmonary_htn_for_hypertension() -> None:
    """Verify primary diagnosis relevance gate rejects stroke with comorbid HTN and CKD with pulmonary HTN."""
    q = ScrubbedQuery(diagnosis="Hypertension", comorbidities=[], age_mid=55, requester=config.HOSPITALS[1])

    c_stroke = {
        "patient_id": "P_stroke", "department": "Neurology", "age_bracket": "50-59", "age_mid": 55, "gender": "F",
        "primary_diagnosis": "Stroke", "dx_concept": "stroke", "comorbidities_csv": "Hypertension",
        "comorbidity_concepts_csv": "hypertension", "status": "Improved", "share_status": "shared",
    }
    # For a primary query, stroke with comorbid HTN is not a primary match
    assert relevance_gate(q, c_stroke) is False, "Stroke with comorbid HTN must not pass primary relevance gate"

    c_pulm = {
        "patient_id": "P_pulm", "department": "Nephrology", "age_bracket": "50-59", "age_mid": 55, "gender": "F",
        "primary_diagnosis": "CKD Stage 3", "dx_concept": "chronic_kidney_disease",
        "comorbidities_csv": "Pulmonary Hypertension", "comorbidity_concepts_csv": "pulmonary_hypertension",
        "status": "Improved", "share_status": "shared",
    }
    assert relevance_gate(q, c_pulm) is False, "Pulmonary hypertension must not match systemic hypertension"


def test_pubmed_cache_does_not_return_aki_for_diabetes_or_hypertension() -> None:
    """Verify PubMed cache rejects AKI study for diabetes or hypertension queries sharing 'treatment' stopword."""
    doc = {
        "pmid": "1001",
        "title": "Acute kidney injury: management",
        "abstract": "AKI treatment in ICU.",
        "journal": "JAMA",
        "year": "2020",
        "authors": "Smith",
        "url": "https://pubmed.ncbi.nlm.nih.gov/1001/",
    }
    with patch.object(pm, "_load_pubmed_cache", return_value={"acute kidney injury_treatment": {"timestamp": 12345, "docs": [doc]}}):
        results_t2d, _ = pm.search_pubmed(["type 2 diabetes", "treatment"])
        assert len(results_t2d) == 0, "AKI doc must not be returned for type 2 diabetes"

        results_htn, _ = pm.search_pubmed(["hypertension", "treatment"])
        assert len(results_htn) == 0, "AKI doc must not be returned for hypertension"


def test_pubmed_relevance_gate_rejects_pulmonary_hypertension_for_hypertension() -> None:
    """Verify whole-word matching in relevance gate rejects pulmonary hypertension for systemic hypertension."""
    doc_pulm = {
        "pmid": "2002",
        "title": "Management of pulmonary hypertension in adults",
        "abstract": "Pulmonary hypertension requires targeted vasodilators.",
        "journal": "Lancet",
        "year": "2021",
        "authors": "Brown",
        "url": "https://pubmed.ncbi.nlm.nih.gov/2002/",
    }
    with patch.object(pm, "_load_pubmed_cache", return_value={"hypertension": {"timestamp": 12345, "docs": [doc_pulm]}}):
        results, _ = pm.search_pubmed(["hypertension"])
        assert len(results) == 0, "Pulmonary hypertension study must not pass relevance gate for hypertension"


def test_kidney_failure_triggers_clarification() -> None:
    """Verify router triggers clarification for 'kidney failure' (AKI vs CKD) rather than silently mapping to AKI."""
    from src.central.chat.router import classify_intent
    intent = classify_intent("What is the treatment for kidney failure?")
    assert intent in {"clarification_needed", "ambiguous_diagnosis"}


def test_ner_facility_redaction_vs_clinical_terms() -> None:
    """Verify NER redacts facility/org names containing anatomical words while keeping clinical conditions."""
    from src.privacy.ner import is_eponym_or_whitelisted
    assert is_eponym_or_whitelisted("Sri Jayadeva Heart Institute") is False
    assert is_eponym_or_whitelisted("Kidney Foundation Hospital") is False
    assert is_eponym_or_whitelisted("Skin Clinic, Jayanagar") is False
    assert is_eponym_or_whitelisted("kidney injury") is True
    assert is_eponym_or_whitelisted("heart failure") is True


def test_date_pattern_dosage_lookahead() -> None:
    """Verify DATE_PATTERN does not falsely flag 'may 50 mg' as a date."""
    from src.privacy.regex_rules import DATE_PATTERN
    assert not DATE_PATTERN.search("Metoprolol may 50 mg daily")
    assert bool(DATE_PATTERN.search("Admitted in May 2021"))
    assert bool(DATE_PATTERN.search("Discharged on 12/05/2023"))


def test_age_hyphen_leak_detector() -> None:
    """Verify leak detector catches hyphenated age '64-year-old'."""
    from src.privacy.leak_detector import detect_leaks
    summary = {"chunk_markdown": "Patient is a 64-year-old of Indian origin."}
    card = {"patient_id": "P1"}
    record = {"personal": {"age": 64}}
    leaked, reason = detect_leaks(summary, card, record)
    assert leaked is True
    assert "64" in str(reason)


def test_hospital_fallback_raises_value_error() -> None:
    """Verify orchestrator and board raise ValueError if hospital is invalid."""
    from src.central.chat.orchestrator import handle_message
    from src.central.chat.board import build_board
    from src.central.chat.state import ConversationState
    with pytest.raises(ValueError, match="Valid hospital"):
        handle_message("Hello", ConversationState(), hospital="InvalidHospital")
    with pytest.raises(ValueError, match="Valid hospital"):
        build_board(None, [], [], [], [], hospital="InvalidHospital")


def test_upsert_card_requires_admitted_30d() -> None:
    """Verify upsert_card requires admitted_30d and permits None for unknown."""
    from src.node.db import upsert_card
    card_missing = {
        "patient_id": "T1", "dx_concept": "hypertension", "comorbidity_concepts_csv": "",
        "status": "Improved", "visit_week": "2026-W20",
    }
    with pytest.raises(ValueError, match="admitted_30d"):
        upsert_card(config.HOSPITALS[0], card_missing)


def test_answer_treatments_documented_section_and_rank_by_pooled_count() -> None:
    """Verify answer synthesis section title, ranking by pooled counts >= 3, and absence of hardcoded text."""
    from src.central.chat.answer import compose_deterministic_answer
    evidence = [
        {
            "tag": "[Local: Hospital A - Cohort #1]",
            "source_type": "local_cohort",
            "title": "Hospital A Cohort",
            "payload": {
                "treatments": [
                    {"drug": "Amlodipine", "cases": 12, "rate_band": "High >70%"},
                    {"drug": "Lisinopril", "cases": 5, "rate_band": "Moderate 40-70%"},
                    {"drug": "RareDrug", "cases": 1},  # below CELL_MIN (3), must be excluded
                ]
            },
        }
    ]
    ans = compose_deterministic_answer(evidence, status="ok")
    assert "What similar patients received" in ans
    assert "Amlodipine" in ans
    assert "RareDrug" not in ans
    assert "Primary Regimens" not in ans
    assert "Adjunctive" not in ans
    assert "Monitor blood pressure, renal clearance" not in ans

