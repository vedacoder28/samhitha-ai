import os
import pathlib
import pytest
import config
from src.node.db import get_connection, init_db, query_cards, upsert_card
from src.node.schemas import (
    ALLOWED_GROUP_SUMMARY_KEYS,
    GroupSummary,
    ScrubbedQuery,
    validate_group_summary,
)
from src.node.similarity import (
    case_similarity,
    diagnosis_match,
    jaccard,
    relevance_gate,
)
from src.node.storage import (
    delete_patient,
    get_patient_dir,
    list_patients,
    load_record,
    next_patient_id,
    save_record,
    validate_safe_id,
)
from src.node.vault import count as vault_count, get_collection, upsert_summary
from tests.fixtures import make_sample_record


def test_empty_data_dir_does_not_crash(temp_data_dir: pathlib.Path) -> None:
    """Verify that operations on a completely empty data directory fail gracefully."""
    hospital = "Hospital A"
    init_db(hospital)
    cards = query_cards(hospital)
    assert cards == []
    patients = list_patients(hospital)
    assert patients == []
    assert load_record(hospital, "Cardiology", "HA-CAR-0001") is None
    assert vault_count(hospital) == 0


def test_patient_id_format_and_sequencing(temp_data_dir: pathlib.Path) -> None:
    """Verify patient IDs follow prefix-DEPT_CODE-seq:04d format and sequence sequentially."""
    hospital = "Hospital A"
    id1 = next_patient_id(hospital, "Cardiology")
    assert id1 == "HA-CAR-0001"

    rec1 = make_sample_record(patient_id=id1, department="Cardiology")
    save_record(rec1)

    id2 = next_patient_id(hospital, "Cardiology")
    assert id2 == "HA-CAR-0002"

    id_nep = next_patient_id(hospital, "Nephrology")
    assert id_nep == "HA-NEP-0001"


def test_folder_layout_and_record_json_unscrubbed(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify raw record.json is stored exactly as entered with personal data intact locally."""
    hospital = "Hospital A"
    dept = "Cardiology"
    p_id = "HA-CAR-0001"
    raw_record = make_sample_record(
        patient_id=p_id,
        hospital=hospital,
        department=dept,
        full_name="Alice Johnson",
        phone="(555) 234-5678",
        dob="1960-05-12",
    )

    save_record(raw_record)
    loaded = load_record(hospital, dept, p_id)

    assert loaded is not None
    assert loaded["personal"]["full_name"] == "Alice Johnson"
    assert loaded["personal"]["phone"] == "(555) 234-5678"
    assert loaded["personal"]["dob"] == "1960-05-12"
    assert loaded["version"] == 1


def test_update_archives_history_and_bumps_version(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify updating a record archives the prior version in history and increments version."""
    hospital = "Hospital A"
    dept = "Cardiology"
    p_id = "HA-CAR-0001"
    raw_record = make_sample_record(patient_id=p_id, hospital=hospital, department=dept)
    save_record(raw_record)

    # Perform update
    raw_record["history"]["past_medical"] = "Updated medical history"
    saved_id, new_version = save_record(raw_record)

    assert new_version == 2
    loaded = load_record(hospital, dept, p_id)
    assert loaded["version"] == 2
    assert loaded["history"]["past_medical"] == "Updated medical history"

    # Check history directory
    p_dir = get_patient_dir(hospital, dept, p_id)
    history_files = list((p_dir / "history").glob("record_*.json"))
    assert len(history_files) == 1


def test_path_traversal_rejected(temp_data_dir: pathlib.Path) -> None:
    """Verify path traversal sequences in IDs and filenames are rejected with ValueError."""
    with pytest.raises(ValueError):
        validate_safe_id("../../etc/passwd")

    with pytest.raises(ValueError):
        validate_safe_id("CAR/../ID")

    with pytest.raises(ValueError):
        get_patient_dir("Hospital A", "Cardiology", "../HA-CAR-0001")


def test_validate_group_summary_rejects_forbidden_keys() -> None:
    """Verify validate_group_summary raises ValueError on forbidden patient identifier keys."""
    valid_summary = {
        "hospital": "Hospital B",
        "query_hash": "a1b2c3d4",
        "eligible": True,
        "matching_cases": 8,
        "avg_similarity": 0.72,
        "improved_rate": 0.80,
        "outcomes": {"improved": 6, "stable": 2},
        "recovery_days": {"median": 12.0, "p25": 10.0, "p75": 14.0, "n": 8},
        "treatments": [],
        "treatment_changes": {"count": 1, "reasons": {}},
        "headline": "8 similar cases: 6 improved (75%)",
    }
    validate_group_summary(valid_summary)

    for forbidden in ["patient_id", "name", "full_name", "case_id", "record", "notes", "age", "dob"]:
        bad_summary = dict(valid_summary)
        bad_summary[forbidden] = "leaked_val"
        with pytest.raises(ValueError):
            validate_group_summary(bad_summary)


def test_similarity_formula_and_relevance_gate() -> None:
    """Verify similarity formula calculation and relevance gating behavior."""
    # Updated per R1 concept normalization and weights (W_DX=0.5, W_COM=0.3, W_AGE=0.2).
    query = ScrubbedQuery(
        diagnosis="Angina",
        comorbidities=["CKD Stage 3", "Hypertension"],
        age_mid=64,
        requester=config.HOSPITALS[0],
    )
    card = {
        "primary_diagnosis": "Chronic Stable Angina",
        "dx_concept": "chronic_stable_angina",
        "comorbidities_csv": "CKD Stage 3",
        "comorbidity_concepts_csv": "ckd_stage_3",
        "age_mid": 65,
        "department": "Cardiology",
    }
    sim = case_similarity(query, card)
    assert sim == 0.848
    assert relevance_gate(query, card) is True

    # Query without age uses age proximity 1.0 per R1 formula
    query_no_age = ScrubbedQuery(
        diagnosis="Angina",
        comorbidities=["CKD Stage 3", "Hypertension"],
        age_mid=None,
        requester=config.HOSPITALS[0],
    )
    sim_no_age = case_similarity(query_no_age, card)
    assert sim_no_age == 0.85

    # Relevance gate rejects non-matching diagnosis with no shared comorbidity
    unrelated_card = {
        "primary_diagnosis": "Epilepsy",
        "dx_concept": "epilepsy",
        "comorbidities_csv": "Asthma, Migraine",
        "comorbidity_concepts_csv": "asthma, migraine",
        "age_mid": 30,
        "department": "Neurology",
    }
    assert relevance_gate(query, unrelated_card) is False


def test_cards_never_contain_exact_dates_or_names(temp_data_dir: pathlib.Path) -> None:
    """Verify SQLite cards schema and rows never store patient names or exact calendar dates."""
    hospital = "Hospital A"
    init_db(hospital)
    conn = get_connection(hospital)
    try:
        cur = conn.execute("PRAGMA table_info(cards);")
        columns = [row["name"] for row in cur.fetchall()]
        assert "name" not in columns
        assert "full_name" not in columns
        assert "dob" not in columns
        assert "visit_date" not in columns
        assert "visit_week" in columns  # only ISO week allowed
    finally:
        conn.close()

    card_data = {
        "patient_id": "HA-CAR-0001",
        "department": "Cardiology",
        "age_bracket": "60-69",
        "age_mid": 65,
        "gender": "F",
        "primary_diagnosis": "Angina",
        "comorbidities_csv": "CKD Stage 3, Hypertension",
        "egfr_band": "45-59 (G3a)",
        "egfr": 48.0,
        "creatinine": 1.4,
        "glucose": 110.0,
        "bp_systolic": 135.0,
        "timeline_days": 1,
        "n_interventions": 1,
        "status": "Improved",
        "effective_drugs_csv": "Ranolazine 500mg",
        "contraindicated_drugs_csv": "",
        "days_to_recovery": 14,
        "admitted_30d": 0,
        "treatment_changed": 0,
        "change_reason": None,
        "visit_week": "2026-W11",
        # Added required R1 concept columns for upsert_card
        "dx_concept": "chronic_stable_angina",
        "comorbidity_concepts_csv": "ckd_stage_3, hypertension",
        "share_status": "shared",
        "summary_version": 1,
        "updated_at": "2026-03-15T10:00:00Z",
    }
    upsert_card(hospital, card_data)
    queried = query_cards(hospital)
    assert len(queried) == 1
    assert "Alice" not in str(queried[0])
    assert queried[0]["visit_week"] == "2026-W11"


def test_scrypt_verification_and_wrong_password(temp_data_dir: pathlib.Path) -> None:
    """Verify scrypt derivation, 16-byte random salt, and rejection of wrong password."""
    import hashlib
    hospital = "Hospital Auth Test"
    init_db(hospital)
    from src.node.auth import set_code, verify, _hash_code
    assert set_code(hospital, "SuperSecret123!") is True
    assert verify(hospital, "SuperSecret123!") is True
    assert verify(hospital, "WrongSecret999!") is False

    conn = get_connection(hospital)
    cur = conn.execute("SELECT salt, hash FROM auth WHERE id = 1;")
    row = cur.fetchone()
    conn.close()
    assert row is not None
    salt = row["salt"]
    stored_hash = row["hash"]
    assert len(salt) == 16
    assert len(stored_hash) == 32
    # Verify scrypt parameters match
    expected_hash = hashlib.scrypt(
        "SuperSecret123!".encode("utf-8"),
        salt=salt,
        n=16384,
        r=8,
        p=1,
        maxmem=32 * 1024 * 1024,
        dklen=32,
    )
    assert stored_hash == expected_hash


def test_lockout_after_five_failed_attempts(temp_data_dir: pathlib.Path) -> None:
    """Verify lockout for 15 minutes after 5 failed attempts within 15 minutes."""
    hospital = "Hospital Lockout Test"
    init_db(hospital)
    from src.node.auth import set_code, verify, is_locked_out
    set_code(hospital, "ValidPassword123")

    for i in range(5):
        assert verify(hospital, "BadPassword") is False

    locked, remaining_s = is_locked_out(hospital)
    assert locked is True
    assert remaining_s > 0
    # Even with correct password, login is blocked during lockout
    assert verify(hospital, "ValidPassword123") is False


def test_session_expiry_after_idle_timeout(temp_data_dir: pathlib.Path) -> None:
    """Verify session expiry and purge from SQLite after idle timeout (SESSION_IDLE_MIN)."""
    hospital = "Hospital Session Idle Test"
    init_db(hospital)
    from src.node.node import HospitalNode
    from src.node.auth import set_code
    from src.node.db import get_connection
    set_code(hospital, "ValidPassword123")
    node = HospitalNode(hospital)
    ok, token = node.authenticate("ValidPassword123")
    assert ok is True and token is not None

    # Simulate passage of idle time > SESSION_IDLE_MIN (30 min = 1800s)
    conn = get_connection(hospital)
    with conn:
        conn.execute(
            "UPDATE sessions SET last_active = last_active - 1805 WHERE token = ?;",
            (token,),
        )
    conn.close()

    # Validation should fail and purge the token
    assert node.validate_session(token) is False
    conn = get_connection(hospital)
    cur = conn.execute("SELECT 1 FROM sessions WHERE token = ?;", (token,))
    assert cur.fetchone() is None
    conn.close()


def test_session_expiry_after_absolute_max(temp_data_dir: pathlib.Path) -> None:
    """Verify session expiry and purge after SESSION_ABSOLUTE_MAX_H (12 hours) despite recent activity."""
    hospital = "Hospital Session Abs Test"
    init_db(hospital)
    from src.node.node import HospitalNode
    from src.node.auth import set_code
    from src.node.db import get_connection
    set_code(hospital, "ValidPassword123")
    node = HospitalNode(hospital)
    ok, token = node.authenticate("ValidPassword123")
    assert ok is True and token is not None

    # Created 12.1 hours ago (43560 seconds ago), but active 10 seconds ago
    conn = get_connection(hospital)
    with conn:
        conn.execute(
            "UPDATE sessions SET created_at = created_at - 43560, last_active = last_active - 10 WHERE token = ?;",
            (token,),
        )
    conn.close()

    assert node.validate_session(token) is False
    conn = get_connection(hospital)
    cur = conn.execute("SELECT 1 FROM sessions WHERE token = ?;", (token,))
    assert cur.fetchone() is None
    conn.close()


def test_list_cases_finds_cases_across_all_departments(temp_data_dir: pathlib.Path) -> None:
    """Verify list_cases(department=None) returns patients across all departments in patients/ layout."""
    hospital = "Hospital Dept Test"
    init_db(hospital)
    from src.node.node import HospitalNode
    from src.node.auth import set_code
    set_code(hospital, "Password12345")
    node = HospitalNode(hospital)
    _, token = node.authenticate("Password12345")

    # Add cases in Cardiology, Nephrology, Neurology
    r1 = make_sample_record(patient_id="HD-CAR-0001", hospital=hospital, department="Cardiology")
    r2 = make_sample_record(patient_id="HD-NEP-0001", hospital=hospital, department="Nephrology")
    r3 = make_sample_record(patient_id="HD-NEU-0001", hospital=hospital, department="Neurology")
    node.save_patient(r1, session_token=token)
    node.save_patient(r2, session_token=token)
    node.save_patient(r3, session_token=token)

    all_cases = node.list_cases(session_token=token, department=None)
    assert len(all_cases) == 3
    assert set(all_cases) == {"HD-CAR-0001", "HD-NEP-0001", "HD-NEU-0001"}

    cardio_only = node.list_cases(session_token=token, department="Cardiology")
    assert cardio_only == ["HD-CAR-0001"]


def test_deleting_patient_cleans_both_disk_and_sqlite(temp_data_dir: pathlib.Path) -> None:
    """Verify delete_patient purges directory, SQLite cards row, and logs patient_deleted audit event."""
    hospital = "Hospital Del Test"
    init_db(hospital)
    from src.node.node import HospitalNode
    from src.node.auth import set_code
    from src.node.storage import get_patient_dir
    set_code(hospital, "Password12345")
    node = HospitalNode(hospital)
    _, token = node.authenticate("Password12345")

    rec = make_sample_record(patient_id="HD-CAR-0001", hospital=hospital, department="Cardiology")
    node.save_patient(rec, session_token=token)

    p_dir = get_patient_dir(hospital, "HD-CAR-0001")
    assert p_dir.exists()
    assert len(query_cards(hospital, "patient_id = ?", ("HD-CAR-0001",))) == 1

    # Delete patient
    assert node.delete_patient(token, patient_id="HD-CAR-0001") is True
    assert not p_dir.exists()
    assert len(query_cards(hospital, "patient_id = ?", ("HD-CAR-0001",))) == 0

    # Verify patient_deleted audit event
    conn = get_connection(hospital)
    cur = conn.execute("SELECT detail_json FROM audit WHERE event = 'patient_deleted';")
    row = cur.fetchone()
    conn.close()
    assert row is not None
    assert "HD-CAR-0001" in row["detail_json"]


def test_cards_and_disk_stay_in_sync(temp_data_dir: pathlib.Path) -> None:
    """Verify record.json, summary.json, and SQLite cards stay synchronized on create and update."""
    hospital = "Hospital Sync Test"
    init_db(hospital)
    from src.node.node import HospitalNode
    from src.node.auth import set_code
    from src.node.storage import load_record, load_summary
    set_code(hospital, "Password12345")
    node = HospitalNode(hospital)
    _, token = node.authenticate("Password12345")

    rec = make_sample_record(patient_id="HS-CAR-0001", hospital=hospital, department="Cardiology")
    res1 = node.save_patient(rec, session_token=token)
    assert res1["patient_id"] == "HS-CAR-0001"

    rec_disk = load_record(hospital, "HS-CAR-0001")
    sum_disk = load_summary(hospital, "HS-CAR-0001")
    cards = query_cards(hospital, "patient_id = ?", ("HS-CAR-0001",))
    assert rec_disk["version"] == 1
    assert sum_disk["version"] == 1
    assert cards[0]["summary_version"] == 1

    # Update patient
    rec["clinical"]["primary_diagnosis"] = "Chronic Stable Angina"
    res2 = node.save_patient(rec, session_token=token)
    rec_disk2 = load_record(hospital, "HS-CAR-0001")
    sum_disk2 = load_summary(hospital, "HS-CAR-0001")
    cards2 = query_cards(hospital, "patient_id = ?", ("HS-CAR-0001",))
    assert rec_disk2["version"] == 2
    assert sum_disk2["version"] == 2
    assert cards2[0]["summary_version"] == 2


def test_autoincrement_generates_sequential_ids_without_gaps(temp_data_dir: pathlib.Path) -> None:
    """Verify sequential patient IDs are auto-incremented from SQLite/disk without gaps."""
    hospital = "Hospital A"
    init_db(hospital)
    from src.node.storage import next_patient_id, save_record
    from src.node.db import upsert_card

    id1 = next_patient_id(hospital, "Cardiology")
    assert id1 == "HA-CAR-0001"
    save_record({"hospital": hospital, "department": "Cardiology", "patient_id": id1, "primary_diagnosis": "Chronic Stable Angina"})
    # Updated per R5 upsert_card strict schema requiring status and visit_week.
    upsert_card(hospital, {
        "patient_id": id1, "department": "Cardiology", "primary_diagnosis": "Chronic Stable Angina",
        "dx_concept": "chronic_stable_angina", "comorbidity_concepts_csv": "",
        "status": "Improved", "visit_week": "2026-W11", "admitted_30d": None,
    })

    id2 = next_patient_id(hospital, "Cardiology")
    assert id2 == "HA-CAR-0002"
    save_record({"hospital": hospital, "department": "Cardiology", "patient_id": id2, "primary_diagnosis": "Chronic Stable Angina"})
    # Updated per R5 upsert_card strict schema requiring status and visit_week.
    upsert_card(hospital, {
        "patient_id": id2, "department": "Cardiology", "primary_diagnosis": "Chronic Stable Angina",
        "dx_concept": "chronic_stable_angina", "comorbidity_concepts_csv": "",
        "status": "Improved", "visit_week": "2026-W11", "admitted_30d": None,
    })

    id3 = next_patient_id(hospital, "Cardiology")
    assert id3 == "HA-CAR-0003"

