import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Concept:
    """Standardized clinical diagnosis or comorbidity concept."""

    id: str
    label: str
    family: str
    synonyms: list[str] = field(default_factory=list)
    lay_terms: list[str] = field(default_factory=list)


CONCEPTS: list[Concept] = [
    # Endocrinology
    Concept(
        id="type_1_diabetes",
        label="Type 1 Diabetes",
        family="endocrinology",
        synonyms=[
            "type 1 diabetes mellitus",
            "type 1 diabetes",
            "t1dm",
            "t1d",
            "type i diabetes",
            "type i diabetes mellitus",
            "juvenile diabetes",
            "insulin dependent diabetes mellitus",
            "iddm",
        ],
        lay_terms=["childhood onset diabetes", "type 1 sugar"],
    ),
    Concept(
        id="type_2_diabetes",
        label="Type 2 Diabetes",
        family="endocrinology",
        synonyms=[
            "type 2 diabetes mellitus",
            "type 2 diabetes",
            "t2dm",
            "t2d",
            "type ii diabetes",
            "type ii diabetes mellitus",
            "adult onset diabetes",
            "non insulin dependent diabetes mellitus",
            "niddm",
        ],
        lay_terms=["adult diabetes", "type 2 sugar", "high blood sugar"],
    ),
    Concept(
        id="gestational_diabetes",
        label="Gestational Diabetes",
        family="endocrinology",
        synonyms=[
            "gestational diabetes mellitus",
            "gestational diabetes",
            "gdm",
            "pregnancy induced diabetes",
        ],
        lay_terms=["pregnancy diabetes", "sugar during pregnancy"],
    ),
    Concept(
        id="diabetes_insipidus",
        label="Diabetes Insipidus",
        family="endocrinology",
        synonyms=[
            "central diabetes insipidus",
            "nephrogenic diabetes insipidus",
            "diabetes insipidus",
            "di",
        ],
        lay_terms=["water diabetes", "excessive urination disorder"],
    ),
    Concept(
        id="prediabetes",
        label="Prediabetes",
        family="endocrinology",
        synonyms=[
            "impaired fasting glucose",
            "impaired glucose tolerance",
            "borderline diabetes",
            "prediabetes",
            "pre-diabetes",
            "ifg",
            "igt",
        ],
        lay_terms=["borderline sugar", "early diabetes risk"],
    ),
    Concept(
        id="diabetic_ketoacidosis",
        label="Diabetic Ketoacidosis",
        family="endocrinology",
        synonyms=["diabetic ketoacidosis", "dka"],
        lay_terms=["acid build-up from diabetes"],
    ),
    Concept(
        id="diabetic_neuropathy",
        label="Diabetic Neuropathy",
        family="endocrinology",
        synonyms=[
            "diabetic peripheral neuropathy",
            "diabetic neuropathy",
            "diabetic nerve damage",
        ],
        lay_terms=["tingling in feet from diabetes", "diabetic foot numbness"],
    ),
    Concept(
        id="diabetic_retinopathy",
        label="Diabetic Retinopathy",
        family="endocrinology",
        synonyms=["diabetic retinopathy", "diabetic eye disease"],
        lay_terms=["eye damage from diabetes", "diabetic vision loss"],
    ),
    Concept(
        id="hypothyroidism",
        label="Hypothyroidism",
        family="endocrinology",
        synonyms=["hypothyroidism", "underactive thyroid", "hashimoto thyroiditis"],
        lay_terms=["low thyroid", "slow thyroid"],
    ),
    Concept(
        id="hyperthyroidism",
        label="Hyperthyroidism",
        family="endocrinology",
        synonyms=["hyperthyroidism", "overactive thyroid", "graves disease", "thyrotoxicosis"],
        lay_terms=["overactive thyroid"],
    ),
    Concept(
        id="cushing_syndrome",
        label="Cushing Syndrome",
        family="endocrinology",
        synonyms=["cushing syndrome", "cushings syndrome", "cushings disease", "hypercortisolemia"],
        lay_terms=["high cortisol disease"],
    ),
    Concept(
        id="osteoporosis",
        label="Osteoporosis",
        family="endocrinology",
        synonyms=["osteoporosis", "low bone density", "osteopenia"],
        lay_terms=["brittle bones", "fragile bones"],
    ),

    # Cardiology
    Concept(
        id="chronic_stable_angina",
        label="Chronic Stable Angina",
        family="cardiology",
        synonyms=[
            "chronic stable angina",
            "stable angina",
            "angina pectoris",
            "angina",
            "chronic coronary syndrome",
        ],
        lay_terms=["chest pain on exertion", "exertional chest discomfort"],
    ),
    Concept(
        id="unstable_angina",
        label="Unstable Angina",
        family="cardiology",
        synonyms=[
            "unstable angina",
            "crescendo angina",
            "preinfarction angina",
        ],
        lay_terms=["worsening chest pain", "chest pain at rest"],
    ),
    Concept(
        id="myocardial_infarction",
        label="Myocardial Infarction",
        family="cardiology",
        synonyms=[
            "acute myocardial infarction",
            "myocardial infarction",
            "heart attack",
            "stemi",
            "nstemi",
            "ami",
        ],
        lay_terms=["heart attack", "coronary thrombosis"],
    ),
    Concept(
        id="heart_failure",
        label="Heart Failure",
        family="cardiology",
        synonyms=[
            "congestive heart failure",
            "heart failure",
            "chf",
            "hfref",
            "hfpef",
            "cardiac failure",
        ],
        lay_terms=["weak heart", "fluid in lungs", "dropsy"],
    ),
    Concept(
        id="atrioventricular_block",
        label="Atrioventricular Block",
        family="cardiology",
        synonyms=[
            "atrioventricular block",
            "av block",
            "heart block",
            "first degree av block",
            "second degree av block",
            "third degree av block",
            "complete heart block",
            "avb",
        ],
        lay_terms=["electrical heart block", "slow irregular heartbeat"],
    ),
    Concept(
        id="congenital_heart_disease",
        label="Congenital Heart Disease",
        family="cardiology",
        synonyms=[
            "congenital heart disease",
            "congenital heart defect",
            "chd",
            "congenital cardiac anomaly",
        ],
        lay_terms=["heart defect from birth"],
    ),
    Concept(
        id="atrial_fibrillation",
        label="Atrial Fibrillation",
        family="cardiology",
        synonyms=[
            "atrial fibrillation",
            "afib",
            "a-fib",
            "auricular fibrillation",
            "af",
        ],
        lay_terms=["fluttering heartbeat", "irregular pulse", "rapid heartbeat"],
    ),
    Concept(
        id="hypertension",
        label="Hypertension",
        family="cardiology",
        synonyms=[
            "essential hypertension",
            "systemic hypertension",
            "high blood pressure",
            "hypertension",
            "htn",
        ],
        lay_terms=["high blood pressure", "high bp"],
    ),
    Concept(
        id="hyperlipidemia",
        label="Hyperlipidemia",
        family="cardiology",
        synonyms=[
            "hyperlipidemia",
            "dyslipidemia",
            "hypercholesterolemia",
            "high cholesterol",
            "elevated cholesterol",
            "lipid disorder",
        ],
        lay_terms=["high cholesterol", "high blood fats"],
    ),
    Concept(
        id="coronary_artery_disease",
        label="Coronary Artery Disease",
        family="cardiology",
        synonyms=[
            "coronary artery disease",
            "coronary heart disease",
            "ischemic heart disease",
            "cad",
            "ihd",
        ],
        lay_terms=["clogged heart arteries", "arteriosclerosis"],
    ),
    Concept(
        id="peripheral_artery_disease",
        label="Peripheral Artery Disease",
        family="cardiology",
        synonyms=[
            "peripheral artery disease",
            "peripheral vascular disease",
            "pad",
            "pvd",
        ],
        lay_terms=["poor circulation in legs", "leg pain on walking"],
    ),
    Concept(
        id="aortic_stenosis",
        label="Aortic Stenosis",
        family="cardiology",
        synonyms=["aortic valve stenosis", "aortic stenosis", "as"],
        lay_terms=["narrow heart valve"],
    ),
    Concept(
        id="mitral_regurgitation",
        label="Mitral Regurgitation",
        family="cardiology",
        synonyms=["mitral valve regurgitation", "mitral regurgitation", "mitral insufficiency", "mr"],
        lay_terms=["leaking heart valve"],
    ),
    Concept(
        id="deep_vein_thrombosis",
        label="Deep Vein Thrombosis",
        family="cardiology",
        synonyms=["deep vein thrombosis", "venous thromboembolism", "dvt"],
        lay_terms=["blood clot in leg"],
    ),
    Concept(
        id="pulmonary_embolism",
        label="Pulmonary Embolism",
        family="cardiology",
        synonyms=["pulmonary embolism", "pulmonary thromboembolism", "pe"],
        lay_terms=["blood clot in lungs"],
    ),

    # Nephrology
    Concept(
        id="ckd_stage_1",
        label="CKD Stage 1",
        family="ckd",
        synonyms=[
            "chronic kidney disease stage 1",
            "stage 1 chronic kidney disease",
            "ckd stage 1",
            "ckd 1",
            "stage 1 ckd",
        ],
        lay_terms=["mild kidney damage normal function"],
    ),
    Concept(
        id="ckd_stage_2",
        label="CKD Stage 2",
        family="ckd",
        synonyms=[
            "chronic kidney disease stage 2",
            "stage 2 chronic kidney disease",
            "ckd stage 2",
            "ckd 2",
            "stage 2 ckd",
        ],
        lay_terms=["mild kidney damage"],
    ),
    Concept(
        id="ckd_stage_3",
        label="CKD Stage 3",
        family="ckd",
        synonyms=[
            "chronic kidney disease stage 3",
            "stage 3 chronic kidney disease",
            "ckd stage 3",
            "ckd stage 3a",
            "ckd stage 3b",
            "stage 3 ckd",
            "stage 3a ckd",
            "stage 3b ckd",
            "ckd 3",
        ],
        lay_terms=["moderate kidney disease", "moderate renal impairment"],
    ),
    Concept(
        id="ckd_stage_4",
        label="CKD Stage 4",
        family="ckd",
        synonyms=[
            "chronic kidney disease stage 4",
            "stage 4 chronic kidney disease",
            "ckd stage 4",
            "ckd 4",
            "stage 4 ckd",
        ],
        lay_terms=["severe kidney damage", "advanced kidney disease"],
    ),
    Concept(
        id="ckd_stage_5",
        label="CKD Stage 5",
        family="ckd",
        synonyms=[
            "chronic kidney disease stage 5",
            "stage 5 chronic kidney disease",
            "end stage renal disease",
            "end stage kidney disease",
            "ckd stage 5",
            "ckd 5",
            "stage 5 ckd",
            "esrd",
        ],
        lay_terms=["kidney failure", "end stage kidney failure"],
    ),
    Concept(
        id="acute_kidney_injury",
        label="Acute Kidney Injury",
        family="nephrology",
        synonyms=[
            "acute kidney injury",
            "acute renal failure",
            "aki",
            "arf",
        ],
        lay_terms=["sudden kidney failure", "acute renal shutdown"],
    ),
    Concept(
        id="kidney_stone",
        label="Kidney Stone",
        family="nephrology",
        synonyms=[
            "nephrolithiasis",
            "renal calculi",
            "renal calculus",
            "urolithiasis",
            "kidney stones",
            "kidney stone",
        ],
        lay_terms=["stones in kidney", "kidney stone pain", "renal colic"],
    ),
    Concept(
        id="nephrotic_syndrome",
        label="Nephrotic Syndrome",
        family="nephrology",
        synonyms=["nephrotic syndrome", "nephrosis"],
        lay_terms=["protein leaking in urine", "severe swelling from kidney disease"],
    ),
    Concept(
        id="glomerulonephritis",
        label="Glomerulonephritis",
        family="nephrology",
        synonyms=["glomerulonephritis", "nephritic syndrome", "gn"],
        lay_terms=["kidney filter inflammation"],
    ),
    Concept(
        id="diabetic_nephropathy",
        label="Diabetic Nephropathy",
        family="nephrology",
        synonyms=["diabetic nephropathy", "diabetic kidney disease", "dkd"],
        lay_terms=["kidney damage from diabetes"],
    ),
    Concept(
        id="polycystic_kidney_disease",
        label="Polycystic Kidney Disease",
        family="nephrology",
        synonyms=["polycystic kidney disease", "adpkd", "pkd"],
        lay_terms=["kidney cysts", "polycystic kidneys"],
    ),
    Concept(
        id="urinary_tract_infection",
        label="Urinary Tract Infection",
        family="nephrology",
        synonyms=["urinary tract infection", "pyelonephritis", "cystitis", "uti"],
        lay_terms=["bladder infection", "urine infection"],
    ),

    # Neurology
    Concept(
        id="stroke",
        label="Stroke",
        family="neurology",
        synonyms=[
            "cerebrovascular accident",
            "ischemic stroke",
            "hemorrhagic stroke",
            "acute stroke",
            "stroke",
            "cva",
        ],
        lay_terms=["brain stroke", "paralytic attack", "paralysis attack"],
    ),
    Concept(
        id="tia",
        label="Transient Ischemic Attack",
        family="neurology",
        synonyms=[
            "transient ischemic attack",
            "mini-stroke",
            "mini stroke",
            "tia",
        ],
        lay_terms=["warning stroke", "temporary brain numbness"],
    ),
    Concept(
        id="epilepsy",
        label="Epilepsy",
        family="neurology",
        synonyms=[
            "seizure disorder",
            "epileptic seizures",
            "epilepsy",
            "seizures",
        ],
        lay_terms=["fits", "convulsions", "seizures"],
    ),
    Concept(
        id="migraine",
        label="Migraine",
        family="neurology",
        synonyms=[
            "migraine headache",
            "migraine with aura",
            "migraine without aura",
            "migraine",
            "hemicrania",
        ],
        lay_terms=["severe one sided headache", "throbbing head pain"],
    ),
    Concept(
        id="parkinson_disease",
        label="Parkinson's Disease",
        family="neurology",
        synonyms=[
            "parkinson's disease",
            "parkinsons disease",
            "parkinson disease",
            "parkinsons",
            "parkinsonism",
            "pd",
        ],
        lay_terms=["shaking palsy", "tremor and stiffness disease"],
    ),
    Concept(
        id="alzheimer_disease",
        label="Alzheimer's Disease",
        family="neurology",
        synonyms=[
            "alzheimer's disease",
            "alzheimers disease",
            "alzheimer disease",
            "alzheimers",
            "dementia of alzheimer type",
            "ad",
        ],
        lay_terms=["memory loss disease", "severe forgetfulness", "senile dementia"],
    ),
    Concept(
        id="vascular_dementia",
        label="Vascular Dementia",
        family="neurology",
        synonyms=["vascular dementia", "multi infarct dementia"],
        lay_terms=["memory decline from strokes"],
    ),
    Concept(
        id="multiple_sclerosis",
        label="Multiple Sclerosis",
        family="neurology",
        synonyms=["multiple sclerosis", "ms"],
        lay_terms=["nerve coating damage disease"],
    ),
    Concept(
        id="peripheral_neuropathy",
        label="Peripheral Neuropathy",
        family="neurology",
        synonyms=["peripheral neuropathy", "polyneuropathy", "nerve damage"],
        lay_terms=["numbness and tingling in hands and feet"],
    ),
    Concept(
        id="bell_palsy",
        label="Bell's Palsy",
        family="neurology",
        synonyms=["bell's palsy", "bells palsy", "facial palsy", "facial nerve paralysis"],
        lay_terms=["one-sided facial drooping", "facial paralysis"],
    ),
    Concept(
        id="tension_headache",
        label="Tension Headache",
        family="neurology",
        synonyms=["tension headache", "tension-type headache"],
        lay_terms=["stress headache", "band-like headache"],
    ),
    Concept(
        id="normal_pressure_hydrocephalus",
        label="Normal Pressure Hydrocephalus",
        family="neurology",
        synonyms=["normal pressure hydrocephalus", "nph"],
        lay_terms=["fluid on brain causing walking difficulty"],
    ),

    # Comorbidities & Orthopedics / Respiratory / General
    Concept(
        id="fracture_of_femur",
        label="Fracture of Femur",
        family="orthopedics",
        synonyms=[
            "fracture of femur",
            "femur fracture",
            "femoral fracture",
            "broken femur",
            "fractured femur",
            "hip fracture",
            "fracture neck of femur",
        ],
        lay_terms=["broken thigh bone", "broken hip bone"],
    ),
    Concept(
        id="asthma",
        label="Asthma",
        family="respiratory",
        synonyms=["bronchial asthma", "asthma"],
        lay_terms=["wheezing", "shortness of breath with wheezing"],
    ),
    Concept(
        id="copd",
        label="COPD",
        family="respiratory",
        synonyms=[
            "chronic obstructive pulmonary disease",
            "chronic bronchitis",
            "emphysema",
            "copd",
        ],
        lay_terms=["smoker's cough", "chronic lung disease"],
    ),
    Concept(
        id="obesity",
        label="Obesity",
        family="metabolic",
        synonyms=["morbid obesity", "severe obesity", "obesity"],
        lay_terms=["excess body weight", "overweight"],
    ),
    Concept(
        id="anemia",
        label="Anemia",
        family="hematology",
        synonyms=["iron deficiency anemia", "low hemoglobin", "anemia"],
        lay_terms=["low blood count", "pale and tired"],
    ),
    Concept(
        id="osteoarthritis",
        label="Osteoarthritis",
        family="rheumatology",
        synonyms=["degenerative joint disease", "osteoarthritis", "oa"],
        lay_terms=["wear and tear joint arthritis"],
    ),
    Concept(
        id="rheumatoid_arthritis",
        label="Rheumatoid Arthritis",
        family="rheumatology",
        synonyms=["rheumatoid arthritis", "ra"],
        lay_terms=["inflammatory joint swelling", "autoimmune arthritis"],
    ),
    Concept(
        id="gout",
        label="Gout",
        family="rheumatology",
        synonyms=["gouty arthritis", "hyperuricemia with gout", "gout"],
        lay_terms=["painful swollen big toe", "uric acid crystal pain"],
    ),
    Concept(
        id="depression",
        label="Depression",
        family="psychiatry",
        synonyms=["major depressive disorder", "clinical depression", "mdd", "depression"],
        lay_terms=["low mood", "sadness and fatigue"],
    ),
    Concept(
        id="tobacco_dependence",
        label="Tobacco Dependence",
        family="behavioral",
        synonyms=["nicotine dependence", "tobacco use", "smoker", "smoking"],
        lay_terms=["cigarette smoking", "tobacco smoking"],
    ),
    Concept(
        id="obstructive_sleep_apnea",
        label="Obstructive Sleep Apnea",
        family="respiratory",
        synonyms=["obstructive sleep apnea", "sleep apnea", "osa"],
        lay_terms=["heavy snoring with stopped breathing"],
    ),
]

# Map for ID lookups
CONCEPTS_BY_ID: dict[str, Concept] = {c.id: c for c in CONCEPTS}

# Ambiguous phrases that cannot uniquely resolve to a single concept
AMBIGUOUS_PATTERNS: list[str] = [
    r"^\s*diabetes\s*$",
    r"^\s*diabetes\s+mellitus\s*$",
    r"^\s*sugar\s*$",
    r"^\s*ckd\s*$",
    r"^\s*chronic\s+kidney\s+disease\s*$",
    r"^\s*renal\s+disease\s*$",
    r"^\s*kidney\s+disease\s*$",
]


def list_concepts() -> list[Concept]:
    """Return all curated clinical concepts."""
    return list(CONCEPTS)


def get_concept(concept_id: str) -> Optional[Concept]:
    """Retrieve concept by unique concept identifier."""
    return CONCEPTS_BY_ID.get(concept_id)


def list_concept_labels() -> list[str]:
    """Return sorted list of concept display labels."""
    return sorted([c.label for c in CONCEPTS])


def _clean_text(text: str) -> str:
    """Lowercase, strip non-alphanumeric punctuation while keeping whitespace and hyphens."""
    lowered = text.lower()
    cleaned = re.sub(r"[^\w\s-]", " ", lowered)
    return re.sub(r"\s+", " ", cleaned).strip()


def normalize(text: Optional[str]) -> Optional[Concept]:
    """Normalize input clinical text to a unique Concept via word-boundary matching."""
    if not text or not str(text).strip():
        return None

    clean = _clean_text(str(text))
    if not clean:
        return None

    # Check for known ambiguous terms without specific qualifiers
    for pattern in AMBIGUOUS_PATTERNS:
        if re.search(pattern, clean):
            return None

    # Candidate matches: (match_len, Concept)
    matches: list[tuple[int, Concept]] = []

    for concept in CONCEPTS:
        # Check label, synonyms, and lay terms
        terms = [concept.label.lower()] + [s.lower() for s in concept.synonyms] + [l.lower() for l in concept.lay_terms]
        for term in terms:
            clean_term = _clean_text(term)
            if not clean_term:
                continue
            # Must match on word boundaries only (never substring)
            regex = r"\b" + re.escape(clean_term) + r"\b"
            if re.search(regex, clean):
                matches.append((len(clean_term), concept))

    if not matches:
        return None

    # Longest match wins
    matches.sort(key=lambda x: x[0], reverse=True)
    best_len, best_concept = matches[0]

    # Check if there is an ambiguous tie between two different concepts with the same length
    tied = [c for length, c in matches if length == best_len]
    if len(tied) > 1 and len(set(c.id for c in tied)) > 1:
        return None

    return best_concept
