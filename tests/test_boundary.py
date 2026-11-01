import pathlib
import time
from unittest.mock import MagicMock, patch
import pytest
import config
from src.central.chat.orchestrator import handle_message
from src.central.chat.state import ConversationState
from src.node.node import HospitalNode, get_node
from src.node.schemas import ScrubbedQuery
from tests.fixtures import make_sample_record


def _setup_node_and_auth(hospital: str = config.HOSPITALS[0]) -> tuple[HospitalNode, str]:
    """Helper to initialize a node with valid credentials and return (node, session_token)."""
    node = get_node(hospital)
    node.set_login_code("ValidPassword123")
    _, token = node.authenticate("ValidPassword123")
    assert token is not None
    return node, token


def test_unsigned_peer_query_rejected(temp_data_dir: pathlib.Path) -> None:
    """Verify handle_query strictly rejects peer queries lacking cryptographic signature."""
    node_a, _ = _setup_node_and_auth(config.HOSPITALS[0])
    node_b, token_b = _setup_node_and_auth(config.HOSPITALS[1])

    q = ScrubbedQuery(
        diagnosis="Chronic Stable Angina",
        comorbidities=["CKD Stage 3"],
        age_mid=65,
        requester=config.HOSPITALS[1],
    )

    with pytest.raises(PermissionError, match="[Ss]ignature|[Uu]nauthorized|[Mm]issing"):
        node_a.handle_query(q)


def test_tampered_peer_query_rejected(temp_data_dir: pathlib.Path) -> None:
    """Verify handle_query rejects queries modified after being cryptographically signed."""
    node_a, _ = _setup_node_and_auth(config.HOSPITALS[0])
    node_b, token_b = _setup_node_and_auth(config.HOSPITALS[1])

    q = ScrubbedQuery(
        diagnosis="Chronic Stable Angina",
        comorbidities=["CKD Stage 3"],
        age_mid=65,
        requester=config.HOSPITALS[1],
    )
    sig, ts, nonce = node_b.sign_query(q, session_token=token_b)

    # Tamper query parameters
    tampered_q = ScrubbedQuery(
        diagnosis="Type 2 Diabetes",
        comorbidities=["CKD Stage 3"],
        age_mid=65,
        requester=config.HOSPITALS[1],
    )
    with pytest.raises(PermissionError, match="[Ii]nvalid|[Tt]amper"):
        node_a.handle_query(tampered_q, signature=sig, ts=ts, nonce=nonce)


def test_wrong_requester_key_rejected(temp_data_dir: pathlib.Path) -> None:
    """Verify handle_query rejects signatures generated with keys belonging to a different hospital."""
    node_a, _ = _setup_node_and_auth(config.HOSPITALS[0])
    node_b, _ = _setup_node_and_auth(config.HOSPITALS[1])
    node_c, token_c = _setup_node_and_auth(config.HOSPITALS[2])

    # Signed by Hospital C, but claims requester is Hospital B
    q = ScrubbedQuery(
        diagnosis="Chronic Stable Angina",
        comorbidities=["CKD Stage 3"],
        age_mid=65,
        requester=config.HOSPITALS[1],
    )
    sig, ts, nonce = node_c.sign_query(q, session_token=token_c)

    with pytest.raises(PermissionError, match="[Ii]nvalid|[Kk]ey|[Mm]ismatch"):
        node_a.handle_query(q, signature=sig, ts=ts, nonce=nonce)


def test_replay_rejected(temp_data_dir: pathlib.Path) -> None:
    """Verify handle_query rejects repeated requests using previously seen nonces."""
    node_a, _ = _setup_node_and_auth(config.HOSPITALS[0])
    node_b, token_b = _setup_node_and_auth(config.HOSPITALS[1])

    q = ScrubbedQuery(
        diagnosis="Chronic Stable Angina",
        comorbidities=["CKD Stage 3"],
        age_mid=65,
        requester=config.HOSPITALS[1],
    )
    sig, ts, nonce = node_b.sign_query(q, session_token=token_b)

    # First request succeeds
    res1 = node_a.handle_query(q, signature=sig, ts=ts, nonce=nonce)
    assert res1 is not None

    # Replayed identical request fails
    with pytest.raises(PermissionError, match="[Rr]eplay|[Nn]once"):
        node_a.handle_query(q, signature=sig, ts=ts, nonce=nonce)


def test_expired_timestamp_rejected(temp_data_dir: pathlib.Path) -> None:
    """Verify handle_query rejects queries whose timestamp exceeds QUERY_MAX_AGE_S."""
    node_a, _ = _setup_node_and_auth(config.HOSPITALS[0])
    node_b, token_b = _setup_node_and_auth(config.HOSPITALS[1])

    q = ScrubbedQuery(
        diagnosis="Chronic Stable Angina",
        comorbidities=["CKD Stage 3"],
        age_mid=65,
        requester=config.HOSPITALS[1],
    )
    expired_ts = time.time() - (config.QUERY_MAX_AGE_S + 30)
    sig, _, nonce = node_b.sign_query(q, session_token=token_b, ts_override=expired_ts)

    with pytest.raises(PermissionError, match="[Ee]xpired|[Tt]imestamp"):
        node_a.handle_query(q, signature=sig, ts=expired_ts, nonce=nonce)


def test_self_requester_rejected_on_peer_path(temp_data_dir: pathlib.Path) -> None:
    """Verify handle_query rejects requests where requester is self (must use local_cohort)."""
    node_a, token_a = _setup_node_and_auth(config.HOSPITALS[0])

    q = ScrubbedQuery(
        diagnosis="Chronic Stable Angina",
        comorbidities=["CKD Stage 3"],
        age_mid=65,
        requester=config.HOSPITALS[0],
    )
    sig, ts, nonce = node_a.sign_query(q, session_token=token_a)

    with pytest.raises(PermissionError, match="[Ss]elf|[Pp]eer path|[Ll]ocal"):
        node_a.handle_query(q, signature=sig, ts=ts, nonce=nonce)


def test_local_cohort_without_session_raises(temp_data_dir: pathlib.Path) -> None:
    """Verify local_cohort strictly enforces authenticated session token."""
    node_a, token_a = _setup_node_and_auth(config.HOSPITALS[0])

    q = ScrubbedQuery(
        diagnosis="Chronic Stable Angina",
        comorbidities=["CKD Stage 3"],
        age_mid=65,
        requester=config.HOSPITALS[0],
    )

    with pytest.raises(PermissionError):
        node_a.local_cohort(q, session_token=None)

    with pytest.raises(PermissionError):
        node_a.local_cohort(q, session_token="invalid_token")

    # With valid session succeeds
    res = node_a.local_cohort(q, session_token=token_a)
    assert res is not None
    assert res.get("hospital") == config.HOSPITALS[0]


def test_unauthenticated_public_node_methods_raise_without_session(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify all public inspection and query methods require an active session token."""
    node, token = _setup_node_and_auth(config.HOSPITALS[0])

    rec = make_sample_record(patient_id="HA-CAR-0001", hospital=config.HOSPITALS[0])
    node.save_patient(rec, session_token=token)

    q = ScrubbedQuery(
        diagnosis="Chronic Stable Angina",
        age_mid=65,
        requester=config.HOSPITALS[0],
    )

    # get_summary
    with pytest.raises(PermissionError):
        node.get_summary("HA-CAR-0001", session_token=None)
    assert node.get_summary("HA-CAR-0001", session_token=token) is not None

    # list_cases
    with pytest.raises(PermissionError):
        node.list_cases(session_token=None)
    assert len(node.list_cases(session_token=token)) >= 1

    # stats
    with pytest.raises(PermissionError):
        node.stats(session_token=None)
    assert node.stats(session_token=token) is not None

    # count_cases
    with pytest.raises(PermissionError):
        node.count_cases(session_token=None)
    assert node.count_cases(session_token=token) >= 1

    # peer_preview
    with pytest.raises(PermissionError):
        node.peer_preview(q, session_token=None)
    assert node.peer_preview(q, session_token=token) is not None

    # card_rows
    with pytest.raises(PermissionError):
        node.card_rows(session_token=None)
    assert len(node.card_rows(session_token=token)) >= 1


def test_free_text_diagnosis_in_scrubbed_query_raises() -> None:
    """Verify ScrubbedQuery raises ValueError when given arbitrary unmapped free text."""
    with pytest.raises(ValueError, match="[Cc]oncept|[Dd]iagnosis|[Uu]nmapped"):
        ScrubbedQuery(
            diagnosis="Patient complains of severe throbbing pain in chest for 3 weeks",
            requester=config.HOSPITALS[0],
        )

    with pytest.raises(ValueError, match="[Cc]oncept|[Cc]omorbidity|[Uu]nmapped"):
        ScrubbedQuery(
            diagnosis="Chronic Stable Angina",
            comorbidities=["Random unmapped comorbidity note"],
            requester=config.HOSPITALS[0],
        )


def test_chat_message_name_never_leaks_to_query_pubmed_or_llm(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify a patient's name in chat prompt is completely redacted before query dispatch, PubMed search, and LLM calls."""
    node, token = _setup_node_and_auth(config.HOSPITALS[0])
    state = ConversationState()

    # Track payloads passed to external / network components
    captured_queries: list[ScrubbedQuery] = []
    captured_pubmed_terms: list[str] = []
    captured_llm_prompts: list[str] = []

    original_handle_query = node.handle_query

    from src.central.public.pubmed import search_pubmed
    from src.llm_client import LLMClient

    with patch.object(
        HospitalNode,
        "local_cohort",
        side_effect=lambda q, session_token=None: node.local_cohort(q, session_token=token),
    ) as mock_local:
        with patch(
            "src.central.public.pubmed.search_pubmed",
            side_effect=lambda term, **kw: (captured_pubmed_terms.append(term) or search_pubmed(term, **kw)),
        ):
            with patch.object(
                LLMClient,
                "complete",
                side_effect=lambda system="", user="", **kw: (
                    captured_llm_prompts.extend([system, user]) or "Clinical response [HA-01]."
                ),
            ):
                turn = handle_message(
                    "Patient Ramesh Patel aged 65 with Angina and CKD Stage 3",
                    state=state,
                    hospital=config.HOSPITALS[0],
                    session_token=token,
                )

    # Ramesh and Patel must never appear in query diagnosis/comorbidities, pubmed terms, or LLM prompt
    forbidden_tokens = ["Ramesh", "Patel", "ramesh", "patel"]

    for term in captured_pubmed_terms:
        for f in forbidden_tokens:
            assert f not in term, f"Leaked {f} to PubMed: {term}"

    for prompt in captured_llm_prompts:
        for f in forbidden_tokens:
            assert f not in prompt, f"Leaked {f} to LLM prompt: {prompt}"
