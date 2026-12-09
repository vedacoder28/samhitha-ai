"""Dry run test to build and validate all 300 patient records in memory."""
import json
import random
from datetime import date
from clinical_data import MALE_FIRST_NAMES, FEMALE_FIRST_NAMES, SURNAMES, LOCALITIES
from clinical_specs import CONDITION_SPECS
from src.node.dx_vocab import COMORBIDITIES, normalize
from src.geo.summary import build_summary
from src.privacy.leak_detector import detect_leaks

HOSPITALS = [
    ("Siddaganga Multispeciality Hospital", "SMH"),
    ("MS Ramaiah Hospital", "MSR"),
    ("BGS Multispeciality Hospital", "BGS"),
]

PHYSICIANS = {
    "Siddaganga Multispeciality Hospital": {
        "Cardiology": "Dr. Mahadeva Swamy",
        "Nephrology": "Dr. Shivakumar Hiremath",
        "Neurology": "Dr. Channabasappa Gouda",
        "Oncology": "Dr. Revathi Siddalingaiah",
        "Dermatology": "Dr. Basavaraj Patil",
    },
    "MS Ramaiah Hospital": {
        "Cardiology": "Dr. Harish Ramachandra",
        "Nephrology": "Dr. Venkatesh Prasad",
        "Neurology": "Dr. Meenakshi Sundaram",
        "Oncology": "Dr. Radhika Srinivasan",
        "Dermatology": "Dr. Sanjay Kulkarni",
    },
    "BGS Multispeciality Hospital": {
        "Cardiology": "Dr. Prakash Balagangadharan",
        "Nephrology": "Dr. Girish Adichunchanagiri",
        "Neurology": "Dr. Nirmalanandanatha Rao",
        "Oncology": "Dr. Soumya Swaminathan",
        "Dermatology": "Dr. Vijayalakshmi Deshmukh",
    },
}

DEPT_CODES = {
    "Cardiology": "CAR",
    "Nephrology": "NEP",
    "Neurology": "NEU",
    "Oncology": "ONC",
    "Dermatology": "DER",
}

RELATIVES = ["Spouse", "Daughter", "Son", "Brother", "Sister", "Parent", "Guardian"]


def build_all_300_records() -> list[dict]:
    records = []
    male_idx = 0
    female_idx = 0
    surname_idx = 0
    patient_global_idx = 0

    # Ensure deterministic generation
    rng = random.Random(42)

    for hosp_idx, (hosp_name, prefix) in enumerate(HOSPITALS):
        # We need department counters for sequential IDs: {dept: seq}
        dept_seq = {d: 0 for d in DEPT_CODES}

        # Iterate over 5 departments
        for dept in ["Cardiology", "Nephrology", "Neurology", "Oncology", "Dermatology"]:
            dept_conditions = [name for name, spec in CONDITION_SPECS.items() if spec["department"] == dept]
            assert len(dept_conditions) == 10, f"Expected 10 conditions for {dept}, got {len(dept_conditions)}"

            for cond_name in dept_conditions:
                spec = CONDITION_SPECS[cond_name]

                # 2 patients per condition for this hospital
                for local_patient_num in range(2):
                    variant_idx = hosp_idx * 2 + local_patient_num  # 0 to 5
                    dept_seq[dept] += 1
                    seq_num = dept_seq[dept]

                    pid = f"{prefix}-{DEPT_CODES[dept]}-{seq_num:04d}"

                    # Determine gender
                    if spec["gender_rule"] == "M":
                        gender = "Male"
                    elif spec["gender_rule"] == "F":
                        gender = "Female"
                    else:
                        gender = "Male" if (variant_idx % 2 == 0) else "Female"

                    # Name
                    if gender == "Male":
                        first = MALE_FIRST_NAMES[male_idx % len(MALE_FIRST_NAMES)]
                        male_idx += 1
                    else:
                        first = FEMALE_FIRST_NAMES[female_idx % len(FEMALE_FIRST_NAMES)]
                        female_idx += 1

                    last = SURNAMES[surname_idx % len(SURNAMES)]
                    surname_idx += 1
                    full_name = f"{first} {last}"

                    # Age
                    age_min, age_max = spec["age_min"], spec["age_max"]
                    # vary age systematically across 6 variants
                    step = (age_max - age_min) / 6.0
                    age = int(round(age_min + variant_idx * step))
                    age = max(age_min, min(age_max, age))

                    dob_month = ((variant_idx * 2 + local_patient_num * 3 + 1) % 12) + 1
                    dob_day = ((variant_idx * 4 + local_patient_num * 5 + 3) % 27) + 1
                    dob = f"{2026 - age}-{dob_month:02d}-{dob_day:02d}"

                    visit_month = ((variant_idx * 2 + 1) % 9) + 1
                    visit_day = ((variant_idx * 3 + 7) % 27) + 1
                    visit_date = f"2026-{visit_month:02d}-{visit_day:02d}"

                    phone = f"+91 9845{patient_global_idx + 10:04d} {1000 + (patient_global_idx % 9000)}"
                    email = f"{first.lower()}.{last.lower()}{patient_global_idx + 1}@healthmail.in"
                    address = LOCALITIES[patient_global_idx % len(LOCALITIES)]
                    em_contact = RELATIVES[variant_idx % len(RELATIVES)]

                    # Vitals
                    v_spec = spec["vitals"]
                    sys_v = rng.randint(v_spec["sys"][0], v_spec["sys"][1])
                    dia_v = rng.randint(v_spec["dia"][0], v_spec["dia"][1])
                    creat_v = round(rng.uniform(v_spec["creat"][0], v_spec["creat"][1]), 1)
                    egfr_v = round(rng.uniform(v_spec["egfr"][0], v_spec["egfr"][1]), 1)
                    gluc_v = rng.randint(v_spec["gluc"][0], v_spec["gluc"][1])

                    # Allergies
                    allergies = []
                    if variant_idx % 2 == 1 and spec["allergies"]:
                        allergies = [spec["allergies"][variant_idx % len(spec["allergies"])]]

                    # Outcome
                    treatment_changed = (variant_idx % 3 == 0)
                    change_reason = "Inadequate response" if treatment_changed else None
                    admitted_30d = (variant_idx == 0 and patient_global_idx % 7 == 0)

                    rec = {
                        "patient_id": pid,
                        "hospital": hosp_name,
                        "department": dept,
                        "physician": PHYSICIANS[hosp_name][dept],
                        "visit_date": visit_date,
                        "personal": {
                            "full_name": full_name,
                            "dob": dob,
                            "age": age,
                            "gender": gender,
                            "phone": phone,
                            "email": email,
                            "address": address,
                            "emergency_contact_name": em_contact,
                            "emergency_contact_phone": "",
                        },
                        "history": {
                            "past_medical": spec["past_medical"][variant_idx],
                            "surgical": "None" if variant_idx % 2 == 0 else "Prior uncomplicated appendectomy 8 years ago.",
                            "family": "No known hereditary disorders." if variant_idx % 2 == 1 else "Parent had cardiovascular disease.",
                            "social": "Non-smoker, non-drinker.",
                            "current_medications": spec["current_meds"][variant_idx],
                        },
                        "clinical": {
                            "primary_diagnosis": cond_name,
                            "comorbidities": spec["comorbidities"],
                            "allergies": allergies,
                            "vitals": {
                                "bp_systolic": sys_v,
                                "bp_diastolic": dia_v,
                                "creatinine": creat_v,
                                "egfr": egfr_v,
                                "glucose": gluc_v,
                            },
                        },
                        "uploads": [],
                        "timeline": spec["timelines"][variant_idx],
                        "outcome": {
                            "status": spec["statuses"][variant_idx],
                            "effective_drugs": spec["effective_drugs"],
                            "contraindicated_drugs": spec["contraindicated_drugs"],
                            "summary": spec["summaries"][variant_idx],
                            "days_to_recovery": spec["recovery_days"][variant_idx],
                            "admitted_or_readmitted_30d": admitted_30d,
                            "treatment_changed": treatment_changed,
                            "change_reason": change_reason,
                        },
                    }
                    records.append(rec)
                    patient_global_idx += 1

    return records


if __name__ == "__main__":
    recs = build_all_300_records()
    print(f"Total records built: {len(recs)}")
    assert len(recs) == 300, f"Expected 300 records, got {len(recs)}"

    # Check 1: Hospital counts
    hosp_counts = {}
    for r in recs:
        h = r["hospital"]
        hosp_counts[h] = hosp_counts.get(h, 0) + 1
    print("Hospital counts:", hosp_counts)
    for h, count in hosp_counts.items():
        assert count == 100, f"{h} count {count} != 100"

    # Check 2: Department counts per hospital
    dept_hosp_counts = {}
    for r in recs:
        key = (r["hospital"], r["department"])
        dept_hosp_counts[key] = dept_hosp_counts.get(key, 0) + 1
    for key, count in dept_hosp_counts.items():
        assert count == 20, f"{key} count {count} != 20"
    print("Department counts per hospital: exactly 20 per department across all 3 hospitals!")

    # Check 3: Diagnosis counts per hospital
    dx_hosp_counts = {}
    for r in recs:
        key = (r["hospital"], r["clinical"]["primary_diagnosis"])
        dx_hosp_counts[key] = dx_hosp_counts.get(key, 0) + 1
    for key, count in dx_hosp_counts.items():
        assert count == 2, f"{key} count {count} != 2"
    print("Diagnosis counts per hospital: exactly 2 per condition across all 50 conditions!")

    # Check 4: Uniqueness of patient IDs
    pids = [r["patient_id"] for r in recs]
    assert len(pids) == len(set(pids)), f"Duplicate patient IDs found! Unique: {len(set(pids))}"
    print(f"All {len(pids)} patient IDs are 100% globally unique!")

    # Check 5: Uniqueness of patient names
    names = [r["personal"]["full_name"] for r in recs]
    assert len(names) == len(set(names)), f"Duplicate patient names found! Unique: {len(set(names))}"
    print(f"All {len(names)} patient names are 100% unique!")

    # Check 6: Check privacy leaks on sample records
    print("Checking privacy leaks on first 10 records...")
    for i, r in enumerate(recs[:10]):
        summary, card, trace = build_summary(r)
        has_leak, reason = detect_leaks(summary, card, r)
        assert not has_leak, f"PII Leak on record {r['patient_id']}: {reason}"
        assert card["share_status"] == "shared", f"Record {r['patient_id']} share_status != shared"
    print("All sample records pass privacy checks and are verified 'shared'!")

    print("\nALL PRE-CHECKS PASSED WITH 100% SUCCESS!")
