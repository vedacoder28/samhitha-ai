import unittest
from unittest.mock import MagicMock, patch
import pytest
from src.llm_client import LLMClient, get_llm_client


def test_llm_client_mock_default_when_no_keys() -> None:
    """Verify LLM client initializes in mock mode when no API keys are provided."""
    client = LLMClient(api_key="", force_mock=True)
    assert client.mode == "mock"
    assert client.complete(system="System", user="User") == ""
    ok, msg = client.test_connection()
    assert ok is True
    assert "Mock LLM active" in msg


def test_llm_client_gemini_provider_auto_detect() -> None:
    """Verify provider auto-detects gemini from Google AI Studio key prefix or model name."""
    client = LLMClient(api_key="AIzaSyDummyKey12345", model="gemini-1.5-flash")
    assert client.provider == "gemini"
    assert client.mode == "real"
    assert client.model == "gemini-1.5-flash"


def test_llm_client_openai_provider_initialization() -> None:
    """Verify provider initializes openai with API key and model."""
    client = LLMClient(api_key="sk-dummykey12345", provider="openai", model="gpt-4o-mini")
    assert client.provider == "openai"
    assert client.mode == "real"
    assert client.model == "gpt-4o-mini"


def test_llm_client_ollama_provider_local() -> None:
    """Verify Ollama provider configures base URL and real mode."""
    client = LLMClient(
        provider="ollama",
        base_url="http://localhost:11434/v1",
        model="llama3.2",
    )
    assert client.provider == "ollama"
    assert client.mode == "real"
    assert client.base_url == "http://localhost:11434/v1"
    assert client.model == "llama3.2"


def test_gemini_completion_mock_http() -> None:
    """Verify Gemini API request payload structure and response parsing."""
    client = LLMClient(
        api_key="AIzaSyDummyKey12345",
        provider="gemini",
        model="gemini-1.5-flash",
    )

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "candidates": [
            {
                "content": {
                    "parts": [{"text": "Clinical guidance response [Local: HA-01]."}]
                }
            }
        ]
    }

    with patch("requests.post", return_value=mock_resp) as mock_post:
        res = client.complete(system="Clinical System", user="Patient 64M Angina")
        assert res == "Clinical guidance response [Local: HA-01]."
        assert mock_post.called
        call_kwargs = mock_post.call_args[1]
        assert "json" in call_kwargs
        payload = call_kwargs["json"]
        assert "contents" in payload
        assert "system_instruction" in payload


def test_openai_completion_mock_call() -> None:
    """Verify OpenAI completion dispatch and choice parsing."""
    client = LLMClient(
        api_key="sk-dummy12345",
        provider="openai",
        model="gpt-4o-mini",
    )

    mock_choice = MagicMock()
    mock_choice.message.content = "Synthesized response [Peer: HB-01]."
    mock_openai_resp = MagicMock()
    mock_openai_resp.choices = [mock_choice]

    mock_openai_instance = MagicMock()
    mock_openai_instance.chat.completions.create.return_value = mock_openai_resp

    with patch.object(client, "_get_openai_client", return_value=mock_openai_instance):
        res = client.complete(system="System Prompt", user="User Question")
        assert res == "Synthesized response [Peer: HB-01]."
