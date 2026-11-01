from typing import Any, Optional

FEATURE_NAMES: list[str] = [
    "age_mid",
    "gender_male",
    "egfr",
    "creatinine",
    "glucose",
    "bp_systolic",
    "comorbidity_count",
    "has_diabetes",
    "has_ckd",
    "has_hypertension",
    "has_heart_failure",
    "timeline_days",
    "n_interventions",
    "poor_response",
]

DEFAULT_MEDIANS: dict[str, float] = {
    "age_mid": 65.0,
    "egfr": 60.0,
    "creatinine": 1.1,
    "glucose": 115.0,
    "bp_systolic": 130.0,
    "timeline_days": 1.0,
    "n_interventions": 1.0,
}

FRIENDLY_REASONS: dict[str, tuple[str, str]] = {
    "glucose": ("high blood sugar", "controlled blood sugar"),
    "poor_response": ("slow response to therapy", "favorable treatment response"),
    "egfr": ("preserved kidney function", "reduced kidney function"),
    "age_mid": ("advanced patient age", "younger patient age"),
    "bp_systolic": ("elevated blood pressure", "normotensive blood pressure"),
    "comorbidity_count": ("multiple chronic comorbidities", "few comorbidities"),
    "has_heart_failure": ("underlying heart failure", "no heart failure"),
    "has_ckd": ("chronic kidney disease", "no renal disease"),
    "has_diabetes": ("diabetic comorbidity", "no diabetes"),
    "has_hypertension": ("hypertensive condition", "no hypertension"),
    "creatinine": ("elevated creatinine", "normal creatinine"),
    "n_interventions": ("multiple clinical interventions", "standard intervention"),
    "timeline_days": ("prolonged observation duration", "short episode duration"),
}


def card_to_features(
    card: dict[str, Any], medians: Optional[dict[str, float]] = None
) -> list[float]:
    """Extract numeric feature vector from card representation, imputing missing values."""
    meds = medians or DEFAULT_MEDIANS

    age_val = card.get("age_mid")
    age_mid = float(age_val) if age_val is not None else meds.get("age_mid", 65.0)

    gender_str = str(card.get("gender", "")).upper()
    gender_male = 1.0 if gender_str.startswith("M") else 0.0

    egfr_val = card.get("egfr")
    egfr = float(egfr_val) if egfr_val is not None else meds.get("egfr", 60.0)

    creat_val = card.get("creatinine")
    creatinine = (
        float(creat_val) if creat_val is not None else meds.get("creatinine", 1.1)
    )

    glu_val = card.get("glucose")
    glucose = (
        float(glu_val) if glu_val is not None else meds.get("glucose", 115.0)
    )

    bp_val = card.get("bp_systolic")
    bp_systolic = (
        float(bp_val) if bp_val is not None else meds.get("bp_systolic", 130.0)
    )

    comorbs_raw = card.get("comorbidities_csv") or card.get("comorbidities", "")
    comorbs_list = (
        [c.strip() for c in comorbs_raw.split(",") if c.strip()]
        if isinstance(comorbs_raw, str)
        else list(comorbs_raw)
    )
    comorbidity_count = float(len(comorbs_list))

    full_context = (
        str(card.get("primary_diagnosis", "")) + " " + " ".join(comorbs_list)
    ).lower()
    has_diabetes = 1.0 if any(k in full_context for k in ["diabet", "t2dm"]) else 0.0
    has_ckd = 1.0 if any(k in full_context for k in ["ckd", "kidney", "renal"]) else 0.0
    has_hypertension = (
        1.0 if any(k in full_context for k in ["hypertens", "htn", "bp"]) else 0.0
    )
    has_heart_failure = (
        1.0 if any(k in full_context for k in ["heart fail", "chf", "hf"]) else 0.0
    )

    days_val = card.get("timeline_days")
    timeline_days = (
        float(days_val) if days_val is not None else meds.get("timeline_days", 1.0)
    )

    interv_val = card.get("n_interventions")
    n_interventions = (
        float(interv_val)
        if interv_val is not None
        else meds.get("n_interventions", 1.0)
    )

    status_str = str(card.get("status", "")).lower()
    poor_response = (
        1.0
        if any(s in status_str for s in ["stable", "unresponsive", "adverse"])
        else 0.0
    )

    return [
        age_mid,
        gender_male,
        egfr,
        creatinine,
        glucose,
        bp_systolic,
        comorbidity_count,
        has_diabetes,
        has_ckd,
        has_hypertension,
        has_heart_failure,
        timeline_days,
        n_interventions,
        poor_response,
    ]


def format_reason(feature_name: str, direction: bool) -> str:
    """Format human-readable clinical explanation for a predictive feature."""
    if feature_name in FRIENDLY_REASONS:
        pair = FRIENDLY_REASONS[feature_name]
        return pair[0] if direction else pair[1]
    return f"{feature_name.replace('_', ' ')} variation"
