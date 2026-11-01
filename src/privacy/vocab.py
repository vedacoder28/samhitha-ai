import re
from typing import Optional

EPONYMS: set[str] = {
    "parkinson",
    "parkinson's",
    "alzheimer",
    "alzheimer's",
    "crohn",
    "crohn's",
    "cushing",
    "cushing's",
    "graves",
    "graves'",
    "hashimoto",
    "hashimoto's",
    "addison",
    "addison's",
    "raynaud",
    "raynaud's",
    "wernicke",
    "wernicke's",
    "korsakoff",
    "huntington",
    "huntington's",
    "bell",
    "bell's",
    "hodgkin",
    "hodgkin's",
    "non-hodgkin",
    "wilson",
    "wilson's",
    "barrett",
    "barrett's",
    "meniere",
    "meniere's",
    "sjogren",
    "sjogren's",
    "marfan",
    "marfan's",
    "tourette",
    "tourette's",
    "turner",
    "turner's",
    "down",
    "down's",
    "guillain-barre",
    "guillain-barré",
    "charcot-marie-tooth",
    "asperger",
    "asperger's",
    "ebstein",
    "fallot",
    "kaposi",
    "kaposi's",
}

COMMON_MEDICAL_TERMS: set[str] = {
    "angina",
    "cad",
    "chf",
    "ckd",
    "copd",
    "t2dm",
    "diabetes",
    "hypertension",
    "htn",
    "hf",
    "afib",
    "stroke",
    "tia",
    "infarction",
    "ischemia",
    "nephropathy",
    "retinopathy",
    "neuropathy",
    "creatinine",
    "egfr",
    "glucose",
    "fbs",
    "rbs",
    "hba1c",
    "bun",
    "wbc",
    "rbc",
    "platelets",
    "platelet",
    "cbc",
    "hemoglobin",
    "hb",
    "weight",
    "potassium",
    "sodium",
    "albumin",
    "proteinuria",
    "bp",
    "systolic",
    "diastolic",
    "mg",
    "mcg",
    "g",
    "units",
    "ml",
    "dl",
    "mmhg",
    "bpm",
    "kg",
    "cm",
    "stage",
    "grade",
    "type",
    "saline",
    "murmur",
    "aspirin",
    "metformin",
    "lisinopril",
    "atorvastatin",
    "amlodipine",
    "metoprolol",
    "empagliflozin",
    "dapagliflozin",
    "furosemide",
    "ranolazine",
    "insulin",
    "glargine",
    "clopidogrel",
    "warfarin",
    "apixaban",
    "rivaroxaban",
    "carvedilol",
    "spironolactone",
    "losartan",
    "valsartan",
    "enalapril",
    "simvastatin",
    "rosuvastatin",
    "pantoprazole",
    "omeprazole",
    "levothyroxine",
    "cardiology",
    "nephrology",
    "endocrinology",
    "neurology",
}

SYNONYM_MAP: dict[str, list[str]] = {
    "angina": ["chronic coronary", "ischemic heart", "cad", "coronary artery disease"],
    "ckd": ["chronic kidney disease", "chronic kidney", "renal disease"],
    "t2dm": ["type 2 diabetes", "diabetes mellitus", "t2d", "diabetes"],
    "diabetes": ["type 2 diabetes", "t2dm", "diabetes mellitus"],
    "htn": ["hypertension", "high blood pressure"],
    "hypertension": ["htn", "high blood pressure"],
    "hf": ["heart failure", "congestive heart failure", "chf"],
    "heart failure": ["hf", "chf", "congestive heart failure"],
    "af": ["atrial fibrillation", "afib"],
    "afib": ["atrial fibrillation", "af"],
}


def is_whitelisted(word: str, dynamic_vocab: Optional[set[str]] = None) -> bool:
    """Check if token or term is a whitelisted clinical condition, eponym, or drug."""
    cleaned = word.lower().strip(".,;:?!'\"()[]{}")
    if not cleaned:
        return True
    if cleaned in EPONYMS or cleaned in COMMON_MEDICAL_TERMS:
        return True
    if dynamic_vocab and cleaned in {w.lower() for w in dynamic_vocab}:
        return True
    return False


EPONYM_CONDITION_SUFFIXES = re.compile(
    r"^(?:'s\s+|\s+)?(?:disease|syndrome|palsy|phenomenon|sign|dementia|lymphoma|thyroiditis|classification|staging|score|point|maneuver|catheter|shunt|anomaly|node|tumor|cirrhosis|operation|procedure)\b",
    re.IGNORECASE,
)
EPONYM_CONDITION_PREFIXES = re.compile(
    r"\b(?:diagnosed with|history of|hx of|hx:|h/o|symptoms of|suspected|probable|known case of|secondary to)\s+$",
    re.IGNORECASE,
)


def is_eponym_context(text: str, start: int, end: int) -> bool:
    """Determine whether an eponym word occurrence at [start:end] is in valid clinical disease context."""
    after = text[end : end + 35]
    before = text[max(0, start - 30) : start]
    if EPONYM_CONDITION_SUFFIXES.search(after):
        return True
    if EPONYM_CONDITION_PREFIXES.search(before):
        return True
    return False

