import math
from unittest.mock import patch
import pytest
from src.embeddings import (
    HashEmbeddingFunction,
    get_embedding_backend_name,
    get_embedding_function,
)
from src.llm_client import LLMClient
from src.privacy.engine import (
    PrivacyViolation,
    age_bracket,
    assert_no_pii,
    collect_pii_typed,
    collect_pii_values,
    egfr_band,
    leak_scan,
    scrub,
)
from src.privacy.ner import find_ner_spans, is_absolute_date
from src.privacy.regex_rules import find_regex_spans
from src.privacy.sanitizer import build_public_keywords, sanitize_query
from src.privacy.vocab import is_whitelisted
from src.stats import rate_with_flag, wilson_interval
from tests.fixtures import FakeNLP, make_sample_record


def test_exact_match_pii_removal() -> None:
    """Verify exact match removes patient name, tokens, DOB variants, phone variants, and email."""
    record = make_sample_record(
        full_name="Alice Johnson",
        dob="1960-05-12",
        phone="(555) 234-5678",
        email="alice.j@hospital.org",
        emergency_contact_name="Bob Johnson",
        emergency_contact_phone="555-987-6543",
    )
    pii_typed = collect_pii_typed(record)

    text = (
        "Patient Alice Johnson was seen today. Contact email is alice.j@hospital.org. "
        "Phone number: (555) 234-5678, alternative 5552345678. Born on 12/05/1960 (also May 12, 1960). "
        "Emergency contact is Bob Johnson at 555-987-6543."
    )

    result = scrub(text, pii_values=pii_typed)

    assert "Alice" not in result.text
    assert "Johnson" not in result.text
    assert "alice.j@hospital.org" not in result.text
    assert "555-234-5678" not in result.text
    assert "5552345678" not in result.text
    assert "12/05/1960" not in result.text
    assert "May 12, 1960" not in result.text
    assert "Bob" not in result.text

    assert "[NAME]" in result.text
    assert "[EMAIL]" in result.text
    assert "[PHONE]" in result.text
    assert "[DATE]" in result.text
    assert result.by_layer["exact"] > 0


def test_regex_catches_identifiers() -> None:
    """Verify L2 regex catches phones, emails, dates, long IDs, and MRNs."""
    text = (
        "Call +1-800-555-0199 or email care@clinic.org. "
        "Admitted 14-Aug-2022. National ID 123456789012. MRN: MRN-44821."
    )
    spans = find_regex_spans(text)
    span_types = {s["type"] for s in spans}

    assert "PHONE" in span_types
    assert "EMAIL" in span_types
    assert "DATE" in span_types
    assert "ID" in span_types

    result = scrub(text, pii_values={})
    assert "+1-800-555-0199" not in result.text
    assert "care@clinic.org" not in result.text
    assert "14-Aug-2022" not in result.text
    assert "123456789012" not in result.text
    assert "MRN-44821" not in result.text
    assert result.by_layer["regex"] >= 4


def test_fake_ner_redactions_and_duration_preservation() -> None:
    """Verify fake-NER redacts PERSON, GPE, absolute DATE while keeping relative duration."""
    fake_pipeline = FakeNLP(
        [
            {"text": "Dr. Robert", "label": "PERSON"},
            {"text": "London", "label": "GPE"},
            {"text": "October 10, 2020", "label": "DATE"},
            {"text": "2 weeks", "label": "DATE"},
        ]
    )

    text = "Dr. Robert treated the patient in London on October 10, 2020 for 2 weeks."
    spans, ner_avail = find_ner_spans(text, nlp_override=fake_pipeline)

    assert ner_avail is True
    redacted_texts = [s["text"] for s in spans]

    assert any("Robert" in t for t in redacted_texts)
    assert any("London" in t for t in redacted_texts)
    assert any("October 10, 2020" in t for t in redacted_texts)
    # Relative duration "2 weeks" must be KEPT (not in redacted spans)
    assert not any("2 weeks" in t for t in redacted_texts)

    result = scrub(text, pii_values={}, nlp_override=fake_pipeline)
    assert "[LOCATION]" in result.text
    assert "2 weeks" in result.text


def test_whitelist_keeps_eponyms() -> None:
    """Verify medical eponyms like Parkinson's disease are not redacted."""
    text = "Patient presents with Parkinson's disease and Hashimoto's thyroiditis."
    assert is_whitelisted("Parkinson") is True
    assert is_whitelisted("Parkinson's") is True
    assert is_whitelisted("Hashimoto") is True

    fake_pipeline = FakeNLP(
        [
            {"text": "Parkinson's", "label": "PERSON"},
            {"text": "Hashimoto's", "label": "PERSON"},
        ]
    )

    result = scrub(text, pii_values={}, nlp_override=fake_pipeline)
    assert "Parkinson's disease" in result.text
    assert "Hashimoto's thyroiditis" in result.text
    assert "[NAME]" not in result.text


def test_age_generalization() -> None:
    """Verify age generalization replaces explicit ages with decade brackets."""
    text = "Patient is a 64-year-old retired teacher, aged 64."
    result = scrub(text, pii_values={})

    assert "60-69-year-old" in result.text
    assert "aged 60-69" in result.text
    assert "64-year-old" not in result.text
    assert result.counts["AGE"] == 2
    assert result.by_layer["age"] == 2


def test_typed_placeholders_and_spans_accuracy() -> None:
    """Verify typed placeholders and character span offsets align with original text."""
    text = "Contact Dr. Smith at 555-123-4567 on 2021-04-10."
    pii = {"Dr. Smith": "NAME", "Smith": "NAME"}
    result = scrub(text, pii_values=pii)

    assert len(result.spans) >= 2
    for s in result.spans:
        assert 0 <= s["start"] < s["end"] <= len(text)
        assert text[s["start"] : s["end"]] == s["text"]


def test_leak_scan_finds_planted_name() -> None:
    """Verify leak scan discovers planted patient names and assert_no_pii raises."""
    pii = {"Alice", "Johnson"}
    clean_payload = {
        "summary": "Patient presented with angina and received [NAME].",
        "cohort": {"age": "60-69", "status": "Improved"},
    }
    assert leak_scan(clean_payload, pii) == []

    leaky_payload = {
        "summary": "Patient Alice was admitted yesterday.",
        "cohort": {"age": "60-69"},
    }
    leaks = leak_scan(leaky_payload, pii)
    assert "Alice" in leaks

    with pytest.raises(PrivacyViolation):
        assert_no_pii(leaky_payload, pii)


def test_fail_closed_when_ner_unavailable() -> None:
    """Verify fail-closed status when the spaCy NER layer cannot be loaded."""
    with patch("src.privacy.ner.get_nlp", return_value=None):
        spans, ner_avail = find_ner_spans("Any text")
        assert ner_avail is False

        res = scrub("Alice visited today.", pii_values={})
        assert res.ner_available is False


def test_sanitizer_removes_patient_name() -> None:
    """Verify sanitizer strips patient names before queries leave the node."""
    hospital_pii = {"Alice Johnson", "Alice", "Johnson"}
    raw_query = "What is the recommended dose of ranolazine for Alice Johnson?"
    clean_text, counts = sanitize_query(raw_query, hospital_pii)

    assert "Alice" not in clean_text
    assert "Johnson" not in clean_text
    assert "[NAME]" in clean_text
    assert counts["NAME"] > 0


def test_build_public_keywords_excludes_demographics() -> None:
    """Verify build_public_keywords returns clinical terms and never age, gender, or IDs."""
    profile = {
        "age": 64,
        "gender": "M",
        "diagnosis": "Angina",
        "comorbidities": ["CKD Stage 3", "Hypertension"],
    }
    message = "64M male patient with angina. What about ranolazine and aspirin dosage?"

    keywords = build_public_keywords(profile, message)

    assert len(keywords) <= 4
    lowered = [k.lower() for k in keywords]

    # Must contain medical terms
    assert any("angina" in k for k in lowered)

    # Must NOT contain age, gender, or demographic tokens
    for k in lowered:
        assert "64" not in k
        assert "64m" != k
        assert "male" != k
        assert "man" != k


def test_wilson_interval_known_values() -> None:
    """Verify Wilson interval computation against known reference values."""
    zero_lower, zero_upper = wilson_interval(0, 0)
    assert zero_lower == 0.0 and zero_upper == 0.0

    low, high = wilson_interval(8, 10, z=1.96)
    assert math.isclose(low, 0.49015, rel_tol=1e-3)
    assert math.isclose(high, 0.94331, rel_tol=1e-3)

    flagged = rate_with_flag(2, 4)
    assert flagged["low_sample"] is True
    assert flagged["pct"] == 50.0

    unflagged = rate_with_flag(8, 10)
    assert unflagged["low_sample"] is False
    assert unflagged["pct"] == 80.0


def test_embedding_fallback_to_hash() -> None:
    """Verify embedding function falls back to HashEmbeddingFunction when default fails."""
    with patch(
        "chromadb.utils.embedding_functions.DefaultEmbeddingFunction",
        side_effect=Exception("Network/ONNX unavailable"),
    ):
        fn = get_embedding_function(backend="chroma_default")
        assert isinstance(fn, HashEmbeddingFunction)
        assert get_embedding_backend_name(fn) == "hash"

        # Check embedding dimension and unit length
        embeddings = fn(["Angina with CKD stage 3"])
        assert len(embeddings) == 1
        vec = embeddings[0]
        assert len(vec) == 384
        norm = math.sqrt(sum(x * x for x in vec))
        assert math.isclose(norm, 1.0, rel_tol=1e-3)


def test_helpers_age_bracket_and_egfr_band() -> None:
    """Verify age bracket decade bins and clinical eGFR renal function staging bands."""
    assert age_bracket(64) == "60-69"
    assert age_bracket(12) == "10-19"
    assert age_bracket(None) == "Unknown"

    assert egfr_band(95) == "≥90 (G1)"
    assert egfr_band(70) == "60-89 (G2)"
    assert egfr_band(50) == "45-59 (G3a)"
    assert egfr_band(35) == "30-44 (G3b)"
    assert egfr_band(20) == "15-29 (G4)"
    assert egfr_band(10) == "<15 (G5)"
    assert egfr_band(None) == "Unknown"


def test_llm_client_mock_mode() -> None:
    """Verify LLM client runs deterministically in mock mode without network calls."""
    client = LLMClient(force_mock=True)
    assert client.mode == "mock"
    assert client.complete(system="System", user="User") == ""


def test_spacy_integration_if_available() -> None:
    """Integration test verifying real en_core_web_sm pipeline when installed."""
    pytest.importorskip("en_core_web_sm")
    text = "Dr. Alice was seen in London on 12 March 2021 for 2 weeks."
    spans, available = find_ner_spans(text)
    assert available is True
    # At least one location or date found by standard pipeline
    assert any(s["type"] in {"LOCATION", "DATE", "NAME"} for s in spans)


def test_all_phone_variations_in_defect_list_caught() -> None:
    """Verify phone regex catches 10-digit Indian formats, +91 prefixes, spaces, and dashes."""
    test_cases = [
        "98450 12345",
        "98450-12345",
        "+91 98450 12345",
        "+91-98450-12345",
        "+919845012345",
        "09845012345",
        "098450 12345",
    ]
    for num in test_cases:
        text = f"Contact patient at {num} regarding lab reports."
        spans = find_regex_spans(text)
        assert any(s["type"] == "PHONE" for s in spans), f"Failed to detect phone number: {num}"
        scrubbed = scrub(text, pii_values={})
        assert num not in scrubbed.text, f"Phone number not scrubbed: {num}"
        assert "[PHONE]" in scrubbed.text


def test_bare_integers_and_dosages_never_scrubbed_as_age() -> None:
    """Verify bare integers in dosages, lab stages, and vitals are never scrubbed as age."""
    clinical_notes = (
        "Prescribed Metoprolol 50mg daily. Diagnosed with Stage 3 CKD. "
        "Blood pressure was 135 mmHg, pulse 72 bpm, weight 68 kg, height 172 cm. "
        "Administered 25 mcg levothyroxine and 5 ml saline. HbA1c is 7%, Grade 2 murmur, Type 2 diabetes."
    )
    result = scrub(clinical_notes, pii_values={})
    assert result.counts.get("AGE", 0) == 0, f"Bare integers were falsely classified as age: {result.counts}"
    assert "50mg" in result.text
    assert "Stage 3" in result.text
    assert "135 mmHg" in result.text
    assert "72 bpm" in result.text
    assert "68 kg" in result.text
    assert "25 mcg" in result.text
    assert "5 ml" in result.text
    assert "7%" in result.text
    assert "Grade 2" in result.text
    assert "Type 2" in result.text


def test_explicit_age_formats_scrubbed_to_brackets() -> None:
    """Verify explicit age patterns like '65yo' and 'aged 65' are scrubbed to decade brackets."""
    text = "Patient is 65yo male, aged 65, evaluated today. Another patient was 42 years old and 78 y."
    result = scrub(text, pii_values={})
    assert "65yo" not in result.text
    assert "aged 65" not in result.text
    assert "60-69yo" in result.text or "[AGE]" in result.text
    assert "aged 60-69" in result.text or "[AGE]" in result.text
    assert "40-49 years old" in result.text or "[AGE]" in result.text
    assert result.counts.get("AGE", 0) >= 2


def test_indian_date_formats_scrubbed() -> None:
    """Verify Indian calendar date formats (DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY, DD Month YYYY) are scrubbed."""
    dates = [
        "15/08/2023",
        "15-08-2023",
        "15.08.2023",
        "15 August 2023",
        "26 Jan 2024",
    ]
    for d in dates:
        text = f"Encounter occurred on {d} at primary clinic."
        spans = find_regex_spans(text)
        assert any(s["type"] == "DATE" for s in spans), f"Failed to detect date format: {d}"
        res = scrub(text, pii_values={})
        assert d not in res.text, f"Date {d} was not scrubbed"
        assert "[DATE]" in res.text


def test_spacy_missing_raises_runtime_error_when_require_ner_true(monkeypatch) -> None:
    """Verify missing spaCy en_core_web_sm returns None so system fails closed instead of crashing."""
    # Updated per Claude review: spaCy absence must fail closed (return None, share_status=blocked) rather than crashing with RuntimeError.
    import config
    from src.privacy.ner import get_nlp
    monkeypatch.setattr(config, "REQUIRE_NER", True)
    get_nlp.cache_clear()
    with patch("spacy.load", side_effect=Exception("Model not found")):
        assert get_nlp() is None
    get_nlp.cache_clear()


def test_leak_detector_catches_nested_leaks_and_flips_to_blocked() -> None:
    """Verify leak detector scans nested structures, identifies leaks, and flips share_status to blocked."""
    from src.privacy.leak_detector import detect_leaks
    record = {
        "personal": {
            "full_name": "Ramesh Kumar",
            "age": 64,
            "phone": "98450 12345",
        }
    }
    summary = {
        "share_status": "shared",
        "sections": [
            {
                "heading": "History",
                "nested_dict": {"notes": "Call Dr. on 98450 12345 for Ramesh updates"},
            }
        ],
    }
    card = {"share_status": "shared"}

    has_leak, reason = detect_leaks(summary, card, record)
    assert has_leak is True
    assert summary["share_status"] == "blocked"
    assert card["share_status"] == "blocked"
    assert "PII leak detected" in str(summary.get("block_reason"))


def test_scrubbed_spans_json_written_without_plaintext(temp_data_dir) -> None:
    """Verify companion scrubbed_spans.json is written alongside summary.json containing only 8-char hashes."""
    from src.node.node import get_node
    from src.node.storage import get_patient_dir
    import json
    hospital = "Hospital A"
    node = get_node(hospital)
    node.set_login_code("HospitalPass123")
    _, token = node.authenticate("HospitalPass123")

    rec = make_sample_record(
        patient_id="HA-CAR-0001",
        hospital=hospital,
        department="Cardiology",
        full_name="Alice Johnson",
        phone="98450 12345",
    )
    rec["clinical"]["notes"] = "Patient Alice Johnson was contacted at 98450 12345 on 15/03/2026."
    res = node.save_patient(rec, session_token=token)

    p_dir = get_patient_dir(hospital, "HA-CAR-0001")
    spans_path = p_dir / "scrubbed_spans.json"
    assert spans_path.exists(), "scrubbed_spans.json must exist alongside summary.json"

    with open(spans_path, "r", encoding="utf-8") as f:
        spans_data = json.load(f)

    assert isinstance(spans_data, list)
    assert len(spans_data) > 0
    for item in spans_data:
        assert "entity_type" in item
        assert "original_span_hash_sha256_8char" in item
        assert len(item["original_span_hash_sha256_8char"]) == 8
        assert "start_char" in item
        assert "end_char" in item
        assert "rule_or_model" in item
        # MUST NOT contain plain text keys or values
        assert "text" not in item
        assert "Alice" not in str(item)
        assert "98450" not in str(item)
