import pytest
import sqlite3
import config
from src.node.schemas import ScrubbedQuery
from src.node.similarity import case_similarity, relevance_gate, explain_match
from src.node.dx_vocab import normalize, Concept, list_concepts
from src.node.aggregate import group_summary
from src.node.db import init_db, get_connection, query_cards


def test_angina_does_not_match_femur_fracture_with_same_comorbidity() -> None:
    """Verify primary diagnosis mismatch is rejected by relevance gate despite identical comorbidities."""
    q = ScrubbedQuery(diagnosis="Angina", comorbidities=["CKD Stage 3"], age_mid=65, requester=config.HOSPITALS[1])
    card = {
        "patient_id": "P001",
        "primary_diagnosis": "Fracture of femur",
        "dx_concept": None,
        "comorbidities_csv": "CKD Stage 3",
        "comorbidity_concepts_csv": "ckd_stage_3",
        "age_mid": 65,
        "department": "Cardiology",
        "share_status": "shared",
    }
    assert relevance_gate(q, card) is False


def test_type_2_diabetes_does_not_match_type_1_or_insipidus_or_gestational() -> None:
    """Verify distinct diabetes concepts are never conflated or matched by relevance gate."""
    q = ScrubbedQuery(diagnosis="Type 2 Diabetes", age_mid=65, requester=config.HOSPITALS[1])

    mismatches = [
        ("Type 1 Diabetes Mellitus", "type_1_diabetes"),
        ("Diabetes Insipidus", "diabetes_insipidus"),
        ("Gestational Diabetes", "gestational_diabetes"),
        ("Prediabetes", "prediabetes"),
    ]
    for text, c_id in mismatches:
        card = {
            "patient_id": f"P-{c_id}",
            "primary_diagnosis": text,
            "dx_concept": c_id,
            "comorbidities_csv": "",
            "comorbidity_concepts_csv": "",
            "age_mid": 65,
            "share_status": "shared",
        }
        assert relevance_gate(q, card) is False, f"T2D should not match {text}"


def test_heart_failure_does_not_match_heart_block_or_congenital_heart_disease() -> None:
    """Verify heart failure does not match atrioventricular block or congenital heart disease."""
    q = ScrubbedQuery(diagnosis="Heart failure", age_mid=60, requester=config.HOSPITALS[1])
    for text, c_id in [("Atrioventricular block", "atrioventricular_block"), ("Congenital heart disease", "congenital_heart_disease")]:
        card = {
            "patient_id": f"P-{c_id}",
            "primary_diagnosis": text,
            "dx_concept": c_id,
            "comorbidities_csv": "",
            "comorbidity_concepts_csv": "",
            "age_mid": 60,
            "share_status": "shared",
        }
        assert relevance_gate(q, card) is False, f"Heart failure should not match {text}"


def test_ckd_does_not_match_kidney_stone() -> None:
    """Verify CKD diagnosis does not match kidney stone."""
    q = ScrubbedQuery(diagnosis="CKD Stage 3", age_mid=55, requester=config.HOSPITALS[1])
    card = {
        "patient_id": "P-KS",
        "primary_diagnosis": "Kidney stone",
        "dx_concept": "kidney_stone",
        "comorbidities_csv": "",
        "comorbidity_concepts_csv": "",
        "age_mid": 55,
        "share_status": "shared",
    }
    assert relevance_gate(q, card) is False


def test_word_boundary_af_does_not_match_after() -> None:
    """Verify short abbreviation 'af' matches on word boundary only and never inside 'after'."""
    assert normalize("after") is None
    c_af = normalize("af")
    assert c_af is not None
    assert c_af.id == "atrial_fibrillation"

    c_phrase = normalize("Patient has af")
    assert c_phrase is not None
    assert c_phrase.id == "atrial_fibrillation"


def test_normalize_returns_none_for_unknown_and_ambiguous_text() -> None:
    """Verify normalize returns None for unknown text and ambiguous terms like bare 'diabetes'."""
    assert normalize("completely unknown condition xyz123") is None
    assert normalize("diabetes") is None  # ambiguous between T1D, T2D, gestational, insipidus


def test_same_diagnosis_card_with_no_comorbidities_matches_angina_query_no_comorbidities() -> None:
    """Verify same-diagnosis card with no comorbidities matches query with no comorbidities and scores >= 0.9."""
    q = ScrubbedQuery(diagnosis="Chronic stable angina", comorbidities=[], age_mid=65, requester=config.HOSPITALS[1])
    card = {
        "patient_id": "P-ANG-1",
        "primary_diagnosis": "Chronic stable angina",
        "dx_concept": "chronic_stable_angina",
        "comorbidities_csv": "",
        "comorbidity_concepts_csv": "",
        "age_mid": 65,
        "share_status": "shared",
    }
    sim = case_similarity(q, card)
    assert sim >= 0.9
    assert relevance_gate(q, card) is True


def test_same_diagnosis_card_with_no_comorbidities_matches_angina_query_with_comorbidities() -> None:
    """Verify same-diagnosis card with no comorbidities matches query with comorbidities with similarity >= threshold."""
    q = ScrubbedQuery(diagnosis="Chronic stable angina", comorbidities=["CKD Stage 3"], age_mid=65, requester=config.HOSPITALS[1])
    card = {
        "patient_id": "P-ANG-2",
        "primary_diagnosis": "Chronic stable angina",
        "dx_concept": "chronic_stable_angina",
        "comorbidities_csv": "",
        "comorbidity_concepts_csv": "",
        "age_mid": 65,
        "share_status": "shared",
    }
    sim = case_similarity(q, card)
    assert sim >= config.MATCH_SIM_THRESHOLD
    assert relevance_gate(q, card) is True


def test_explain_match_returns_expected_structure() -> None:
    """Verify explain_match returns diagnosis, shared/missing comorbidities, and age delta."""
    q = ScrubbedQuery(diagnosis="Chronic stable angina", comorbidities=["CKD Stage 3", "Hypertension"], age_mid=65, requester=config.HOSPITALS[0])
    card = {
        "primary_diagnosis": "Chronic stable angina",
        "dx_concept": "chronic_stable_angina",
        "comorbidities_csv": "CKD Stage 3",
        "comorbidity_concepts_csv": "ckd_stage_3",
        "age_mid": 70,
    }
    explanation = explain_match(q, card)
    assert explanation["diagnosis"] is True
    assert "ckd_stage_3" in explanation["comorbidities_shared"] or "CKD Stage 3" in explanation["comorbidities_shared"]
    assert "hypertension" in explanation["comorbidities_missing"] or "Hypertension" in explanation["comorbidities_missing"]
    assert explanation["age_delta"] == 5


def test_unmapped_cases_never_aggregate() -> None:
    """Verify cards with dx_concept=None are excluded from peer aggregation and local cohort matching."""
    q = ScrubbedQuery(diagnosis="Chronic stable angina", age_mid=65, requester=config.HOSPITALS[1])
    cards = [
        {
            "patient_id": f"P{i}",
            "primary_diagnosis": "Other unmapped condition",
            "dx_concept": None,
            "comorbidities_csv": "",
            "comorbidity_concepts_csv": "",
            "age_mid": 65,
            "status": "Improved",
            "effective_drugs_csv": "DrugA",
            "days_to_recovery": 10,
            "share_status": "shared",
        }
        for i in range(10)
    ]
    res_peer = group_summary(cards, q, hospital="MS Ramaiah Hospital", requester_is_self=False)
    assert res_peer["eligible"] is False
    assert res_peer["matching_cases"] is None

    res_local = group_summary(cards, q, hospital="MS Ramaiah Hospital", requester_is_self=True)
    assert res_local["matching_cases"] == 0


def test_migration_backfills_legacy_rows(tmp_path, monkeypatch) -> None:
    """Verify guarded migration adds dx_concept & comorbidity_concepts_csv and backfills existing rows."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    hospital = "Test Hospital"
    h_dir = tmp_path / "hospitals" / config.HOSPITAL_SLUG(hospital)
    h_dir.mkdir(parents=True, exist_ok=True)
    db_file = h_dir / "hospital.db"

    # Create legacy table without the two new columns
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        """
        CREATE TABLE cards (
            patient_id TEXT PRIMARY KEY,
            department TEXT NOT NULL,
            age_bracket TEXT NOT NULL,
            age_mid INTEGER,
            gender TEXT,
            primary_diagnosis TEXT NOT NULL,
            comorbidities_csv TEXT,
            egfr_band TEXT,
            status TEXT NOT NULL,
            effective_drugs_csv TEXT,
            days_to_recovery INTEGER,
            admitted_30d INTEGER,
            treatment_changed INTEGER,
            visit_week TEXT NOT NULL,
            share_status TEXT NOT NULL,
            summary_version INTEGER NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )
    conn.execute(
        """
        INSERT INTO cards (
            patient_id, department, age_bracket, age_mid, gender,
            primary_diagnosis, comorbidities_csv, status, visit_week,
            share_status, summary_version, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        (
            "LEGACY-001", "Cardiology", "60-69", 65, "M",
            "Chronic stable angina", "CKD Stage 3, Hypertension",
            "Improved", "2026-W11", "shared", 1, "2026-01-01"
        )
    )
    conn.commit()
    conn.close()

    # Run init_db which must perform guarded migration and backfill
    init_db(hospital)

    # Check columns and backfilled values
    conn = get_connection(hospital)
    cur = conn.execute("PRAGMA table_info(cards);")
    cols = {r["name"] for r in cur.fetchall()}
    assert "dx_concept" in cols
    assert "comorbidity_concepts_csv" in cols

    row = conn.execute("SELECT dx_concept, comorbidity_concepts_csv FROM cards WHERE patient_id='LEGACY-001';").fetchone()
    conn.close()
    assert row["dx_concept"] == "chronic_stable_angina"
    assert "ckd_stage_3" in row["comorbidity_concepts_csv"]
    assert "hypertension" in row["comorbidity_concepts_csv"]


def test_group_summary_takes_hospital_param_and_produces_unique_peer_tags() -> None:
    """Verify group_summary uses node-provided hospital name and produces distinct citation tags."""
    q = ScrubbedQuery(diagnosis="Chronic stable angina", age_mid=65, requester=config.HOSPITALS[0])
    cards = [
        {
            "patient_id": f"P{i}",
            "primary_diagnosis": "Chronic stable angina",
            "dx_concept": "chronic_stable_angina",
            "comorbidities_csv": "",
            "comorbidity_concepts_csv": "",
            "age_mid": 65,
            "status": "Improved",
            "effective_drugs_csv": "Aspirin",
            "days_to_recovery": 7,
            "treatment_changed": 0,
            "share_status": "shared",
        }
        for i in range(6)
    ]
    s1 = group_summary(cards, q, hospital="MS Ramaiah Hospital", requester_is_self=False)
    s2 = group_summary(cards, q, hospital="BGS Multispeciality Hospital", requester_is_self=False)

    assert s1["hospital"] == "MS Ramaiah Hospital"
    assert s2["hospital"] == "BGS Multispeciality Hospital"
    assert s1["hospital"] != s2["hospital"]
