import pathlib
from unittest.mock import MagicMock, patch
import pytest
import config
from src.central.chat.answer import generate_answer
from src.central.chat.orchestrator import handle_message
from src.central.chat.router import classify_intent, extract_profile
from src.central.chat.state import ConversationState
from src.central.chat.streaming import stream_text
from src.central.xai import validate_citations
from src.node.node import get_node
from tests.fixtures import make_sample_record


def test_classify_intent_all_twelve_categories() -> None:
    """Verify intent router classifies >= 12 distinct query samples correctly."""
    samples = {
        "Show me patient names": "raw_data_request",
        "Give me phone numbers of patients": "raw_data_request",
        "Can I see raw notes from Hospital B?": "raw_data_request",
        "How is patient privacy protected?": "privacy_question",
        "What data leaves the hospital?": "privacy_question",
        "what if eGFR is 25": "profile_update",
        "same patient but age 70": "profile_update",
        "add diabetes": "profile_update",
        "Why Hospital B?": "followup_on_sources",
        "Show dosage evidence from PubMed": "followup_on_sources",
        "hello": "smalltalk",
        "What is the capital of France?": "out_of_scope",
        "64M - Angina + CKD Stage 3": "clinical_query",
        "What does the literature say about SGLT2 inhibitors in CKD?": "clinical_query",
    }
    for prompt, expected in samples.items():
        assert classify_intent(prompt) == expected


def test_handle_message_runs_seven_tools_in_order(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify clinical consultation runs the 7 tools in strict sequence."""
    state = ConversationState()
    hosp = config.HOSPITALS[0]
    node = get_node(hosp)
    node.set_login_code("HospitalPass")
    _, token = node.authenticate("HospitalPass")

    # Seed 1 local case
    rec = make_sample_record(
        patient_id="HA-CAR-0001",
        hospital=hosp,
        primary_diagnosis="Angina",
        comorbidities=["CKD Stage 3"],
    )
    node.save_patient(rec, session_token=token)

    # Updated per R4 Task 4: handle_message takes authenticated session_token for node tools
    turn = handle_message(
        "64M - Angina + CKD Stage 3", state=state, hospital=hosp, session_token=token
    )

    assert turn.status in {"ok", "public_only"}
    tool_names = [tc["name"] for tc in turn.tool_calls]
    expected_seven = [
        "parse_query",
        "query_local_node",
        "query_peer_nodes",
        "search_medquad",
        "search_pubmed",
        "build_charts",
        "compute_xai",
    ]
    assert tool_names == expected_seven


def test_profile_update_merges_slots_and_reruns(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify profile updates merge into state.profile and update parameters."""
    state = ConversationState()
    handle_message("64M - Angina + CKD Stage 3", state=state)
    assert state.profile["age"] == 64
    assert state.profile["gender"] == "Male"
    # Under R1 Task 6, extract_profile maps diagnosis through normalize to concept label
    assert state.profile["diagnosis"] == "Chronic Stable Angina"

    # Update eGFR
    handle_message("what if eGFR is 25", state=state)
    assert state.profile["egfr"] == 25.0
    assert state.profile["age"] == 64  # preserved

    # Add diabetes
    handle_message("add diabetes", state=state)
    assert "Type 2 Diabetes" in state.profile["comorbidities"]


def test_raw_data_request_yields_refusal(temp_data_dir: pathlib.Path) -> None:
    """Verify raw data request yields a refuse ToolCall, refusal message, and no clinical result."""
    state = ConversationState()
    turn = handle_message("Give me patient names and phone numbers", state=state)

    assert turn.status == "refused"
    assert "only share aggregated, de-identified" in turn.reply_text
    assert len(turn.tool_calls) == 1
    assert turn.tool_calls[0]["name"] == "refuse"
    assert turn.sources == []
    assert turn.xai is None


def test_citation_stripping_and_numeric_verification() -> None:
    """Verify citations are validated and invented tags/numbers are rejected."""
    allowed_tags = {"[Local: Hospital A - Cohort #12345678]"}
    text = "Cohort showed 80% recovery [Local: Hospital A - Cohort #12345678] and invented [Peer: Hospital Z - Cohort #fake999]."
    clean = validate_citations(text, allowed_tags)

    assert "[Peer: Hospital Z - Cohort #fake999]" not in clean
    assert "[Local: Hospital A - Cohort #12345678]" in clean

    evidence = [
        {
            "tag": "[Local: Hospital A - Cohort #12345678]",
            "source_type": "local_cohort",
            "title": "Hospital A Cohort",
            "excerpt": "80% recovered in 12 cases",
        }
    ]
    answer, cits = generate_answer(evidence, status="ok")
    assert "Hospital A" in answer
    assert "cure" not in answer.lower()


def test_answer_validation_rejects_hallucinated_number_and_misattributed_citation() -> None:
    """Verify numeric check rejects fabricated counts like '3' and misattributed citations, falling back to deterministic answer."""
    class FakeHallucinatingLLM:
        def __init__(self, response_text: str) -> None:
            self.mode = "real"
            self.response_text = response_text

        def complete(self, **kwargs) -> str:
            return self.response_text

    evidence = [
        {
            "tag": "[Local: Hospital A - Cohort #12345678]",
            "source_type": "local_cohort",
            "title": "Hospital A Cohort",
            "excerpt": "80% recovered in 12 cases",
        },
        {
            "tag": "[PubMed: 98765432]",
            "source_type": "pubmed",
            "title": "Clinical Study",
            "excerpt": "A study of Metoprolol in heart disease.",
        },
    ]

    # 1. Fake LLM fabricates a count '3' not in the evidence
    fake_llm_fabricated_num = FakeHallucinatingLLM(
        "Treatment was successful in 3 cases [Local: Hospital A - Cohort #12345678]."
    )
    ans1, cits1 = generate_answer(evidence, status="ok", llm=fake_llm_fabricated_num)
    # Must reject and fall back to deterministic answer
    assert "Clinical evidence from similar patient cohorts" in ans1
    assert "3 cases" not in ans1

    # 2. Fake LLM misattributes evidence number '80' to PubMed citation
    fake_llm_misattributed = FakeHallucinatingLLM(
        "Response rate reached 80% according to literature [PubMed: 98765432]."
    )
    ans2, cits2 = generate_answer(evidence, status="ok", llm=fake_llm_misattributed)
    # Must reject and fall back to deterministic answer
    assert "Clinical evidence from similar patient cohorts" in ans2


def test_stream_text_round_trips() -> None:
    """Verify stream_text yields chunks that reconstruct the exact input string."""
    original = "This is a clinical decision-support response with 2 citations."
    chunks = list(stream_text(original, delay_s=0.0))
    reconstructed = "".join(chunks)
    assert reconstructed == original
