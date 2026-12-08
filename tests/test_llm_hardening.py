"""Tests for C1-C7: LLM integration hardening."""
import os
import re
import pytest
from typing import Any, Optional
from src.central.chat.answer import generate_answer, compose_deterministic_answer, _PROMPT_CACHE
from src.llm_client import LLMClient


@pytest.fixture(autouse=True)
def clear_llm_prompt_cache() -> None:
    """Ensure in-memory prompt cache is fresh before each test."""
    _PROMPT_CACHE.clear()


class CapturedPromptLLM:
    """Fake LLM client that captures prompt and returns canned responses."""
    def __init__(self, response_text: str = "", timeout: bool = False) -> None:
        self.mode = "real"
        self.response_text = response_text
        self.timeout = timeout
        self.calls: list[dict[str, Any]] = []
        self.provider = "fake"
        self.model = "fake-model"

    def complete(
        self,
        system: str,
        user: str,
        max_tokens: int = 120,
        temperature: float = 0.1,
    ) -> str:
        self.calls.append({
            "system": system,
            "user": user,
            "max_tokens": max_tokens,
            "temperature": temperature,
        })
        if self.timeout:
            raise TimeoutError("LLM call timed out after 20s")
        return self.response_text


def test_prompt_capture_no_pii_no_raw_ids_and_uses_opaque_labels() -> None:
    """C1 & C7: Verify LLM receives only concept profile, aggregates, opaque labels (E1, E2), never PII or raw IDs."""
    fake_llm = CapturedPromptLLM(response_text="Cohort evidence shows high recovery [E1].")

    profile = {
        "age_bracket": "60-69",
        "gender": "Male",
        "diagnosis": "Angina",
        "comorbidities": ["Hypertension"],
        "patient_name": "Ramesh Kumar",  # Sensitive PII
        "phone": "+91-9876543210",       # Sensitive PII
        "email": "ramesh@example.com",   # Sensitive PII
        "exact_age": 64,                 # Exact age
    }

    evidence = [
        {
            "tag": "[Local: Hospital A - Cohort #hash123]",
            "source_type": "local_cohort",
            "title": "Hospital A Cohort",
            "payload": {
                "hospital": "Hospital A",
                "matching_cases": 4,
                "local_cases": [
                    {
                        "patient_id": "SMH-CAR-0001",  # Raw ID pattern
                        "primary_diagnosis": "Angina",
                        "status": "Improved",
                        "effective_drugs": "Aspirin 75mg",
                    }
                ],
            },
        },
        {
            "tag": "[PubMed - PMID 12345678]",
            "source_type": "pubmed",
            "title": "Angina Clinical Trial",
            "excerpt": "Aspirin reduces adverse events in angina.",
        },
    ]

    ans, cits = generate_answer(evidence, status="ok", profile=profile, llm=fake_llm)

    assert len(fake_llm.calls) > 0
    prompt_str = fake_llm.calls[0]["user"] + " " + fake_llm.calls[0]["system"]

    # 1. Must NOT contain sensitive PII
    assert "Ramesh" not in prompt_str
    assert "9876543210" not in prompt_str
    assert "ramesh@example.com" not in prompt_str

    # 2. Must NOT contain raw patient ID pattern [A-Z]{3}-[A-Z]{3}-\d{4}
    assert not re.search(r"[A-Z]{3}-[A-Z]{3}-\d{4}", prompt_str), "Found raw patient ID pattern in LLM prompt!"
    assert "SMH-CAR-0001" not in prompt_str

    # 3. Must NOT contain exact age, only bracket
    assert "64" not in prompt_str
    assert "60-69" in prompt_str

    # 4. Must use opaque labels [E1], [E2] in evidence passed to LLM
    assert "E1" in prompt_str
    assert "[Local: Hospital A - Cohort #hash123]" not in prompt_str

    # 5. Output must map [E1] back to real tag
    assert "[Local: Hospital A - Cohort #hash123]" in ans
    assert "[E1]" not in ans


def test_validation_rejects_imperatives_and_unverified_drugs() -> None:
    """C3: Reject output mentioning unevidenced drug, imperatives, or forbidden words."""
    # 1. Unevidenced drug
    fake_drug = CapturedPromptLLM("Patients should take MiracleDrug [E1].")
    evidence = [
        {
            "tag": "[Local: Hospital A - Cohort #hash123]",
            "source_type": "local_cohort",
            "title": "Hospital A Cohort",
            "excerpt": "Aspirin 75mg was used in 4 cases.",
            "payload": {"matching_cases": 4, "hospital": "Hospital A"},
        }
    ]
    ans1, _ = generate_answer(evidence, status="ok", llm=fake_drug)
    assert "MiracleDrug" not in ans1
    assert "What similar patients received" in ans1

    # 2. Imperatives ('should prescribe', 'start', 'recommend', 'initiate')
    fake_imp = CapturedPromptLLM("Physicians should prescribe Aspirin immediately [E1].")
    ans2, _ = generate_answer(evidence, status="ok", llm=fake_imp)
    assert "should prescribe" not in ans2.lower()
    assert "What similar patients received" in ans2

    # 3. Forbidden words ('cure', 'guarantee')
    fake_cure = CapturedPromptLLM("This treatment guarantees a cure [E1].")
    ans3, _ = generate_answer(evidence, status="ok", llm=fake_cure)
    assert "guarantee" not in ans3.lower()
    assert "cure" not in ans3.lower()


def test_timeout_and_failure_handling_fallback_chip() -> None:
    """C4: Timeout falls back to deterministic answer with 'LLM unavailable: deterministic answer' chip."""
    timeout_llm = CapturedPromptLLM(timeout=True)
    evidence = [
        {
            "tag": "[Local: Hospital A - Cohort #hash123]",
            "source_type": "local_cohort",
            "title": "Hospital A Cohort",
            "payload": {"matching_cases": 3, "hospital": "Hospital A"},
        }
    ]
    ans, _ = generate_answer(evidence, status="ok", llm=timeout_llm)
    assert "LLM unavailable: deterministic answer" in ans
    assert "What similar patients received" in ans


def test_debug_log_appends_when_enabled(tmp_path, monkeypatch) -> None:
    """C6: Append prompt/response to data/llm_debug.log when LLM_DEBUG_LOG=1."""
    log_path = tmp_path / "llm_debug.log"
    monkeypatch.setenv("LLM_DEBUG_LOG", "1")
    monkeypatch.setattr("src.central.chat.answer.DEBUG_LOG_PATH", log_path)

    fake_llm = CapturedPromptLLM(response_text="Summary of cohort [E1].")
    evidence = [
        {
            "tag": "[Local: Hospital A - Cohort #hash123]",
            "source_type": "local_cohort",
            "title": "Hospital A Cohort",
            "payload": {"matching_cases": 3, "hospital": "Hospital A"},
        }
    ]
    generate_answer(evidence, status="ok", llm=fake_llm)

    assert log_path.exists()
    content = log_path.read_text(encoding="utf-8")
    assert "Summary of cohort" in content
    # API key must NEVER be in debug log
    assert "sk-" not in content
    assert "AIza" not in content


def test_word_count_exceeded_falls_back_to_deterministic() -> None:
    """C2: If LLM output exceeds 60 words, fall back to deterministic answer."""
    long_reply = " ".join(["Patients with coronary artery disease showed improved clinical outcomes in clinical studies [E1]."] * 10)
    assert len(long_reply.split()) > 60

    fake_llm = CapturedPromptLLM(response_text=long_reply)
    evidence = [
        {
            "tag": "[Local: Hospital A - Cohort #hash123]",
            "source_type": "local_cohort",
            "title": "Hospital A Cohort",
            "payload": {"matching_cases": 3, "hospital": "Hospital A"},
        }
    ]
    ans, _ = generate_answer(evidence, status="ok", llm=fake_llm)
    # Must reject long summary and output deterministic answer
    assert "What similar patients received" in ans
    assert ans.startswith("**Profile:**")


def test_fabricated_number_and_citation_falls_back() -> None:
    """C3 & C7: Fabricated number or unevidenced citation falls back to deterministic answer."""
    fake_num = CapturedPromptLLM("Treatment was successful in 99 cases [E1].")
    evidence = [
        {
            "tag": "[Local: Hospital A - Cohort #hash123]",
            "source_type": "local_cohort",
            "title": "Hospital A Cohort",
            "payload": {"matching_cases": 4, "hospital": "Hospital A"},
        }
    ]
    ans, _ = generate_answer(evidence, status="ok", llm=fake_num)
    assert "99 cases" not in ans
    assert "What similar patients received" in ans

    # Fabricated citation [E99]
    fake_cit = CapturedPromptLLM("Evidence from unlisted study [E99].")
    ans_cit, _ = generate_answer(evidence, status="ok", llm=fake_cit)
    assert "[E99]" not in ans_cit
    assert "What similar patients received" in ans_cit


def test_per_session_prompt_caching() -> None:
    """C5: Identical prompts use in-memory cache without repeating LLM call."""
    fake_llm = CapturedPromptLLM(response_text="Cached clinical summary [E1].")
    evidence = [
        {
            "tag": "[Local: Hospital A - Cohort #hash123]",
            "source_type": "local_cohort",
            "title": "Hospital A Cohort",
            "payload": {"matching_cases": 3, "hospital": "Hospital A"},
        }
    ]
    profile = {"diagnosis": "Angina", "gender": "Male"}

    ans1, _ = generate_answer(evidence, status="ok", profile=profile, llm=fake_llm)
    assert len(fake_llm.calls) == 1

    ans2, _ = generate_answer(evidence, status="ok", profile=profile, llm=fake_llm)
    # No second call to complete()
    assert len(fake_llm.calls) == 1
    assert "Cached clinical summary" in ans2
