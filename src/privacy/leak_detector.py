import re
from typing import Any, Optional
from src.privacy.regex_rules import DATE_PATTERN, EMAIL_PATTERN, PHONE_PATTERN
from src.privacy.vocab import COMMON_MEDICAL_TERMS, EPONYMS, is_eponym_context, is_whitelisted


def _extract_strings(obj: Any) -> list[str]:
    """Recursively extract all string values from a nested dictionary, list, or scalar."""
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            out.append(str(k))
            out.extend(_extract_strings(v))
    elif isinstance(obj, (list, tuple, set)):
        for item in obj:
            out.extend(_extract_strings(item))
    return out


def detect_leaks(
    summary: dict[str, Any],
    card: dict[str, Any],
    record: dict[str, Any],
) -> tuple[bool, Optional[str]]:
    """Recursively scan summary and card for leaked phones, exact dates, names, emails, or un-bracketed age."""
    summary_strings = _extract_strings(summary)
    card_strings = _extract_strings(card)
    all_strings = summary_strings + card_strings
    combined_text = " \n ".join(all_strings)

    # Check (a): Phone numbers using the updated phone regex
    for m in PHONE_PATTERN.finditer(combined_text):
        reason = f"PII leak detected: Phone number exposed '{m.group()}'"
        summary["share_status"] = "blocked"
        summary["block_reason"] = reason
        card["share_status"] = "blocked"
        return (True, reason)

    # Check (b): Digit-normalized comparison for patient phone and contact numbers
    personal = record.get("personal", {})
    patient_phone = personal.get("phone", "")
    em_phone = personal.get("emergency_contact_phone", "")
    for p_num in [patient_phone, em_phone]:
        digits = re.sub(r"\D", "", str(p_num))
        if len(digits) >= 7:
            # Check normalized digits in continuous digit streams across summary
            for chunk in re.findall(r"(?:[\d\s.-]{7,25})", combined_text):
                chunk_digits = re.sub(r"\D", "", chunk)
                if digits in chunk_digits:
                    reason = f"PII leak detected: Phone number exposed '{p_num}' (normalized digits matched in '{chunk.strip()}')"
                    summary["share_status"] = "blocked"
                    summary["block_reason"] = reason
                    card["share_status"] = "blocked"
                    return (True, reason)

    # Check (c): Email addresses (via pattern and record["personal"]["email"])
    for m in EMAIL_PATTERN.finditer(combined_text):
        reason = f"PII leak detected: Email address exposed '{m.group()}'"
        summary["share_status"] = "blocked"
        summary["block_reason"] = reason
        card["share_status"] = "blocked"
        return (True, reason)

    rec_email = personal.get("email", "").strip()
    if rec_email and rec_email.lower() in combined_text.lower():
        reason = f"PII leak detected: Patient email exposed '{rec_email}'"
        summary["share_status"] = "blocked"
        summary["block_reason"] = reason
        card["share_status"] = "blocked"
        return (True, reason)

    # Check (d): Dates formatted as exact days (ISO YYYY-MM-DD or Indian formats DD/MM/YYYY, etc.)
    for s in all_strings:
        # Ignore ISO timestamps like 2026-03-15T12:00:00Z and ISO week bins like 2026-W11
        if re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", s) or re.match(r"^\d{4}-W\d{2}$", s):
            continue
        for m in DATE_PATTERN.finditer(s):
            matched_date = m.group()
            reason = f"PII leak detected: Exact calendar date exposed '{matched_date}'"
            summary["share_status"] = "blocked"
            summary["block_reason"] = reason
            card["share_status"] = "blocked"
            return (True, reason)

    # Check (e): Patient name or tokens from record["personal"]["full_name"]
    full_name = personal.get("full_name", "").strip()
    if full_name:
        if re.search(r"\b" + re.escape(full_name) + r"\b", combined_text, re.IGNORECASE):
            reason = f"PII leak detected: Patient name exposed '{full_name}'"
            summary["share_status"] = "blocked"
            summary["block_reason"] = reason
            card["share_status"] = "blocked"
            return (True, reason)
        tokens = [
            t
            for t in re.findall(r"[A-Za-z]+", full_name)
            if len(t) >= 3 and t.lower() not in COMMON_MEDICAL_TERMS
        ]
        for tok in tokens:
            pattern = r"\b" + re.escape(tok) + r"\b"
            for m in re.finditer(pattern, combined_text, re.IGNORECASE):
                s_idx, e_idx = m.start(), m.end()
                # If token matches an eponym, allow only if it appears in medical disease context
                if tok.lower() in EPONYMS and is_eponym_context(combined_text, s_idx, e_idx):
                    continue
                reason = f"PII leak detected: Patient name token exposed '{tok}'"
                summary["share_status"] = "blocked"
                summary["block_reason"] = reason
                card["share_status"] = "blocked"
                return (True, reason)

    # Check (f): Raw un-bracketed age matching record["personal"]["age"]
    age = personal.get("age")
    if age is not None:
        try:
            age_int = int(age)
            age_patterns = [
                rf"\b(?:age\s+|aged\s+){age_int}\b",
                rf"\b{age_int}\s*(?:-|–|\s)*(?:yo|y\.o\.|year(?:s)?[- ]*old|years old|years|year|yrs?|y)\b",
                rf"\b{age_int}\s*(?:year(?:s)?|yrs?)\s+of\s+age\b",
            ]
            for pat in age_patterns:
                if re.search(pat, combined_text, re.IGNORECASE):
                    reason = f"PII leak detected: Exact un-bracketed age exposed '{age_int}'"
                    summary["share_status"] = "blocked"
                    summary["block_reason"] = reason
                    card["share_status"] = "blocked"
                    return (True, reason)
        except Exception:
            pass

    return (False, None)
