"""Synthetic clinical patient record generator.

Generates 1,050 standardized clinical patient records across 3 hospitals,
5 departments, 10 diseases per department, and 7 patients per disease.
"""
from datetime import date, datetime, timedelta
import random
import re
from typing import Any, Optional

import config
from scripts.synthetic.disease_profiles import DATA as DISEASE_PROFILES
from src.node.dx_vocab import CONCEPTS_BY_ID, normalize

HOSPITAL_KEYS = {
    "Siddaganga Multispeciality Hospital": "SMH",
    "MS Ramaiah Hospital": "MSR",
    "BGS Multispeciality Hospital": "BGS",
}

DEPARTMENT_KEYS = {
    "Cardiology": "CAR",
    "Dermatology": "DER",
    "Nephrology": "NEP",
    "Neurology": "NEU",
    "Oncology": "ONC",
}

DEPT_DISEASES: dict[str, list[str]] = {
    "Cardiology": [
        "coronary_artery_disease",
        "myocardial_infarction",
        "heart_failure",
        "atrial_fibrillation",
        "hypertension",
        "dyslipidemia",
        "cardiomyopathy",
        "aortic_stenosis",
        "peripheral_artery_disease",
        "unstable_angina",
    ],
    "Dermatology": [
        "psoriasis",
        "atopic_dermatitis",
        "acne_vulgaris",
        "vitiligo",
        "urticaria",
        "dermatophytosis",
        "scabies",
        "cellulitis",
        "alopecia_areata",
        "seborrheic_dermatitis",
    ],
    "Nephrology": [
        "ckd_stage_3",
        "ckd_stage_4",
        "acute_kidney_injury",
        "nephrotic_syndrome",
        "glomerulonephritis",
        "diabetic_nephropathy",
        "kidney_stone",
        "polycystic_kidney_disease",
        "urinary_tract_infection",
        "hypertensive_nephropathy",
    ],
    "Neurology": [
        "stroke",
        "tia",
        "epilepsy",
        "migraine",
        "parkinson_disease",
        "alzheimer_disease",
        "multiple_sclerosis",
        "peripheral_neuropathy",
        "guillain_barre_syndrome",
        "bell_palsy",
    ],
    "Oncology": [
        "breast_cancer",
        "lung_cancer",
        "colorectal_cancer",
        "prostate_cancer",
        "cervical_cancer",
        "oral_cancer",
        "gastric_cancer",
        "lymphoma",
        "leukemia",
        "ovarian_cancer",
    ],
}

MALE_FIRST_NAMES = [
    "Rajesh", "Ramesh", "Suresh", "Anand", "Vijay", "Karthik", "Prakash", "Venkatesh",
    "Harish", "Vinay", "Deepak", "Sandeep", "Manjunath", "Raghavendra", "Prashanth",
    "Chetan", "Ravi", "Kiran", "Sunil", "Manoj", "Arjun", "Pradeep", "Mohan", "Naveen",
    "Bharath", "Srinivas", "Girish", "Satish", "Mahesh", "Ganesh", "Ashok", "Santosh",
    "Shashi", "Nagendra", "Somesh", "Sharath", "Pramod", "Nikhil", "Rohit", "Varun",
    "Aditya", "Vishal", "Akshay", "Gautam", "Darshan", "Hemant", "Jagadish", "Kishore",
]

FEMALE_FIRST_NAMES = [
    "Lakshmi", "Sunita", "Priya", "Deepa", "Shweta", "Kavitha", "Ananya", "Rekha",
    "Geetha", "Malathi", "Pooja", "Shilpa", "Divya", "Sowmya", "Vidya", "Roopa",
    "Shobha", "Vani", "Meena", "Asha", "Usha", "Sneha", "Radhika", "Swathi",
    "Nandini", "Bhavana", "Anupama", "Pallavi", "Archana", "Manjula", "Suma", "Padma",
    "Sharada", "Chaitra", "Lavanya", "Harini", "Spoorthi", "Tejaswini", "Chandana",
    "Sushma", "Nisha", "Aparna", "Varsha", "Shruti", "Krupa", "Sahana", "Kalyani",
]

LAST_NAMES = [
    "Rao", "Murthy", "Kumar", "Sharma", "Gowda", "Bhat", "Hegde", "Kulkarni",
    "Patil", "Deshpande", "Shenoy", "Kamath", "Prabhu", "Pai", "Joshi", "Shetty",
    "Reddy", "Nayak", "Iyer", "Iyengar", "Prasad", "Shastry", "Acharya", "Menon",
    "Pillai", "Nair", "Vaidya", "Deshmukh", "Chavan", "Nadkarni", "Saldanha", "Dsouza",
]

LOCALITIES = [
    ("Indiranagar, Bengaluru, Karnataka", "560038"),
    ("Jayanagar, Bengaluru, Karnataka", "560011"),
    ("Koramangala, Bengaluru, Karnataka", "560034"),
    ("Malleshwaram, Bengaluru, Karnataka", "560003"),
    ("Rajajinagar, Bengaluru, Karnataka", "560010"),
    ("Whitefield, Bengaluru, Karnataka", "560066"),
    ("HSR Layout, Bengaluru, Karnataka", "560102"),
    ("Basavanagudi, Bengaluru, Karnataka", "560004"),
    ("Hebbal, Bengaluru, Karnataka", "560024"),
    ("Yelahanka, Bengaluru, Karnataka", "560064"),
    ("BTM Layout, Bengaluru, Karnataka", "560076"),
    ("Vijayanagar, Bengaluru, Karnataka", "560040"),
]

PHYSICIANS: dict[str, dict[str, list[str]]] = {
    "Siddaganga Multispeciality Hospital": {
        "Cardiology": ["Dr. Suresh Shenoy", "Dr. Geetha Rao", "Dr. Anand Hegde"],
        "Dermatology": ["Dr. Priya Kulkarni", "Dr. Rajesh Nayak", "Dr. Sunita Bhat"],
        "Nephrology": ["Dr. Karthik Murthy", "Dr. Vidya Kamath", "Dr. Harish Prabhu"],
        "Neurology": ["Dr. Venkatesh Joshi", "Dr. Deepa Deshpande", "Dr. Sandeep Pai"],
        "Oncology": ["Dr. Prakash Iyer", "Dr. Malathi Patil", "Dr. Vinay Gowda"],
    },
    "MS Ramaiah Hospital": {
        "Cardiology": ["Dr. Manjunath Reddy", "Dr. Shweta Shetty", "Dr. Chetan Prasad"],
        "Dermatology": ["Dr. Ananya Nair", "Dr. Prashanth Acharya", "Dr. Rekha Menon"],
        "Nephrology": ["Dr. Raghavendra Iyengar", "Dr. Pooja Shastry", "Dr. Ravi Deshmukh"],
        "Neurology": ["Dr. Kiran Nadkarni", "Dr. Sowmya Pillai", "Dr. Sunil Vaidya"],
        "Oncology": ["Dr. Manoj Saldanha", "Dr. Shilpa Chavan", "Dr. Arjun Dsouza"],
    },
    "BGS Multispeciality Hospital": {
        "Cardiology": ["Dr. Pradeep Bhat", "Dr. Roopa Rao", "Dr. Mohan Kumar"],
        "Dermatology": ["Dr. Naveen Hegde", "Dr. Shobha Shenoy", "Dr. Bharath Kamath"],
        "Nephrology": ["Dr. Srinivas Pai", "Dr. Vani Kulkarni", "Dr. Girish Nayak"],
        "Neurology": ["Dr. Satish Deshpande", "Dr. Meena Murthy", "Dr. Mahesh Joshi"],
        "Oncology": ["Dr. Ganesh Prabhu", "Dr. Asha Gowda", "Dr. Ashok Patil"],
    },
}

# Hospital outcome mixes (vary by hospital within +/- 8 points around baseline)
# Improved 55-70%, Stable 15-25%, Unresponsive 5-10%, Adverse Reaction 3-8%
HOSPITAL_OUTCOME_WEIGHTS = {
    "Siddaganga Multispeciality Hospital": {"Improved": 68, "Stable": 18, "Unresponsive": 8, "Adverse Reaction": 6},
    "MS Ramaiah Hospital": {"Improved": 62, "Stable": 22, "Unresponsive": 10, "Adverse Reaction": 6},
    "BGS Multispeciality Hospital": {"Improved": 56, "Stable": 25, "Unresponsive": 11, "Adverse Reaction": 8},
}

BASE_DATE = date(2026, 3, 15)


def validate_tab2_record(record: dict[str, Any]) -> tuple[bool, str]:
    """Validate that record strictly matches Tab 2 patient ingestion contract."""
    req_top = ["patient_id", "hospital", "department", "physician", "visit_date", "personal", "history", "clinical", "timeline", "outcome"]
    for k in req_top:
        if k not in record:
            return False, f"Missing required top-level key: {k}"

    if record["hospital"] not in config.HOSPITALS:
        return False, f"Invalid hospital: {record['hospital']}"

    if record["department"] not in config.DEPARTMENTS:
        return False, f"Invalid department: {record['department']}"

    # Personal validation
    p = record.get("personal", {})
    p_req = ["full_name", "dob", "age", "gender", "phone", "email", "address", "emergency_contact_name"]
    for k in p_req:
        if not p.get(k):
            return False, f"Missing personal field: {k}"

    if p["gender"] not in ("M", "F"):
        return False, f"Invalid gender: {p['gender']}"

    email = p["email"]
    if not (email.endswith("@example.org") or email.endswith("@example.com")):
        return False, f"Email must be @example.org or @example.com, got {email}"

    # Verify age and DOB consistency
    try:
        dob_dt = date.fromisoformat(p["dob"])
        visit_dt = date.fromisoformat(record["visit_date"])
        computed_age = visit_dt.year - dob_dt.year - ((visit_dt.month, visit_dt.day) < (dob_dt.month, dob_dt.day))
        if abs(computed_age - p["age"]) > 1:
            return False, f"Age {p['age']} does not match DOB {p['dob']} for visit date {record['visit_date']}"
    except Exception as e:
        return False, f"Date parsing error: {e}"

    # Clinical validation
    c = record.get("clinical", {})
    primary_dx = c.get("primary_diagnosis", "")
    norm_dx = normalize(primary_dx)
    if not norm_dx:
        return False, f"Primary diagnosis does not map to Concept: {primary_dx}"

    for comorb in c.get("comorbidities", []):
        norm_cm = normalize(comorb)
        if not norm_cm:
            return False, f"Comorbidity does not map to Concept: {comorb}"

    vitals = c.get("vitals", {})
    for vk in ["bp_systolic", "bp_diastolic", "creatinine", "egfr", "glucose"]:
        if vk not in vitals:
            return False, f"Missing vital: {vk}"

    # Timeline validation
    tl = record.get("timeline", [])
    if not (3 <= len(tl) <= 6):
        return False, f"Timeline must have 3-6 steps, got {len(tl)}"
    for step in tl:
        for sk in ["day", "symptoms", "vitals", "interventions"]:
            if sk not in step:
                return False, f"Timeline step missing key: {sk}"

    # Outcome validation
    o = record.get("outcome", {})
    if o.get("status") not in config.STATUS_OPTIONS:
        return False, f"Invalid outcome status: {o.get('status')}"

    if "effective_drugs" not in o or "contraindicated_drugs" not in o:
        return False, "Outcome missing drug lists"

    if not o.get("summary"):
        return False, "Outcome summary cannot be empty"

    if o.get("treatment_changed") and o.get("change_reason") not in config.CHANGE_REASONS:
        return False, f"Invalid change reason: {o.get('change_reason')}"

    return True, ""


def _deterministic_name(global_patient_num: int, female: bool) -> tuple[str, str, str]:
    """Generate distinct fictional name and emergency contact deterministically without collisions."""
    first_names = FEMALE_FIRST_NAMES if female else MALE_FIRST_NAMES
    em_first_names = MALE_FIRST_NAMES if female else FEMALE_FIRST_NAMES

    fn_idx = (global_patient_num - 1) % len(first_names)
    ln_idx = ((global_patient_num - 1) // len(first_names)) % len(LAST_NAMES)

    fn = first_names[fn_idx]
    ln = LAST_NAMES[ln_idx]
    full_name = f"{fn} {ln}"

    em_fn = em_first_names[(fn_idx + 5) % len(em_first_names)]
    em_name = f"{em_fn} {ln}"
    return full_name, fn, em_name


def generate_patient_record(
    hospital: str,
    department: str,
    disease_id: str,
    patient_idx: int,
    seed: int,
    global_patient_num: int = 1,
) -> dict[str, Any]:
    """Generate a single clinically plausible patient record strictly following Tab 2 schema."""
    rng = random.Random(seed)
    profile = DISEASE_PROFILES[disease_id]

    # Gender selection based on profile ratio
    is_female = rng.random() < profile["female_ratio"]
    gender = "F" if is_female else "M"

    # Age and DOB
    min_age, max_age = profile["age_range"]
    age = rng.randint(min_age, max_age)

    # Date of visit spread over last 52 weeks (364 days)
    # Check for planted scabies outbreak at BGS in weeks 51-52
    if hospital == "BGS Multispeciality Hospital" and disease_id == "scabies":
        days_back = rng.randint(2, 14)  # within most recent 2 weeks
    else:
        days_back = rng.randint(14, 360)
    visit_dt = BASE_DATE - timedelta(days=days_back)
    visit_date_str = visit_dt.isoformat()

    # DOB aligned with visit date
    birth_year = visit_dt.year - age
    birth_month = rng.randint(1, 12)
    birth_day = rng.randint(1, 28)
    dob_dt = date(birth_year, birth_month, birth_day)
    # Adjust age if birthday hasn't occurred yet in visit year
    if (visit_dt.month, visit_dt.day) < (dob_dt.month, dob_dt.day):
        dob_dt = date(birth_year - 1, birth_month, birth_day)
    dob_str = dob_dt.isoformat()

    # Identity
    full_name, first_name, emergency_name = _deterministic_name(global_patient_num, is_female)
    clean_fn = re.sub(r"[^a-zA-Z]", "", first_name).lower()
    clean_ln = re.sub(r"[^a-zA-Z]", "", full_name.split()[-1]).lower()
    domain = "example.org" if (global_patient_num % 2 == 1) else "example.com"
    email = f"{clean_fn}.{clean_ln}.{global_patient_num:04d}@{domain}"

    # Phone: fixed fictional Bangalore series
    phone = f"+91 984500{global_patient_num:04d}"
    em_phone = f"+91 984501{global_patient_num:04d}"

    # Address
    loc_street, pin = LOCALITIES[rng.randint(0, len(LOCALITIES) - 1)]
    house_num = rng.randint(10, 899)
    address = f"#{house_num}, {loc_street} - {pin}"

    # Department and Hospital code
    hosp_code = HOSPITAL_KEYS[hospital]
    dept_code = DEPARTMENT_KEYS[department]
    pid = f"{hosp_code}-{dept_code}-{patient_idx:04d}"

    # Physician selection
    physicians_list = PHYSICIANS[hospital][department]
    physician = physicians_list[rng.randint(0, len(physicians_list) - 1)]

    # Comorbidities from profile
    comorbidities: list[str] = []
    for cm, prob in profile.get("typical_comorbidities", {}).items():
        if rng.random() < prob:
            comorbidities.append(cm)

    # Vitals / Labs
    v_spec = profile["vitals"]
    bp_sys = rng.randint(*v_spec["bp_systolic"])
    bp_dia = rng.randint(*v_spec["bp_diastolic"])
    creat = round(rng.uniform(*v_spec["creatinine"]), 2)
    egfr = round(rng.uniform(*v_spec["egfr"]), 1)
    glucose = rng.randint(*v_spec["glucose"])

    # Prescribing logic with inter-hospital preference
    # SMH prefers drug 0, MSR prefers drug 1 or alt 0, BGS prefers alternative 0
    first_line = profile["first_line_drugs"]
    alt_drugs = profile["alternative_drugs"]
    avoid_list = profile["avoid_drugs"]

    if hospital == "Siddaganga Multispeciality Hospital":
        eff_drugs = [first_line[0]]
        if len(first_line) > 1 and rng.random() < 0.25:
            eff_drugs.append(first_line[1])
    elif hospital == "MS Ramaiah Hospital":
        if len(first_line) > 1:
            eff_drugs = [first_line[1]]
        elif alt_drugs:
            eff_drugs = [alt_drugs[0]]
        else:
            eff_drugs = [first_line[0]]
    else:  # BGS Multispeciality Hospital
        if alt_drugs:
            eff_drugs = [alt_drugs[0]]
        else:
            eff_drugs = [first_line[-1]]

    contra_drugs = rng.sample(avoid_list, min(len(avoid_list), rng.randint(1, 2))) if avoid_list else []

    # Outcome Status based on hospital outcome distribution
    weights = HOSPITAL_OUTCOME_WEIGHTS[hospital]
    statuses = list(weights.keys())
    w_values = [weights[s] for s in statuses]
    status = rng.choices(statuses, weights=w_values, k=1)[0]

    # Treatment change
    treatment_changed = status in ("Unresponsive", "Adverse Reaction") or rng.random() < 0.15
    change_reason = None
    if treatment_changed:
        if status == "Adverse Reaction":
            change_reason = "Adverse reaction"
        elif status == "Unresponsive":
            change_reason = "Inadequate response"
        else:
            reasons = profile.get("treatment_change_reasons", config.CHANGE_REASONS)
            change_reason = rng.choice(reasons)

    # Days to recovery
    if profile.get("is_acute") and status == "Improved":
        min_r, max_r = profile["days_to_recovery_range"]
        days_to_recovery = rng.randint(min_r, max_r)
    else:
        days_to_recovery = None

    # Admission / Readmission (30d)
    # Ensure realistic admission label (Yes/No/Unknown with at least 15 of each per hospital)
    adm_prob = profile.get("admission_prob", 0.15)
    roll = rng.random()
    if roll < adm_prob:
        admitted_30d = 1
    elif roll < 0.85:
        admitted_30d = 0
    else:
        admitted_30d = None

    # Clinical Summary: realistic clinician shorthand
    # Embed PII into ~20% of summaries to test privacy scrubbing
    tl_symptoms = profile["timeline_symptoms"]
    primary_label = profile["label"]
    eff_str = ", ".join(eff_drugs)
    has_pii_leak = (global_patient_num % 5 == 0)
    age_decade = (age // 10) * 10

    if has_pii_leak:
        summary_text = (
            f"Pt {full_name} ({phone}) residing in {loc_street.split(',')[0]} presented with {primary_label.lower()}. "
            f"Baseline vitals BP {bp_sys}/{bp_dia}, creatinine {creat}. "
            f"Managed with {eff_str}. Clinical response evaluated as {status.lower()}."
        )
    else:
        summary_text = (
            f"Patient in their {age_decade}s ({gender}) presenting with {primary_label.lower()} and {', '.join(comorbidities) if comorbidities else 'no prior comorbidities'}. "
            f"Admission vitals: BP {bp_sys}/{bp_dia}, creatinine {creat} mg/dL, eGFR {egfr} ml/min. "
            f"Initiated on {eff_str}. Outcome: {status}. Follow-up advised."
        )

    # Timeline (4 steps)
    timeline = [
        {
            "day": "Day 1",
            "symptoms": tl_symptoms[0],
            "vitals": f"BP {bp_sys}/{bp_dia}, HR {rng.randint(68, 92)}",
            "interventions": f"Initial clinical assessment, basic labs sent, started on {eff_drugs[0]}",
        },
        {
            "day": "Day 3",
            "symptoms": tl_symptoms[1],
            "vitals": f"BP {max(105, bp_sys - rng.randint(5, 15))}/{max(65, bp_dia - rng.randint(3, 10))}",
            "interventions": "Treatment tolerance evaluated, lab parameters reviewed",
        },
        {
            "day": "Day 7",
            "symptoms": tl_symptoms[2],
            "vitals": "Hemodynamically stable, afebrile",
            "interventions": "Regimen titrated to target dose, lifestyle counseling given",
        },
        {
            "day": "Day 14",
            "symptoms": tl_symptoms[3],
            "vitals": "Vitals within targeted therapeutic range",
            "interventions": "Discharge / outpatient follow-up plan scheduled, prescription provided",
        },
    ]

    record: dict[str, Any] = {
        "patient_id": pid,
        "hospital": hospital,
        "department": department,
        "physician": physician,
        "visit_date": visit_date_str,
        "version": 1,
        "synthetic": True,
        "personal": {
            "full_name": full_name,
            "dob": dob_str,
            "age": age,
            "gender": gender,
            "phone": phone,
            "email": email,
            "address": address,
            "emergency_contact_name": emergency_name,
            "emergency_contact_phone": em_phone,
        },
        "history": {
            "past_medical": f"History of {', '.join(comorbidities)}" if comorbidities else "No significant past medical history",
            "surgical": "None reported" if rng.random() < 0.75 else "Appendectomy 10 yrs ago",
            "family": "Non-contributory" if rng.random() < 0.6 else "Family history positive for cardiovascular disease",
            "social": "Non-smoker, non-drinker",
            "current_medications": ", ".join(eff_drugs),
        },
        "clinical": {
            "primary_diagnosis": primary_label,
            "comorbidities": comorbidities,
            "allergies": ["Penicillin"] if rng.random() < 0.08 else [],
            "vitals": {
                "bp_systolic": bp_sys,
                "bp_diastolic": bp_dia,
                "creatinine": creat,
                "egfr": egfr,
                "glucose": glucose,
            },
        },
        "uploads": [],
        "timeline": timeline,
        "outcome": {
            "status": status,
            "effective_drugs": eff_drugs,
            "contraindicated_drugs": contra_drugs,
            "summary": summary_text,
            "days_to_recovery": days_to_recovery,
            "admitted_30d": admitted_30d,
            "admitted_or_readmitted_30d": admitted_30d,
            "treatment_changed": treatment_changed,
            "change_reason": change_reason,
        },
    }
    return record


def generate_planned_records() -> list[dict[str, Any]]:
    """Generate the complete set of 1,050 planned synthetic records (3x5x10x7)."""
    hospitals = [
        "Siddaganga Multispeciality Hospital",
        "MS Ramaiah Hospital",
        "BGS Multispeciality Hospital",
    ]
    departments = ["Cardiology", "Dermatology", "Nephrology", "Neurology", "Oncology"]

    records: list[dict[str, Any]] = []
    global_patient_num = 1

    # Base seed for reproducibility
    seed_offsets = {
        "Siddaganga Multispeciality Hospital": 100000,
        "MS Ramaiah Hospital": 200000,
        "BGS Multispeciality Hospital": 300000,
    }

    for hospital in hospitals:
        base_hosp_seed = seed_offsets[hospital]
        patient_idx = 1
        for dept in departments:
            diseases = DEPT_DISEASES[dept]
            for disease_id in diseases:
                for case_num in range(1, 8):  # exactly 7 cases per disease
                    case_seed = base_hosp_seed + (patient_idx * 13) + (case_num * 7)
                    rec = generate_patient_record(
                        hospital=hospital,
                        department=dept,
                        disease_id=disease_id,
                        patient_idx=patient_idx,
                        seed=case_seed,
                        global_patient_num=global_patient_num,
                    )
                    records.append(rec)
                    patient_idx += 1
                    global_patient_num += 1

    return records
