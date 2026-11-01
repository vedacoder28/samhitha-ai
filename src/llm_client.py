import logging
from typing import Optional
import config

logger = logging.getLogger(__name__)


class LLMClient:
    """Wrapper client for optional OpenAI LLM completion with mock fallback."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = config.LLM_MODEL,
        force_mock: Optional[bool] = None,
    ) -> None:
        """Initialize LLM client in real or mock mode."""
        self.model: str = model
        resolved_key = (
            api_key if api_key is not None else config.OPENAI_API_KEY
        )
        resolved_mock = (
            force_mock
            if force_mock is not None
            else (config.USE_MOCK_LLM or not resolved_key)
        )

        self._client = None
        if resolved_mock:
            self.mode: str = "mock"
        else:
            try:
                from openai import OpenAI

                self._client = OpenAI(api_key=resolved_key)
                self.mode = "real"
            except Exception as exc:
                logger.warning(
                    "Failed to initialize OpenAI client: %s; falling back to mock mode",
                    exc,
                )
                self.mode = "mock"

    def complete(
        self,
        system: str,
        user: str,
        max_tokens: int = 300,
        temperature: float = 0.1,
    ) -> str:
        """Generate LLM completion or return empty string for deterministic template fallback."""
        if self.mode == "mock" or not self._client:
            return ""

        try:
            response = self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                max_tokens=max_tokens,
                temperature=temperature,
            )
            choice = response.choices[0] if response.choices else None
            return choice.message.content.strip() if choice and choice.message.content else ""
        except Exception as exc:
            logger.warning("LLM completion request failed: %s", exc)
            return ""
