import pytest
from src.privacy.engine import scrub
from src.privacy.regex_rules import find_regex_spans, ADDRESS_PATTERN, PHONE_PATTERN
from src.privacy.leak_detector import detect_leaks
from src.node.dx_vocab import normalize
from src.node.schemas import ScrubbedQuery
from src.node.aggregate import group_summary
from src.node.disclosure import build_peer_view
from src.node.crypto import verify_peer_query, sign_query_payload
from src.node.node import get_node
import config


def test_dose_not_destroyed_by_address_regex() -> None:
    """Verify address regex does not swallow dosages ('50 mg daily reviewed by Dr')."""
    text = "Metoprolol 50 mg daily reviewed by Dr Sharma"
    spans = find_regex_spans(text)
    types = [s["type"] for s in spans]
    # Should find NAME for Dr Sharma, but NOT LOCATION for 50 mg daily
    assert "LOCATION" not in types
    res = scrub(text)
    assert "50 mg" in res.text
    assert "Dr Sharma" not in res.text


def test_uhid_and_id_regex_coverage() -> None:
    """Verify UHID, pt id, and local phone numbers are captured by regex."""
    assert any(s["type"] == "ID" for s in find_regex_spans("UHID 44112233 admitted"))
    assert any(s["type"] == "ID" for s in find_regex_spans("pt id 44112233 seen"))
    assert any(s["type"] == "PHONE" for s in find_regex_spans("call (080) 23456789"))
    assert any(s["type"] == "PHONE" for s in find_regex_spans("contact 044 2812 3456"))
    assert any(s["type"] == "PHONE" for s in find_regex_spans("mobile 98450.12345"))


def test_partial_dates_scrubbed() -> None:
    """Verify partial dates without days (e.g. March 1962, 03/1962) are scrubbed."""
    res = scrub("Born in March 1962 and diagnosed in 04/2018")
    assert "March 1962" not in res.text
    assert "04/2018" not in res.text
    assert "[DATE]" in res.text


def test_age_scrubber_with_for_preposition() -> None:
    """Verify 'Referred for 64-year-old male' scrubs age to decade bracket."""
    res = scrub("Referred for 64-year-old male with angina")
    assert "64" not in res.text
    assert "60-69" in res.text


def test_eponym_context_distinguishes_patient_name_from_disease() -> None:
    """Verify eponyms in patient name are scrubbed when standalone, but preserved in medical disease context."""
    # Patient named Robert Bell
    pii = {"Robert": "NAME", "Bell": "NAME"}
    # Standalone Bell should be scrubbed
    res_name = scrub("Patient Bell presented for follow up", pii_values=pii)
    assert "Bell" not in res_name.text
    assert "[NAME]" in res_name.text

    # Bell's palsy should preserve Bell's palsy as clinical condition
    res_disease = scrub("History of Bell's palsy in 2020", pii_values=pii)
    assert "Bell's palsy" in res_disease.text


def test_leak_detector_digit_normalized_and_email() -> None:
    """Verify leak detector catches digit-normalized phone leaks and email leaks."""
    rec = {
        "personal": {
            "full_name": "Sarah Parkinson",
            "phone": "98450 12345",
            "email": "sarah.p@example.com",
            "age": 64,
        }
    }
    # Summary containing formatted phone digits in unexpected spacing or dots
    sum1 = {"text": "Call patient at 984.501.2345 tomorrow"}
    card1 = {"patient_id": "P1"}
    has_leak, reason = detect_leaks(sum1, card1, rec)
    assert has_leak is True
    assert "phone" in reason.lower()

    # Summary containing email
    sum2 = {"text": "Contact sarah.p@example.com for records"}
    card2 = {"patient_id": "P2"}
    has_leak2, reason2 = detect_leaks(sum2, card2, rec)
    assert has_leak2 is True
    assert "email" in reason2.lower()


def test_recovery_days_and_counts_not_leaked_in_5_to_9_band() -> None:
    """Verify n=5 cohort does not disclose individual recovery quantiles or exact cohort size n."""
    ang, ckd = normalize("Chronic Stable Angina"), normalize("CKD Stage 3")
    cards = [
        {
            "patient_id": f"P{i}",
            "department": "Cardiology",
            "age_bracket": "60-69",
            "age_mid": 65,
            "gender": "M",
            "primary_diagnosis": ang.label,
            "dx_concept": ang.id,
            "comorbidities_csv": ckd.label,
            "comorbidity_concepts_csv": ckd.id,
            "egfr_band": "45-59 (G3a)",
            "status": "Improved",
            "effective_drugs_csv": "Metoprolol",
            "days_to_recovery": d,
            "treatment_changed": 0,
            "change_reason": None,
            "share_status": "shared",
            "visit_week": "2026-W40",
            "summary_version": 1,
        }
        for i, d in enumerate([3, 7, 9, 14, 30])
    ]
    peer_hosp = config.HOSPITALS[1]
    q = ScrubbedQuery(diagnosis=ang.label, comorbidities=[ckd.label], age_mid=65, requester=peer_hosp)
    s = group_summary(cards, q, hospital=config.HOSPITALS[0])

    # In 5-9 band, recovery_days quantiles and n must be suppressed
    assert s["recovery_days"] == {}
    assert s["matching_cases"] == "5-9"
    assert "recovery time withheld" in s["headline"]
    assert "median recovery" not in s["headline"].lower()
    for v in s["outcomes"].values():
        assert not isinstance(v, int)


def test_suppression_marker_for_complement_does_not_say_less_than_3() -> None:
    """Verify complement suppression for 5 out of 6 improved does not label count as '<3'."""
    ang, ckd = normalize("Chronic Stable Angina"), normalize("CKD Stage 3")
    cards = [
        {
            "patient_id": f"P{i}",
            "department": "Cardiology",
            "age_bracket": "60-69",
            "age_mid": 65,
            "gender": "M",
            "primary_diagnosis": ang.label,
            "dx_concept": ang.id,
            "comorbidities_csv": ckd.label,
            "comorbidity_concepts_csv": ckd.id,
            "egfr_band": "45-59 (G3a)",
            "status": "Improved" if i < 5 else "Unresponsive",
            "effective_drugs_csv": "Metoprolol",
            "days_to_recovery": 10,
            "treatment_changed": 0,
            "change_reason": None,
            "share_status": "shared",
            "visit_week": "2026-W40",
            "summary_version": 1,
        }
        for i in range(6)
    ]
    peer_hosp = config.HOSPITALS[1]
    q = ScrubbedQuery(diagnosis=ang.label, comorbidities=[ckd.label], age_mid=65, requester=peer_hosp)
    s = group_summary(cards, q, hospital=config.HOSPITALS[0])

    # For 5 improved out of 6, it should NOT say '<3'
    assert s["outcomes"]["improved"] != "<3"
    assert s["outcomes"]["improved"] == "Suppressed" or s["outcomes"]["improved"] == "≥3"


def test_rogue_requester_strictly_rejected() -> None:
    """Verify unknown / rogue requesters not pre-registered in federation are strictly rejected."""
    ang = normalize("Chronic Stable Angina")
    q = ScrubbedQuery(diagnosis=ang.label, age_mid=65, requester=config.HOSPITALS[0])
    import time, secrets
    for rogue in ["Rogue Clinic", "Hospital Rogue", "Requester Evil"]:
        valid, err = verify_peer_query(
            requester=rogue,
            canonical_json_str=q.canonical_json(),
            signature_hex="deadbeef" * 8,
            ts=time.time(),
            nonce=secrets.token_hex(16),
            local_hospital=config.HOSPITALS[0],
        )
        assert valid is False
        assert "not a registered hospital in federation" in str(err)
