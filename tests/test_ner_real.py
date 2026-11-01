import random
import re
import pytest
from src.privacy.engine import scrub
from src.privacy.ner import get_nlp
from src.privacy.regex_rules import PHONE_PATTERN

spacy = pytest.importorskip("spacy")
try:
    spacy.load("en_core_web_sm")
except Exception:
    pytest.skip("en_core_web_sm not installed", allow_module_level=True)


def test_real_ner_redaction_and_preservation() -> None:
    """Verify real spaCy model redacts names, localities, and dates, while preserving clinical terms and durations."""
    text = (
        "Patient seen by Dr Sharma at Apollo Hospital in Jayanagar on 14/03/2024. "
        "Diagnosed with Parkinson's disease and Cushing syndrome. "
        "Prescribed Metoprolol 50 mg daily for 2 weeks, following symptoms for 8 years."
    )
    res = scrub(text, pii_values={})

    # Names, doctor names, hospital names, localities, dates redacted
    assert "Sharma" not in res.text
    assert "Apollo Hospital" not in res.text
    assert "Jayanagar" not in res.text
    assert "14/03/2024" not in res.text

    # Clinical conditions, drug names, and durations preserved
    assert "Parkinson's disease" in res.text
    assert "Cushing syndrome" in res.text
    assert "Metoprolol" in res.text
    assert "2 weeks" in res.text
    assert "8 years" in res.text


def test_property_200_random_phones_never_leak_digits() -> None:
    """Verify 200 randomly generated phone strings are stripped of their digits after scrub."""
    delimiters = [" ", "-", ""]
    prefixes = ["+91 ", "+91-", "0", ""]

    for _ in range(200):
        prefix = random.choice(prefixes)
        delim = random.choice(delimiters)
        first_digit = str(random.randint(6, 9))
        remaining_digits = "".join(str(random.randint(0, 9)) for _ in range(9))
        ten_digits = first_digit + remaining_digits

        if delim:
            phone_str = prefix + ten_digits[:5] + delim + ten_digits[5:]
        else:
            phone_str = prefix + ten_digits

        sentence = f"Please contact the duty officer at {phone_str} regarding discharge."
        res = scrub(sentence, pii_values={"phone": [phone_str]})

        # Digits of the 10-digit number must never appear in the scrubbed text
        assert ten_digits not in res.text
        assert phone_str not in res.text
