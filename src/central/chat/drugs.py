"""Drug normalization and deduplication for clinical decision support."""
import re
from typing import Optional

FREQUENCY_WORDS = {
    "od", "bd", "tds", "tid", "qid", "qds",
    "daily", "once daily", "twice daily", "thrice daily",
    "nocte", "hs", "prn", "stat", "om", "on", "q4h", "q6h", "q8h", "q12h",
}

DOSE_PATTERN = re.compile(
    r"\b(\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)*)\s*(mg|mcg|µg|g|ml|iu|units?|meq)\b",
    re.IGNORECASE,
)

FREQ_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(w) for w in sorted(FREQUENCY_WORDS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)


def _format_drug_name(raw_name: str) -> str:
    """Format drug name with proper capitalization while preserving slashes and salts."""
    # Split on '/' to handle combinations like Sacubitril/Valsartan
    slash_parts = raw_name.split("/")
    formatted_parts = []
    for sp in slash_parts:
        words = sp.strip().split()
        cap_words = []
        for w in words:
            # If word is already mixed case like 'hCTZ', keep it, else title-case
            if any(c.islower() for c in w) and any(c.isupper() for c in w):
                cap_words.append(w)
            else:
                cap_words.append(w.capitalize())
        formatted_parts.append(" ".join(cap_words))
    return "/".join(formatted_parts).strip()


def normalize_drug(raw_drug: str) -> tuple[str, str]:
    """Normalize a raw drug string into (canonical_name, normalized_dose).

    - Strips frequency words (OD, BD, daily, etc.).
    - Extracts dosage (e.g. '75mg' -> '75 mg', '24/26mg' -> '24/26 mg').
    - Retains salt names (e.g. 'Metoprolol Succinate').
    - Returns (drug_name, dose_str).
    """
    if not raw_drug:
        return ("", "")

    cleaned = raw_drug.strip()

    # Find and extract dosage
    m_dose = DOSE_PATTERN.search(cleaned)
    dose_str = ""
    if m_dose:
        val = m_dose.group(1).replace(" ", "")
        unit = m_dose.group(2).lower()
        dose_str = f"{val} {unit}"
        # Remove dose portion from cleaned
        cleaned = DOSE_PATTERN.sub("", cleaned)

    # Remove frequency words
    cleaned = FREQ_PATTERN.sub("", cleaned)

    # Clean up whitespace and punctuation artifacts
    cleaned = re.sub(r"[\t\r\n]+", " ", cleaned)
    cleaned = re.sub(r"[,\-_;]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    canonical_name = _format_drug_name(cleaned)
    return (canonical_name, dose_str)


def group_and_deduplicate_drugs(drugs: list[str]) -> dict[str, list[str]]:
    """Group list of drug strings by canonical name and deduplicate their dosages.

    If a drug has both bare mentions ('Aspirin') and dosed mentions ('Aspirin 75mg'),
    the bare mentions are superseded by non-empty dosages.
    """
    grouped: dict[str, list[str]] = {}

    for raw in drugs:
        if not raw:
            continue
        name, dose = normalize_drug(raw)
        if not name:
            continue

        if name not in grouped:
            grouped[name] = []

        if dose and dose not in grouped[name]:
            grouped[name].append(dose)

    # Clean up: if no non-empty dose was found, empty list remains
    return grouped
