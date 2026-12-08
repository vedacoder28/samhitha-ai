import re
from typing import Any

# Phone patterns:
# - Landlines with parentheses: (080) 23456789, (022) 2812 3456
# - Landlines with hyphen/space: 044 2812 3456, 080-23456789, 011-23456789
# - 10-digit mobile with +91/0: +91 98450 12345, 98450-12345, 98450 12345
# - Dot-separated: 98450.12345, 984.501.2345, 080.2345.6789
# - Standard international / US formats: (123) 456-7890, +1-800-555-0199
# - Cued phone numbers: phone: 12345678, mobile 9845012345, tel: 2345678
PHONE_PATTERN = re.compile(
    r"\((?:0\d{2,4}|\+91[- ]?\d{2,4})\)[- ]?\d{3,4}[- ]?\d{4}\b"
    r"|\b0\d{2,4}[- ]\d{3,4}[- ]\d{4}\b"
    r"|(?:(?:\+91[- ]?|\b0|\b)[6-9](?:[- ]?\d){9}\b)"
    r"|(?:\+\d{1,3}[- ]?)?\(?\d{3}\)?[- ]?\d{3}[- ]?\d{4}\b"
    r"|\b[6-9]\d{4}\.\d{5}\b"
    r"|\b[6-9]\d{2}\.\d{3}\.\d{4}\b"
    r"|\b[6-9]\d{3}\.\d{3}\.\d{3}\b"
    r"|\b[6-9]\d{2}\.\d{4}\.\d{3}\b"
    r"|\b(?:\+\d{1,3}[- ]?)?\d{10}\b"
    r"|\b(?:phone|mobile|tel|cell|contact)[:\s#-]*(?:\+?\d{1,4}[- ]?)?(?:\(?\d{2,5}\)?[- ]?)?\d{2,5}(?:\.\d{2,5})+\b"
    r"|\b(?:phone|mobile|tel|cell|contact)[:\s#-]*(?:\+?\d{1,4}[- ]?)?(?:\(?\d{2,5}\)?[- ]?)?\d{6,10}\b",
    re.IGNORECASE,
)

# Email pattern (excluding trailing punctuation)
EMAIL_PATTERN = re.compile(
    r"\b[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.[a-zA-Z]{2,}\b"
)

# URL pattern
URL_PATTERN = re.compile(
    r"\bhttps?://[^\s<>\"']+|\bwww\.[^\s<>\"']+\b",
    re.IGNORECASE,
)

# Absolute and partial dates (ISO, Indian, written, and partial Month Year e.g. March 1962, Mar-62, Mar 62, 04/2018)
DATE_PATTERN = re.compile(
    r"\b\d{4}[-/.]\d{1,2}[-/.]\d{1,2}\b"
    r"|\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}\b"
    r"|\b\d{1,2}(?:st|nd|rd|th)?[-/\s.]+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember))[-/\s.]+(?:19|20)?\d{2}\b"
    r"|\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember))[-/\s.]+\d{1,2}(?:st|nd|rd|th)?(?:,)?[-/\s.]+(?:19|20)\d{2}\b"
    r"|\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember))[-/\s,]+(?:(?:19|20)\d{2}|(?!\d{2}\s*(?:mg|mcg|g\b|ml|tab|tablets?|caps?|capsules?|daily|units?|iu|drops?|pills?|bid|tid|qid|od))\d{2})\b"
    r"|\b(?:0?[1-9]|1[0-2])[-/](?:19|20)\d{2}\b",
    re.IGNORECASE,
)

# Patient Identification numbers (UHID, MRN, pt id, etc.)
ID_PATTERN = re.compile(
    r"\b(?:UHID|MRN|PT\s*ID|PATIENT\s*ID|PID|CR\s*NO|IPD\s*NO|OPD\s*NO|ID\s*NO|CASE\s*ID)[:\s#-]*[A-Za-z0-9-]{4,20}\b"
    r"|\b(?:UHID|MRN)[:\s#-]*\d{6,12}\b",
    re.IGNORECASE,
)

# Long numeric identifiers (>= 9 consecutive digits or formatted groups e.g. SSN/national IDs)
LONG_ID_PATTERN = re.compile(
    r"\b\d{3}[-\s]\d{2}[-\s]\d{4}\b"
    r"|\b\d{4}[-\s]\d{4}[-\s]\d{4}\b"
    r"|\b\d{9,16}\b"
)

# Address and postal cues - excludes clinical dosage units (mg, mcg, ml, g, tab, daily, etc.) and excludes Dr (doctor)
ADDRESS_PATTERN = re.compile(
    r"\b\d{1,5}\s+(?!(?:mg|mcg|g|ml|tab|tablets?|caps?|capsules?|daily|od|bd|bid|tid|qid|units?|iu|drops?|pills?|doses?|reviewed|by)\b)(?:[A-Za-z0-9.-]+\s+){1,4}\b(?:Street|St|Road|Rd|Avenue|Ave|Boulevard|Blvd|Lane|Ln|Drive|Colony|Nagar|Apartment|Apt|Sector|Block)\b"
    r"|\b(?:PIN|ZIP|Postal)\s*(?:Code[:\s]*)?\b\d{5,6}\b",
    re.IGNORECASE,
)

# Explicit age patterns (e.g. aged 65, age 65, 65 years of age, 65 yrs of age, 65yo, 65-year-old, 65 years old, 65 yrs)
AGE_PATTERN = re.compile(
    r"\b(?:aged\s+|age\s+)(\d{1,3})\b"
    r"|\b(\d{1,3})\s*(?:year(?:s)?|yrs?)\s+of\s+age\b"
    r"|\b(\d{1,3})\s*(?:-|–|\s)*(?:year(?:s)?[- ]old|years|year|yo|y\.o\.|yrs|yr|y)\b",
    re.IGNORECASE,
)

# Doctor / clinician name cues (e.g. Dr Sharma, Dr. Smith, Doctor Jones)
DOCTOR_PATTERN = re.compile(
    r"\b(?:Dr\.|Dr|Doctor)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b"
)


def find_regex_spans(text: str) -> list[dict[str, Any]]:
    """Find all L2 regex spans for ID, doctor, email, phone, date, address in strict precedence order."""
    spans: list[dict[str, Any]] = []

    # Strict precedence order:
    # 1. Specific medical identifiers (ID_PATTERN)
    # 2. Doctor names (DOCTOR_PATTERN) - before address so "Dr Sharma" is NAME
    # 3. Web URLs
    # 4. Email addresses
    # 5. Telephone numbers
    # 6. Dates (absolute and partial)
    # 7. Long national IDs
    # 8. Addresses (with dosage exclusion)
    patterns: list[tuple[str, re.Pattern[str]]] = [
        ("ID", ID_PATTERN),
        ("NAME", DOCTOR_PATTERN),
        ("LOCATION", URL_PATTERN),
        ("EMAIL", EMAIL_PATTERN),
        ("PHONE", PHONE_PATTERN),
        ("DATE", DATE_PATTERN),
        ("ID", LONG_ID_PATTERN),
        ("LOCATION", ADDRESS_PATTERN),
    ]

    for type_name, pattern in patterns:
        for match in pattern.finditer(text):
            spans.append(
                {
                    "start": match.start(),
                    "end": match.end(),
                    "type": type_name,
                    "layer": "regex",
                    "text": match.group(),
                }
            )

    return spans
