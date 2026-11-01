from dataclasses import dataclass, field
import json
import re
from typing import Any, Optional
import config
from src.privacy.ner import find_ner_spans
from src.privacy.regex_rules import AGE_PATTERN, find_regex_spans
from src.privacy.vocab import COMMON_MEDICAL_TERMS, EPONYMS, is_eponym_context, is_whitelisted


class PrivacyViolation(Exception):
    """Raised when sensitive personally identifiable information (PII) is detected in scrubbed content."""


def age_bracket(age: int | float | None) -> str:
    """Return the decade age bracket string for a given numeric age."""
    if age is None:
        return "Unknown"
    try:
        val = int(age)
    except (ValueError, TypeError):
        return "Unknown"
    if val < 0:
        return "Unknown"
    decade = (val // 10) * 10
    return f"{decade}-{decade + 9}"


def egfr_band(egfr: float | int | None) -> str:
    """Return clinical eGFR staging band for renal function."""
    if egfr is None:
        return "Unknown"
    try:
        val = float(egfr)
    except (ValueError, TypeError):
        return "Unknown"
    if val >= 90.0:
        return "≥90 (G1)"
    if val >= 60.0:
        return "60-89 (G2)"
    if val >= 45.0:
        return "45-59 (G3a)"
    if val >= 30.0:
        return "30-44 (G3b)"
    if val >= 15.0:
        return "15-29 (G4)"
    return "<15 (G5)"


def generate_dob_variants(dob_str: str) -> set[str]:
    """Generate multiple standard date representations for a date-of-birth string."""
    cleaned = dob_str.strip()
    if not cleaned:
        return set()

    variants = {cleaned}
    y: Optional[int] = None
    mth: Optional[int] = None
    d: Optional[int] = None

    m = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", cleaned)
    if m:
        y, mth, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m2 = re.match(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})", cleaned)
        if m2:
            d, mth, y = int(m2.group(1)), int(m2.group(2)), int(m2.group(3))

    if y and mth and d and 1 <= mth <= 12 and 1 <= d <= 31:
        months = [
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ]
        short_months = [
            "Jan",
            "Feb",
            "Mar",
            "Apr",
            "May",
            "Jun",
            "Jul",
            "Aug",
            "Sep",
            "Oct",
            "Nov",
            "Dec",
        ]
        m_name = months[mth - 1]
        m_short = short_months[mth - 1]

        variants.add(f"{y:04d}-{mth:02d}-{d:02d}")
        variants.add(f"{d:02d}/{mth:02d}/{y:04d}")
        variants.add(f"{mth:02d}/{d:02d}/{y:04d}")
        variants.add(f"{d:02d}-{mth:02d}-{y:04d}")
        variants.add(f"{d} {m_name} {y}")
        variants.add(f"{m_name} {d}, {y}")
        variants.add(f"{d}-{m_short}-{y}")
        variants.add(f"{d} {m_short} {y}")

    return variants


def collect_pii_typed(record: dict[str, Any]) -> dict[str, str]:
    """Extract dictionary mapping identifiable string values to their placeholder types."""
    typed_map: dict[str, str] = {}
    personal = record.get("personal", {})

    def add_val(val: Any, type_tag: str, split_tokens: bool = True) -> None:
        if not val or not isinstance(val, str):
            return
        cleaned = val.strip()
        if len(cleaned) >= 2:
            typed_map[cleaned] = type_tag
        if split_tokens:
            for tok in re.findall(r"[A-Za-z0-9]+", cleaned):
                if len(tok) >= 3 and tok.lower() not in COMMON_MEDICAL_TERMS:
                    typed_map[tok] = type_tag

    # Full name & emergency contact
    add_val(personal.get("full_name"), "NAME")
    add_val(personal.get("emergency_contact_name"), "NAME")
    add_val(record.get("physician"), "NAME")

    # DOB variants
    dob = personal.get("dob")
    if dob and isinstance(dob, str):
        for variant in generate_dob_variants(dob):
            typed_map[variant] = "DATE"

    # Phone numbers
    phone = personal.get("phone")
    if phone and isinstance(phone, str) and phone.strip():
        add_val(phone, "PHONE", split_tokens=False)
        digits = re.sub(r"\D", "", phone)
        if len(digits) >= 7:
            typed_map[digits] = "PHONE"

    em_phone = personal.get("emergency_contact_phone")
    if em_phone and isinstance(em_phone, str) and em_phone.strip():
        add_val(em_phone, "PHONE", split_tokens=False)
        digits = re.sub(r"\D", "", em_phone)
        if len(digits) >= 7:
            typed_map[digits] = "PHONE"

    # Email
    email = personal.get("email")
    if email and isinstance(email, str) and email.strip():
        typed_map[email.strip()] = "EMAIL"
        user_part = email.split("@")[0]
        if len(user_part) >= 3:
            typed_map[user_part] = "EMAIL"

    # Address components
    address = personal.get("address")
    if address and isinstance(address, str) and address.strip():
        add_val(address, "LOCATION", split_tokens=True)

    # Patient ID
    patient_id = record.get("patient_id")
    if patient_id and isinstance(patient_id, str) and patient_id.strip():
        typed_map[patient_id.strip()] = "ID"

    return typed_map


def collect_pii_values(record: dict[str, Any]) -> set[str]:
    """Collect all exact known PII string values and tokens for a patient record."""
    typed_map = collect_pii_typed(record)
    return set(typed_map.keys())


@dataclass
class ScrubResult:
    """Container for de-identified text, redaction counts, layer breakdowns, and spans."""

    text: str
    counts: dict[str, int] = field(default_factory=dict)
    by_layer: dict[str, int] = field(default_factory=dict)
    spans: list[dict[str, Any]] = field(default_factory=list)
    ner_available: bool = True


def _has_overlap(
    span: tuple[int, int], existing_spans: list[tuple[int, int]]
) -> bool:
    """Check if a start-end span overlaps with any span in an existing list."""
    s1, e1 = span
    for s2, e2 in existing_spans:
        if max(s1, s2) < min(e1, e2):
            return True
    return False


def scrub(
    text: str,
    pii_values: Optional[Any] = None,
    vocabulary: Optional[set[str]] = None,
    nlp_override: Optional[Any] = None,
) -> ScrubResult:
    """Apply exact match, regex, spaCy NER, and age generalization to scrub PII from text."""
    if not text:
        return ScrubResult(
            text="",
            counts={
                "NAME": 0,
                "PHONE": 0,
                "EMAIL": 0,
                "DATE": 0,
                "LOCATION": 0,
                "ID": 0,
                "ORG": 0,
                "AGE": 0,
            },
            by_layer={"exact": 0, "regex": 0, "ner": 0, "age": 0},
            spans=[],
            ner_available=True,
        )

    # Resolve pii mapping
    typed_pii: dict[str, str] = {}
    if isinstance(pii_values, dict):
        typed_pii = pii_values
    elif isinstance(pii_values, set):
        for val in pii_values:
            typed_pii[val] = "NAME"

    occupied_ranges: list[tuple[int, int]] = []
    collected_spans: list[dict[str, Any]] = []

    # 1. Exact match (L1)
    # Sort keys by descending length to match longer multi-word phrases first
    sorted_exact = sorted(typed_pii.keys(), key=lambda x: len(x), reverse=True)
    for target in sorted_exact:
        t_clean = target.strip()
        if len(t_clean) < 2 or (t_clean.lower() in COMMON_MEDICAL_TERMS and not is_whitelisted(t_clean, vocabulary)):
            continue

        # Whole-token / boundary match
        pattern_str = r"\b" + re.escape(t_clean) + r"\b"
        tag = typed_pii[target]
        for m in re.finditer(pattern_str, text, re.IGNORECASE):
            s, e = m.start(), m.end()
            # If target is an eponym, only preserve if in eponym disease context
            if t_clean.lower() in EPONYMS and is_eponym_context(text, s, e):
                continue
            if not _has_overlap((s, e), occupied_ranges):
                occupied_ranges.append((s, e))
                collected_spans.append(
                    {
                        "start": s,
                        "end": e,
                        "type": tag,
                        "layer": "exact",
                        "replacement": f"[{tag}]",
                        "text": m.group(),
                    }
                )

    # 2. Regex (L2)
    regex_spans = find_regex_spans(text)
    for r_span in regex_spans:
        s, e = int(r_span["start"]), int(r_span["end"])
        if not _has_overlap((s, e), occupied_ranges):
            tag = str(r_span["type"])
            occupied_ranges.append((s, e))
            collected_spans.append(
                {
                    "start": s,
                    "end": e,
                    "type": tag,
                    "layer": "regex",
                    "replacement": f"[{tag}]",
                    "text": str(r_span["text"]),
                }
            )

    # 3. spaCy NER (L3)
    ner_spans, ner_available = find_ner_spans(
        text, dynamic_vocab=vocabulary, nlp_override=nlp_override
    )
    for n_span in ner_spans:
        s, e = int(n_span["start"]), int(n_span["end"])
        if not _has_overlap((s, e), occupied_ranges):
            tag = str(n_span["type"])
            occupied_ranges.append((s, e))
            collected_spans.append(
                {
                    "start": s,
                    "end": e,
                    "type": tag,
                    "layer": "ner",
                    "replacement": f"[{tag}]",
                    "text": str(n_span["text"]),
                }
            )

    # 4. Context-aware age scrubber (L4)
    clinical_units = re.compile(
        r"^(?:\s*[-/]?\s*)?(?:mg|mcg|g|ml|mmhg|bpm|kg|cm|%|stage|grade|type)\b",
        re.IGNORECASE,
    )
    clinical_prefixes = re.compile(
        r"\b(?:stage|grade|type)\s*$",
        re.IGNORECASE,
    )

    for m in AGE_PATTERN.finditer(text):
        s, e = m.start(), m.end()
        if not _has_overlap((s, e), occupied_ranges):
            age_val = next((g for g in m.groups() if g is not None), None)
            if not age_val:
                continue
            try:
                num = int(age_val)
            except Exception:
                continue

            # Context check: never scrub a number if followed or preceded by clinical units/stages
            context_after = text[e : e + 25]
            context_before = text[max(0, s - 25) : s]
            full_matched = m.group(0)

            # If followed by 'of <condition>' (e.g. '8 years of diabetes', 'years of smoking'), it is a disease/exposure duration, NOT patient age
            if re.search(r"^\s+of\s+(?!age\b)", context_after, re.IGNORECASE):
                continue

            # If the match explicitly contains age indicators or is followed by age/gender indicators, it is an AGE, not a duration
            has_explicit_age = bool(
                re.search(r"[- ](?:old|yo|y\.o\.|yrs|yr|y)\b|\baged?\b|\bof\s+age\b", full_matched, re.IGNORECASE)
                or re.search(r"^\s*[-/]?\s*(?:year(?:s)?[- ]old|yo|y\.o\.|male|female|man|woman|gentleman|lady|boy|girl|pt|patient)\b", context_after, re.IGNORECASE)
            )

            duration_cues = re.search(r"\b(?:for|during|past|last|after|history of|symptoms of|duration of)\s+$", context_before, re.IGNORECASE)
            if not has_explicit_age and duration_cues:
                continue
            if clinical_units.search(context_after) or clinical_prefixes.search(context_before):
                continue

            bracket = age_bracket(num)
            replacement = full_matched.replace(str(num), bracket)

            occupied_ranges.append((s, e))
            collected_spans.append(
                {
                    "start": s,
                    "end": e,
                    "type": "AGE",
                    "layer": "age",
                    "replacement": replacement,
                    "text": m.group(),
                }
            )

    # Sort spans by start offset ascending
    collected_spans.sort(key=lambda x: x["start"])

    # Reconstruct sanitized text
    chunks: list[str] = []
    last_pos = 0
    counts: dict[str, int] = {
        "NAME": 0,
        "PHONE": 0,
        "EMAIL": 0,
        "DATE": 0,
        "LOCATION": 0,
        "ID": 0,
        "ORG": 0,
        "AGE": 0,
    }
    by_layer: dict[str, int] = {"exact": 0, "regex": 0, "ner": 0, "age": 0}

    for span in collected_spans:
        chunks.append(text[last_pos : span["start"]])
        chunks.append(span["replacement"])
        last_pos = span["end"]

        t_type = span["type"]
        l_layer = span["layer"]
        counts[t_type] = counts.get(t_type, 0) + 1
        by_layer[l_layer] = by_layer.get(l_layer, 0) + 1

    chunks.append(text[last_pos:])
    scrubbed_text = "".join(chunks)

    return ScrubResult(
        text=scrubbed_text,
        counts=counts,
        by_layer=by_layer,
        spans=collected_spans,
        ner_available=ner_available,
    )


def leak_scan(payload: Any, pii_values: set[str]) -> list[str]:
    """Recursively search any payload structure for leaked identifiable PII tokens."""
    strings: list[str] = []

    def _extract_strings(item: Any) -> None:
        if isinstance(item, str):
            strings.append(item)
        elif isinstance(item, dict):
            for k, v in item.items():
                _extract_strings(k)
                _extract_strings(v)
        elif isinstance(item, (list, tuple, set)):
            for val in item:
                _extract_strings(val)

    _extract_strings(payload)
    joined_text = " ".join(strings)
    leaks: list[str] = []

    for val in pii_values:
        clean_val = val.strip()
        if len(clean_val) < 3 or is_whitelisted(clean_val):
            continue

        # Look for whole word or exact token occurrence
        pattern = r"\b" + re.escape(clean_val) + r"\b"
        if re.search(pattern, joined_text, re.IGNORECASE):
            leaks.append(clean_val)

    return leaks


def assert_no_pii(payload: Any, pii_values: set[str]) -> None:
    """Ensure no identifiable patient PII is present in the payload or raise PrivacyViolation."""
    leaks = leak_scan(payload, pii_values)
    if leaks:
        raise PrivacyViolation(
            f"PII leak detected in payload! Leaked identifiers: {leaks}"
        )
