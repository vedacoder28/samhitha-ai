import json
import logging
from typing import Any, Optional
import config

logger = logging.getLogger(__name__)


class LLMClient:
    """Unified wrapper client for OpenAI, Google Gemini, Ollama, and Mock LLMs."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        force_mock: Optional[bool] = None,
    ) -> None:
        """Initialize LLM client in real or mock mode across supported providers."""
        self.force_mock: bool = bool(
            force_mock
            if force_mock is not None
            else (config.FORCE_MOCK == "1")
        )
        self.base_url: Optional[str] = (
            base_url if base_url is not None else (config.OPENAI_BASE_URL or None)
        )

        # Provider determination
        if provider:
            self.provider = provider.lower().strip()
        elif self.base_url and "11434" in self.base_url:
            self.provider = "ollama"
        elif api_key and (api_key.startswith("AIza") or "gemini" in (model or "").lower()):
            self.provider = "gemini"
        elif api_key:
            self.provider = "openai"
        else:
            self.provider = config.LLM_PROVIDER

        # API key determination
        if api_key is not None:
            self.api_key = api_key.strip()
        elif self.provider == "gemini":
            self.api_key = config.GEMINI_API_KEY
        elif self.provider == "ollama":
            self.api_key = "ollama"
        else:
            self.api_key = config.OPENAI_API_KEY

        # Model determination
        if model:
            self.model = model.strip()
        elif self.provider == "gemini":
            self.model = config.LLM_MODEL if "gemini" in config.LLM_MODEL else "gemini-1.5-flash"
        elif self.provider == "ollama":
            self.model = config.LLM_MODEL if config.LLM_MODEL != "gpt-4o-mini" else "llama3.2"
        else:
            self.model = config.LLM_MODEL

        # Mode determination
        if self.force_mock:
            self.mode = "mock"
        elif self.provider == "ollama":
            self.mode = "real"
        elif not self.api_key:
            self.mode = "mock"
        else:
            self.mode = "real"

        self._openai_client = None

    def _get_openai_client(self) -> Any:
        if self._openai_client is None:
            try:
                from openai import OpenAI
                self._openai_client = OpenAI(
                    api_key=self.api_key or "mock",
                    base_url=self.base_url,
                )
            except Exception as exc:
                logger.warning("Failed to initialize OpenAI client: %s", exc)
                return None
        return self._openai_client

    def complete(
        self,
        system: str,
        user: str,
        max_tokens: int = 300,
        temperature: float = 0.1,
    ) -> str:
        """Generate LLM completion or return empty string for deterministic template fallback."""
        if self.mode == "mock":
            return ""

        if self.provider in ("openai", "ollama"):
            return self._complete_openai(system, user, max_tokens, temperature)
        elif self.provider == "gemini":
            return self._complete_gemini(system, user, max_tokens, temperature)
        else:
            return ""

    def _complete_openai(
        self,
        system: str,
        user: str,
        max_tokens: int,
        temperature: float,
    ) -> str:
        client = self._get_openai_client()
        if not client:
            self.last_error = "OpenAI client not initialized (check API key)."
            return ""
        self.last_error = ""
        try:
            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": user})

            response = client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
            )
            choice = response.choices[0] if response.choices else None
            return choice.message.content.strip() if choice and choice.message.content else ""
        except Exception as exc:
            self.last_error = str(exc)
            logger.warning("OpenAI completion request failed: %s", exc)
            return ""

    def _complete_gemini(
        self,
        system: str,
        user: str,
        max_tokens: int,
        temperature: float,
    ) -> str:
        if not self.api_key:
            self.last_error = "Missing Gemini API key."
            return ""
        self.last_error = ""
        try:
            import time
            import requests

            models_to_try = [self.model]
            if self.model != "gemini-3.5-flash-lite":
                models_to_try.append("gemini-3.5-flash-lite")

            payload: dict[str, Any] = {
                "contents": [
                    {
                        "role": "user",
                        "parts": [{"text": user}],
                    }
                ],
                "generationConfig": {
                    "temperature": temperature,
                    "maxOutputTokens": max_tokens,
                },
            }
            if system:
                payload["system_instruction"] = {
                    "parts": [{"text": system}]
                }

            headers = {"Content-Type": "application/json"}
            for idx, m_name in enumerate(models_to_try):
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/{m_name}:generateContent"
                    f"?key={self.api_key}"
                )
                resp = requests.post(url, headers=headers, json=payload, timeout=60)
                if resp.status_code == 200:
                    data = resp.json()
                    candidates = data.get("candidates", [])
                    if candidates:
                        parts = candidates[0].get("content", {}).get("parts", [])
                        if parts:
                            return parts[0].get("text", "").strip()
                msg = resp.text[:200]
                try:
                    err_obj = resp.json().get("error", {})
                    if err_obj.get("message"):
                        msg = err_obj["message"]
                except Exception:
                    pass
                self.last_error = f"HTTP {resp.status_code}: {msg}"
                logger.warning(
                    "Gemini API (%s) returned status %d: %s",
                    m_name,
                    resp.status_code,
                    msg,
                )
                if resp.status_code in (404, 429, 503) and idx < len(models_to_try) - 1:
                    time.sleep(1.0)
                    continue
                return ""
        except Exception as exc:
            self.last_error = str(exc)
            logger.warning("Gemini completion request failed: %s", exc)
            return ""
        return ""

    def test_connection(self) -> tuple[bool, str]:
        """Verify API credentials and connectivity with a short test prompt."""
        if self.mode == "mock":
            return True, "Mock LLM active (deterministic fallback enabled)"

        test_prompt = "Clinical check. Return the single word 'VERIFIED'."
        try:
            result = self.complete(
                system="You are a clinical verification tool.",
                user=test_prompt,
                max_tokens=32,
                temperature=0.0,
            )
            if result:
                return True, f"Connected to {self.provider.upper()} ({self.model})"
            detail = getattr(self, "last_error", "")
            if detail:
                return False, f"{self.provider.upper()} error: {detail}"
            return False, f"LLM returned empty completion. Check {self.provider.upper()} credentials."
        except Exception as exc:
            return False, f"Connection failed: {exc}"


def get_llm_client(
    api_key: Optional[str] = None,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    force_mock: Optional[bool] = None,
) -> LLMClient:
    """Factory helper returning a configured LLMClient instance."""
    return LLMClient(
        api_key=api_key,
        provider=provider,
        model=model,
        base_url=base_url,
        force_mock=force_mock,
    )
