import pytest
import secrets
import time
import config
from src.privacy.engine import scrub
from src.privacy.leak_detector import detect_leaks
from src.privacy.regex_rules import find_regex_spans
from src.node.dx_vocab import normalize
from src.node.schemas import ScrubbedQuery
from src.node.disclosure import build_peer_view
from src.node.crypto import sign_query_payload, verify_peer_query
from src.node.node import get_node


def test_scrubbed_query_rejects_any_requester_outside_config_hospitals() -> None:
    """Validate ScrubbedQuery.requester against config.HOSPITALS in __post_init__ (raise ValueError)."""
    ang = normalize("Chronic Stable Angina")
    assert ang is not None

    # Rejection of unconfigured requesters
    for bad_req in ["Hospital Rogue", "Requester Evil", "Rogue Clinic", "Hospital Other", ""]:
        with pytest.raises(ValueError, match="must be in configured federation hospitals"):
            ScrubbedQuery(
                diagnosis=ang.label,
                age_mid=65,
                requester=bad_req,
            )

    # Acceptance of properly configured hospitals
    for valid_hosp in config.HOSPITALS:
        sq = ScrubbedQuery(diagnosis=ang.label, age_mid=65, requester=valid_hosp)
        assert sq.requester == valid_hosp


def test_peer_authentication_rejects_hospital_rogue_and_requester_evil() -> None:
    """Verify that 'Hospital Rogue' and 'Requester Evil' cannot bypass crypto verification."""
    local_hosp = config.HOSPITALS[0]
    payload = '{"diagnosis": "Chronic Stable Angina"}'
    ts = time.time()
    nonce = secrets.token_hex(16)

    for rogue in ["Hospital Rogue", "Requester Evil"]:
        # Signing will not register rogue in federation registry because startswith exceptions are gone
        sig = sign_query_payload(rogue, payload, ts, nonce)
        valid, reason = verify_peer_query(
            requester=rogue,
            canonical_json_str=payload,
            signature_hex=sig,
            ts=ts,
            nonce=secrets.token_hex(16),
            local_hospital=local_hosp,
        )
        assert valid is False
        assert "not a registered hospital" in str(reason)


def test_peer_preview_uses_configured_hospital() -> None:
    """peer_preview builds a requester name from config and succeeds."""
    node = get_node(config.HOSPITALS[0])
    has_code = node.has_login_code()
    if not has_code:
        node.set_login_code("Password123!")
    _, token = node.authenticate("Password123!")

    ang = normalize("Chronic Stable Angina")
    assert ang is not None
    peer_req = next(h for h in config.HOSPITALS if h != config.HOSPITALS[0])
    q = ScrubbedQuery(diagnosis=ang.label, age_mid=65, requester=peer_req)

    res = node.peer_preview(q, session_token=token)
    assert res is not None
    assert "error" not in res


def test_small_cohort_5_to_9_disclosure_strong_invariants() -> None:
    """For 5 <= n < 10: remove median from headline, publish outcomes only as bands or 'Suppressed'.

    Neither outcomes nor headline contains an exact count or median, and sum of numeric values != n.
    """
    n = 5
    raw_stats = {
        "matching_cases": n,
        "avg_similarity": 0.95,
        "outcomes": {"improved": 5, "unresponsive": 0, "worsened": 0},
        "recovery_days": {"median": 9, "p25": 7, "p75: 14": 14, "n": 5},
        "treatments": [{"drug": "Metoprolol", "cases": 5, "improved": 5}],
        "treatment_changes": {"count": 0, "reasons": {}},
    }
    view = build_peer_view(raw_stats, hospital="Hospital A", query_hash="hash123")

    # 1. Headline invariants
    headline = view["headline"]
    assert "recovery time withheld" in headline
    assert "median recovery" not in headline.lower()
    assert " 5 " not in f" {headline} "  # No exact count 5 in headline

    # 2. Outcomes invariants
    outcomes = view["outcomes"]
    assert isinstance(outcomes, dict)
    for k, val in outcomes.items():
        assert not isinstance(val, int), f"Outcome '{k}' published exact int {val}"
        assert val in ("Suppressed", "<3", "High >70%", "Moderate 40-70%", "Low <40%")

    # 3. Sum of all numeric values in payload cannot equal n (5)
    def extract_numerics(obj):
        nums = []
        if isinstance(obj, (int, float)) and not isinstance(obj, bool):
            nums.append(obj)
        elif isinstance(obj, dict):
            for v in obj.values():
                nums.extend(extract_numerics(v))
        elif isinstance(obj, list):
            for item in obj:
                nums.extend(extract_numerics(item))
        return nums

    numerics = extract_numerics(view)
    assert sum(numerics) != n, f"Sum of numeric values in payload equaled n={n}: {numerics}"
    assert n not in numerics, f"Cohort size {n} appeared as an exact numeric value in payload"


def test_dot_phone_restricted_and_lab_values_preserved() -> None:
    """Restrict dot-separated phone to [6-9] mobile with 10 digits or cued; preserve lab values."""
    # Phones should be redacted
    res_mobile = scrub("Patient phone 98450.12345 registered", pii_values={})
    assert "98450.12345" not in res_mobile.text

    res_cued = scrub("Contact tel: 080.2345.6789 today", pii_values={})
    assert "080.2345.6789" not in res_cued.text

    # Lab values and clinical metrics MUST be unchanged
    for lab_text in [
        "Platelets 250.000 /uL",
        "WBC 11.200",
        "Weight 70.250 kg",
    ]:
        res = scrub(lab_text, pii_values={})
        assert res.text == lab_text, f"Lab text '{lab_text}' was altered to '{res.text}'"


def test_age_years_of_age_and_partial_dates() -> None:
    """Add 'N years of age', 'N yrs of age', partial dates 'Mar-62'/'Mar 62', and preserve '8 years of diabetes'."""
    # 1. Age scrubbing
    res_age1 = scrub("Patient is 64 years of age presented today", pii_values={})
    assert "64 years of age" not in res_age1.text
    assert "60-69 years of age" in res_age1.text

    res_age2 = scrub("Patient is 64 yrs of age presented today", pii_values={})
    assert "64 yrs of age" not in res_age2.text
    assert "60-69 yrs of age" in res_age2.text

    # 2. Negative test: disease duration MUST be preserved
    res_dur = scrub("Known case of 8 years of diabetes mellitus", pii_values={})
    assert "8 years of diabetes" in res_dur.text
    assert "0-9 years of diabetes" not in res_dur.text

    # 3. Partial dates Mar-62 and Mar 62
    res_date1 = scrub("DOB: Mar-62 on chart", pii_values={})
    assert "Mar-62" not in res_date1.text

    res_date2 = scrub("DOB: Mar 62 on chart", pii_values={})
    assert "Mar 62" not in res_date2.text

    # 4. Own-age leak check
    leak1, r1 = detect_leaks(
        summary={"summary": "Patient is 64 years of age"},
        card={"summary": "Patient is 64 years of age"},
        record={"personal": {"age": 64}},
    )
    assert leak1 is True
    assert "64" in str(r1)

    leak2, r2 = detect_leaks(
        summary={"summary": "Patient is 64 yrs of age"},
        card={"summary": "Patient is 64 yrs of age"},
        record={"personal": {"age": 64}},
    )
    assert leak2 is True
    assert "64" in str(r2)
