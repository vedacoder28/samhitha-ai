import functools
import re
from typing import Any, Optional
import config
from src.privacy.vocab import EPONYMS, is_whitelisted

MONTH_NAMES: set[str] = {
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
    "jan",
    "feb",
    "mar",
    "apr",
    "jun",
    "jul",
    "aug",
    "sep",
    "oct",
    "nov",
    "dec",
}

RELATIVE_DATE_TOKENS: set[str] = {
    "week",
    "weeks",
    "day",
    "days",
    "month",
    "months",
    "year",
    "years",
    "hour",
    "hours",
    "minute",
    "minutes",
    "yesterday",
    "today",
    "tomorrow",
    "daily",
    "past",
    "last",
    "ago",
    "duration",
}

YEAR_PATTERN = re.compile(r"\b(19|20)\d{2}\b")
DAY_MONTH_PATTERN = re.compile(r"\b\d{1,2}[-/.]\d{1,2}\b")


@functools.lru_cache(maxsize=1)
def get_nlp() -> Optional[Any]:
    """Load en_core_web_sm pipeline once, returning None if missing (fail-closed)."""
    try:
        import spacy

        return spacy.load(
            "en_core_web_sm",
            disable=["parser", "lemmatizer", "textcat"],
        )
    except Exception:
        return None


def is_spacy_available() -> bool:
    """Check if the spaCy NLP pipeline is loaded and operational."""
    return get_nlp() is not None


FACILITY_TOKENS: set[str] = {
    "institute",
    "hospital",
    "clinic",
    "foundation",
    "center",
    "centre",
    "department",
    "ward",
    "dispensary",
    "sanatorium",
    "infirmary",
    "trust",
    "society",
    "laboratory",
    "laboratories",
    "labs",
}


def is_eponym_or_whitelisted(
    text: str, dynamic_vocab: Optional[set[str]] = None
) -> bool:
    """Check if an entity text or prefix corresponds to a medical eponym or clinical term."""
    clean = text.lower().strip(".,;:?!'\"()[]{}")
    tokens = re.findall(r"\w+", clean)
    if not tokens:
        return True

    # If any token is an organizational / facility indicator, NEVER whitelist as a clinical condition
    if any(tok in FACILITY_TOKENS for tok in tokens):
        return False

    # Exact full match against medical dictionary or dynamic vocab
    if is_whitelisted(clean, dynamic_vocab):
        return True

    # Check if first token or combination matches an eponym (e.g. "Parkinson's disease")
    first_token = tokens[0]
    if first_token in EPONYMS:
        return True

    for ep in EPONYMS:
        if clean.startswith(ep):
            return True

    # Multi-word clinical phrase: ALL content tokens must be recognized clinical terms
    # (e.g. "acute kidney injury", "heart failure")
    # A single matching token like "heart" in "Sri Jayadeva Heart" does NOT whitelist the entity
    clinical_stopwords = {
        "of",
        "in",
        "and",
        "the",
        "with",
        "due",
        "to",
        "stage",
        "type",
        "grade",
        "class",
        "m",
        "f",
        "male",
        "female",
        "yo",
        "yr",
        "years",
        "old",
    }
    non_digits = [tok for tok in tokens if not tok.isdigit()]
    if not non_digits:
        return True

    # Multi-word clinical phrase or staging (e.g. "Grade 2", "Stage 3", "heart failure")
    # All non-digit tokens must be clinical terms or clinical framing stopwords
    if all(tok in clinical_stopwords or is_whitelisted(tok, dynamic_vocab) for tok in non_digits):
        return True

    return False


def is_absolute_date(text: str) -> bool:
    """Determine whether a DATE entity refers to an absolute calendar date."""
    tokens = [t.lower().strip(".,;:?!'\"()") for t in re.findall(r"\w+", text)]
    if not tokens:
        return False

    has_relative = any(t in RELATIVE_DATE_TOKENS for t in tokens)
    has_month = any(t in MONTH_NAMES for t in tokens)
    has_year = bool(YEAR_PATTERN.search(text))
    has_day_month = bool(DAY_MONTH_PATTERN.search(text))

    if has_month or has_year or has_day_month:
        return True

    if has_relative:
        return False

    return False


def find_ner_spans(
    text: str,
    dynamic_vocab: Optional[set[str]] = None,
    nlp_override: Optional[Any] = None,
) -> tuple[list[dict[str, Any]], bool]:
    """Extract PII entity spans using spaCy NER with clinical whitelisting."""
    nlp = nlp_override if nlp_override is not None else get_nlp()
    if nlp is None:
        return ([], False)

    try:
        doc = nlp(text)
    except Exception:
        return ([], False)

    spans: list[dict[str, Any]] = []
    for ent in doc.ents:
        label = ent.label_
        ent_text = ent.text

        # Never redact entities matching clinical conditions, eponyms, or whitelist
        if is_eponym_or_whitelisted(ent_text, dynamic_vocab):
            continue

        start = ent.start_char
        end = ent.end_char

        if label == "PERSON":
            # Expand backwards if prefixed by Dr. or Doctor
            prefix = text[:start].rstrip()
            if prefix.lower().endswith("dr."):
                start = text.lower().rfind("dr.", 0, start)
            elif prefix.lower().endswith("dr"):
                start = text.lower().rfind("dr", 0, start)
            elif prefix.lower().endswith("doctor"):
                start = text.lower().rfind("doctor", 0, start)

            spans.append(
                {
                    "start": start,
                    "end": end,
                    "type": "NAME",
                    "layer": "ner",
                    "text": text[start:end],
                }
            )
        elif label in {"GPE", "LOC", "FAC"}:
            spans.append(
                {
                    "start": start,
                    "end": end,
                    "type": "LOCATION",
                    "layer": "ner",
                    "text": ent_text,
                }
            )
        elif label == "ORG":
            spans.append(
                {
                    "start": start,
                    "end": end,
                    "type": "ORG",
                    "layer": "ner",
                    "text": ent_text,
                }
            )
        elif label == "DATE":
            if is_absolute_date(ent_text):
                spans.append(
                    {
                        "start": start,
                        "end": end,
                        "type": "DATE",
                        "layer": "ner",
                        "text": ent_text,
                    }
                )

    return (spans, True)
