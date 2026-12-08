import re
from typing import Any, Optional
from src.privacy.engine import scrub
from src.privacy.vocab import COMMON_MEDICAL_TERMS, EPONYMS, SYNONYM_MAP

NON_CLINICAL_STOPWORDS: set[str] = {
    "what",
    "does",
    "the",
    "literature",
    "say",
    "about",
    "in",
    "patient",
    "with",
    "for",
    "show",
    "case",
    "doctor",
    "treatment",
    "therapy",
    "management",
    "male",
    "female",
    "man",
    "woman",
    "aged",
    "years",
    "year",
    "old",
    "yo",
    "today",
    "hospital",
    "please",
    "how",
    "give",
    "recommend",
    "recommendation",
}


def sanitize_query(
    text: str, hospital_pii_values: Optional[Any] = None
) -> tuple[str, dict[str, int]]:
    """Sanitize doctor chat queries before transmission to external APIs."""
    result = scrub(text, pii_values=hospital_pii_values)
    return (result.text, result.counts)


def build_public_keywords(
    profile: dict[str, Any], message: str
) -> list[str]:
    """Extract up to 4 clinical search terms omitting personal demographic identifiers."""
    candidates: list[str] = []

    # 1. Profile primary diagnosis
    diag = profile.get("diagnosis")
    if diag and isinstance(diag, str) and diag.strip():
        cleaned_diag = re.sub(r"\s*\([^)]*\)", "", diag).strip()
        if not re.search(r"\b(?:male|female|\d{1,3})\b", cleaned_diag, re.IGNORECASE):
            candidates.append(cleaned_diag)

    # 2. Profile comorbidities
    comorbs = profile.get("comorbidities", [])
    if isinstance(comorbs, list):
        for c in comorbs:
            if c and isinstance(c, str) and c.strip():
                cleaned_c = re.sub(r"\s*\([^)]*\)", "", c).strip()
                if not re.search(
                    r"\b(?:male|female|\d{1,3})\b", cleaned_c, re.IGNORECASE
                ):
                    candidates.append(cleaned_c)

    # 3. Medical terms and drugs from message
    existing_text = " ".join(candidates).lower()
    tokens = re.findall(r"[A-Za-z0-9_-]+", message.lower())
    for tok in tokens:
        if tok in NON_CLINICAL_STOPWORDS or tok.isdigit() or len(tok) < 3:
            continue

        if (tok in COMMON_MEDICAL_TERMS or tok in EPONYMS or tok in SYNONYM_MAP) and tok not in existing_text:
            candidates.append(tok)

    # Deduplicate while preserving order and filter any stray numbers / gender / ID tokens
    seen: set[str] = set()
    filtered_keywords: list[str] = []

    for item in candidates:
        low = item.lower()
        if low in seen:
            continue
        # Hard check: no age, gender, names or ID tokens
        if low in {"m", "f", "male", "female", "man", "woman", "age", "years"}:
            continue
        if re.search(r"^\d+$", item):
            continue

        seen.add(low)
        filtered_keywords.append(item)
        if len(filtered_keywords) >= 4:
            break

    return filtered_keywords
