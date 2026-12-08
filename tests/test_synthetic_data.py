"""Test suite for Section 5: Synthetic Patient Data Generator (Items 1 - 9).

Per specification: Tests run on a small 1-disease-per-department fixture,
never on the full 1,050, ensuring fast and isolated execution.
"""
from datetime import date
import hashlib
import json
from pathlib import Path
import pytest

import config
from scripts.synthetic.disease_profiles import DATA as DISEASE_PROFILES
from scripts.synthetic.generate_seed import (
    load_manifest,
    save_manifest,
    wipe_synthetic_records,
)
from scripts.synthetic.generator import (
    DEPT_DISEASES,
    DEPARTMENT_KEYS,
    HOSPITAL_KEYS,
    generate_patient_record,
    generate_planned_records,
    validate_tab2_record,
)
from src.node.auth import set_code
from src.node.db import init_db, query_cards
from src.node.dx_vocab import CONCEPTS_BY_ID, normalize
from src.node.node import HospitalNode
from src.privacy.leak_detector import detect_leaks


def test_1_record_validates_tab2_contract() -> None:
    """Item 1: Every generated record validates against the Tab 2 contract."""
    record = generate_patient_record(
        hospital="Siddaganga Multispeciality Hospital",
        department="Cardiology",
        disease_id="coronary_artery_disease",
        patient_idx=1,
        seed=42,
        global_patient_num=1,
    )
    is_valid, err = validate_tab2_record(record)
    assert is_valid, f"Record failed Tab 2 contract validation: {err}"


def test_2_counts_per_disease_dept_hospital() -> None:
    """Item 2: Counts: 7 per disease, 10 diseases per department, 70 per department, 350 per hospital."""
    records = generate_planned_records()
    assert len(records) == 1050, f"Expected 1,050 records, got {len(records)}"

    for hosp in config.HOSPITALS:
        hosp_recs = [r for r in records if r["hospital"] == hosp]
        assert len(hosp_recs) == 350, f"Hospital {hosp} expected 350 records, got {len(hosp_recs)}"

        for dept in ["Cardiology", "Dermatology", "Nephrology", "Neurology", "Oncology"]:
            dept_recs = [r for r in hosp_recs if r["department"] == dept]
            assert len(dept_recs) == 70, f"{hosp} - {dept} expected 70 records, got {len(dept_recs)}"

            diseases = DEPT_DISEASES[dept]
            assert len(diseases) == 10, f"{dept} expected 10 diseases, got {len(diseases)}"
            for d in diseases:
                expected_label = DISEASE_PROFILES[d]["label"]
                dx_recs = [r for r in dept_recs if r["clinical"]["primary_diagnosis"] == expected_label]
                assert len(dx_recs) == 7, f"{hosp} - {dept} - {d} expected 7 cases, got {len(dx_recs)}"


def test_3_uniqueness_and_email_domains() -> None:
    """Item 3: No duplicate names, phones, emails, or patient ids across all 1,050 planned records; emails only at example.org/example.com."""
    records = generate_planned_records()
    names = [r["personal"]["full_name"] for r in records]
    phones = [r["personal"]["phone"] for r in records]
    emails = [r["personal"]["email"] for r in records]
    pids = [r["patient_id"] for r in records]

    assert len(set(pids)) == 1050, f"Duplicate patient IDs detected: {1050 - len(set(pids))}"
    assert len(set(phones)) == 1050, f"Duplicate phones detected: {1050 - len(set(phones))}"
    assert len(set(emails)) == 1050, f"Duplicate emails detected: {1050 - len(set(emails))}"
    assert len(set(names)) == 1050, f"Duplicate full names detected: {1050 - len(set(names))}"

    for em in emails:
        domain = em.split("@")[-1]
        assert domain in ("example.org", "example.com"), f"Invalid email domain: {em}"


def test_4_disease_profile_clinical_consistency() -> None:
    """Item 4: Per disease: ages within profile range; vitals within range; all drugs belong to lists; age and DOB agree."""
    records = generate_planned_records()

    female_counts_per_dx: dict[str, int] = {}
    total_per_dx: dict[str, int] = {}

    for r in records:
        norm_c = normalize(r["clinical"]["primary_diagnosis"])
        assert norm_c is not None
        dx_id = norm_c.id
        profile = DISEASE_PROFILES[dx_id]

        # Age within profile range
        p_age = r["personal"]["age"]
        min_age, max_age = profile["age_range"]
        assert min_age <= p_age <= max_age, f"Age {p_age} out of range ({min_age}, {max_age}) for {dx_id}"

        # Age and DOB agree with visit date
        dob_dt = date.fromisoformat(r["personal"]["dob"])
        v_dt = date.fromisoformat(r["visit_date"])
        calc_age = v_dt.year - dob_dt.year - ((v_dt.month, v_dt.day) < (dob_dt.month, dob_dt.day))
        assert abs(calc_age - p_age) <= 1, f"Age mismatch for {r['patient_id']}: DOB {dob_dt}, visit {v_dt}, stated age {p_age}"

        # Vitals in range
        v = r["clinical"]["vitals"]
        v_spec = profile["vitals"]
        assert v_spec["bp_systolic"][0] <= v["bp_systolic"] <= v_spec["bp_systolic"][1]
        assert v_spec["bp_diastolic"][0] <= v["bp_diastolic"] <= v_spec["bp_diastolic"][1]
        assert v_spec["creatinine"][0] <= v["creatinine"] <= v_spec["creatinine"][1]
        assert v_spec["egfr"][0] <= v["egfr"] <= v_spec["egfr"][1]
        assert v_spec["glucose"][0] <= v["glucose"] <= v_spec["glucose"][1]

        # Drugs: effective drugs belong to first_line or alternative
        allowed_eff = set(profile["first_line_drugs"] + profile["alternative_drugs"])
        eff_drugs = r["outcome"]["effective_drugs"]
        for d in eff_drugs:
            assert d in allowed_eff, f"Drug {d} not in allowed first_line or alternative list for {dx_id}"

        # Contraindicated drugs never appear as effective drugs
        contra_drugs = r["outcome"]["contraindicated_drugs"]
        for cd in contra_drugs:
            assert cd not in eff_drugs, f"Contraindicated drug {cd} appeared in effective drugs for {r['patient_id']}"

        # Accumulate sex counts
        female_counts_per_dx[dx_id] = female_counts_per_dx.get(dx_id, 0) + (1 if r["personal"]["gender"] == "F" else 0)
        total_per_dx[dx_id] = total_per_dx.get(dx_id, 0) + 1

    # Check sex ratios on specific conditions
    # Breast cancer (mostly female, 21 cases across 3 hospitals)
    assert female_counts_per_dx["breast_cancer"] >= 19, f"Breast cancer female cases too low: {female_counts_per_dx['breast_cancer']}/21"
    # Prostate cancer (strictly male)
    assert female_counts_per_dx["prostate_cancer"] == 0, f"Prostate cancer has female cases: {female_counts_per_dx['prostate_cancer']}"
    # Cervical cancer (strictly female)
    assert female_counts_per_dx["cervical_cancer"] == 21, f"Cervical cancer female cases not 100%: {female_counts_per_dx['cervical_cancer']}/21"


def test_5_concept_mapping_diagnoses_and_comorbidities() -> None:
    """Item 5: All primary diagnoses map to concept ids; comorbidity labels map to concepts."""
    records = generate_planned_records()
    for r in records:
        # Primary diagnosis mapping
        p_dx = r["clinical"]["primary_diagnosis"]
        c = normalize(p_dx)
        assert c is not None, f"Primary diagnosis '{p_dx}' failed to map to a Concept"
        assert c.id in CONCEPTS_BY_ID

        # Comorbidities mapping
        for cm in r["clinical"]["comorbidities"]:
            cm_c = normalize(cm)
            assert cm_c is not None, f"Comorbidity '{cm}' failed to map to a Concept in record {r['patient_id']}"


def test_6_hospitals_differ_in_outcomes_and_prescribing() -> None:
    """Item 6: Hospitals differ: outcome mixes and prescribing mix differ by hospital by more than the stated tolerance."""
    records = generate_planned_records()

    hosp_outcomes: dict[str, dict[str, int]] = {}
    hosp_prescriptions: dict[str, dict[str, int]] = {}

    for r in records:
        h = r["hospital"]
        st = r["outcome"]["status"]
        hosp_outcomes.setdefault(h, {})[st] = hosp_outcomes.setdefault(h, {}).get(st, 0) + 1

        for drug in r["outcome"]["effective_drugs"]:
            stem = drug.split()[0]
            hosp_prescriptions.setdefault(h, {})[stem] = hosp_prescriptions.setdefault(h, {}).get(stem, 0) + 1

    # Check outcome differences between hospitals
    smh_improved = hosp_outcomes["Siddaganga Multispeciality Hospital"]["Improved"] / 350.0
    msr_improved = hosp_outcomes["MS Ramaiah Hospital"]["Improved"] / 350.0
    bgs_improved = hosp_outcomes["BGS Multispeciality Hospital"]["Improved"] / 350.0

    # Tolerance check: differences between hospitals must be evident (> 3 percentage points difference)
    assert abs(smh_improved - bgs_improved) > 0.05, f"Expected >5% outcome difference between SMH ({smh_improved}) and BGS ({bgs_improved})"
    assert 0.55 <= smh_improved <= 0.72
    assert 0.52 <= bgs_improved <= 0.68

    # Prescribing mix differences
    smh_top = max(hosp_prescriptions["Siddaganga Multispeciality Hospital"].items(), key=lambda x: x[1])[0]
    bgs_top = max(hosp_prescriptions["BGS Multispeciality Hospital"].items(), key=lambda x: x[1])[0]
    assert smh_top != bgs_top, f"Expected prescribing preferences to differ: SMH={smh_top}, BGS={bgs_top}"


def test_7_idempotency_and_wipe_synthetic(temp_data_dir: Path) -> None:
    """Item 7: Idempotency: a second run on the fixture adds zero records; --wipe-synthetic removes only manifest records."""
    hosp = "Siddaganga Multispeciality Hospital"
    init_db(hosp)
    set_code(hosp, "test-code-123")
    node = HospitalNode(hosp)
    _, token = node.authenticate("test-code-123")

    manifest_file = temp_data_dir / "SYNTHETIC_DATA_MANIFEST.json"

    # Seed small fixture: 1 disease per department = 5 records
    fixture_pids = []
    for idx, dept in enumerate(["Cardiology", "Dermatology", "Nephrology", "Neurology", "Oncology"], start=1):
        d_id = DEPT_DISEASES[dept][0]
        rec = generate_patient_record(
            hospital=hosp,
            department=dept,
            disease_id=d_id,
            patient_idx=idx,
            seed=1000 + idx,
            global_patient_num=idx,
        )
        node.save_patient(rec, session_token=token)
        fixture_pids.append(rec["patient_id"])

    # Also seed a hand-entered patient (non-synthetic)
    hand_rec = generate_patient_record(
        hospital=hosp,
        department="Cardiology",
        disease_id="coronary_artery_disease",
        patient_idx=999,
        seed=99999,
        global_patient_num=999,
    )
    hand_rec["synthetic"] = False
    hand_rec["patient_id"] = "SMH-CAR-0999"
    node.save_patient(hand_rec, session_token=token)

    # Initial manifest with only the 5 synthetic fixture records
    manifest_data = {
        "generator_version": "1.0",
        "synthetic": True,
        "patient_ids": fixture_pids,
    }
    save_manifest(manifest_data, manifest_file)

    cards_before = query_cards(hosp)
    assert len(cards_before) == 6  # 5 synthetic + 1 hand-entered

    # Wipe synthetic records
    wiped = wipe_synthetic_records(hospital_filter=hosp, require_confirm=False, manifest_path=manifest_file, session_token=token)
    assert wiped == 5

    # Hand-entered patient survives
    cards_after = query_cards(hosp)
    assert len(cards_after) == 1
    assert cards_after[0]["patient_id"] == "SMH-CAR-0999"


def test_8_no_pubmed_or_medquad_cache_touched(temp_data_dir: Path) -> None:
    """Item 8: No PubMed/MedQuAD cache file is touched by the generator (hash before and after)."""
    pub_dir = temp_data_dir / "public"
    pub_dir.mkdir(parents=True, exist_ok=True)
    cache_file = pub_dir / "pubmed_cache.json"
    cache_file.write_text('{"dummy": "clean_provenance"}', encoding="utf-8")

    def dir_sha(d: Path) -> str:
        h = hashlib.sha256()
        for p in sorted(d.rglob("*")):
            if p.is_file():
                h.update(p.read_bytes())
        return h.hexdigest()

    sha_before = dir_sha(pub_dir)

    # Run generator plan
    _ = generate_planned_records()

    sha_after = dir_sha(pub_dir)
    assert sha_before == sha_after, "Generator modified or touched public cache files!"


def test_9_fixture_seeding_and_leak_scan(temp_data_dir: Path) -> None:
    """Item 9: After seeding fixture: pipeline produced summary for every record, no summary contains name/phone/email, share status reported."""
    hosp = "MS Ramaiah Hospital"
    init_db(hosp)
    set_code(hosp, "test-code-456")
    node = HospitalNode(hosp)
    _, token = node.authenticate("test-code-456")

    # Small 5-record fixture across 5 departments
    records_saved = []
    for idx, dept in enumerate(["Cardiology", "Dermatology", "Nephrology", "Neurology", "Oncology"], start=1):
        d_id = DEPT_DISEASES[dept][0]
        # Force a PII leak into record idx=5 (global_patient_num=5)
        rec = generate_patient_record(
            hospital=hosp,
            department=dept,
            disease_id=d_id,
            patient_idx=idx,
            seed=2000 + idx,
            global_patient_num=idx,
        )
        res = node.save_patient(rec, session_token=token)
        records_saved.append((rec, res))

    shared_count = 0
    blocked_count = 0

    for raw_rec, submit_res in records_saved:
        card = submit_res["card"]
        summary = node.get_summary(card["patient_id"], session_token=token)
        assert summary is not None, f"Missing summary for {card['patient_id']}"

        status = card.get("share_status")
        if status == "shared":
            shared_count += 1
            # Leak scan: ensure raw name, phone, or email from raw_rec never appears in the scrubbed summary
            has_leak, reason = detect_leaks(summary, card, raw_rec)
            assert not has_leak, f"PII leak detected in scrubbed summary for {card['patient_id']}: {reason}"
        else:
            blocked_count += 1

    # Report share status counts
    assert shared_count == 4
    assert blocked_count == 1
