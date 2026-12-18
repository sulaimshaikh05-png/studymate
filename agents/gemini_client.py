"""Google Gemini provider settings and LLM wrapper.

StudyMate talks to Gemini through its OpenAI-compatible endpoint
(``https://generativelanguage.googleapis.com/v1beta/openai``) using the same
``ChatOpenAI`` client as Ollama and OpenRouter, so no extra dependency is
needed. Values are read from ``.env`` fresh on every load so changes saved on
the OpenClaw / Providers page apply without restarting Streamlit.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from agents.openclaw_client import _number, read_setting

logger = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GEMINI_FALLBACKS = "gemini-3.1-flash-lite,gemini-3-flash-preview,gemini-flash-lite-latest"

GEMINI_DEFAULTS = {
    "GEMINI_API_KEY": "",
    "GEMINI_MODEL": DEFAULT_GEMINI_MODEL,
    "GEMINI_FALLBACK_MODELS": DEFAULT_GEMINI_FALLBACKS,
    "GEMINI_BASE_URL": "https://generativelanguage.googleapis.com/v1beta/openai",
    "GEMINI_TIMEOUT_SECONDS": "45",
}


@dataclass
class GeminiSettings:
    api_key: str = ""
    model: str = DEFAULT_GEMINI_MODEL
    fallback_models: str = DEFAULT_GEMINI_FALLBACKS
    base_url: str = GEMINI_DEFAULTS["GEMINI_BASE_URL"]
    timeout: int = 90

    @classmethod
    def load(cls) -> "GeminiSettings":
        return cls(
            api_key=read_setting("GEMINI_API_KEY", ""),
            model=read_setting("GEMINI_MODEL", DEFAULT_GEMINI_MODEL) or DEFAULT_GEMINI_MODEL,
            fallback_models=read_setting("GEMINI_FALLBACK_MODELS", DEFAULT_GEMINI_FALLBACKS),
            base_url=(
                read_setting("GEMINI_BASE_URL", GEMINI_DEFAULTS["GEMINI_BASE_URL"])
                or GEMINI_DEFAULTS["GEMINI_BASE_URL"]
            ).rstrip("/"),
            timeout=_number(
                read_setting("GEMINI_TIMEOUT_SECONDS", GEMINI_DEFAULTS["GEMINI_TIMEOUT_SECONDS"]),
                90,
                10,
            ),
        )

    @property
    def available(self) -> bool:
        return bool(self.api_key and self.model and self.base_url)

    def model_chain(self) -> list[str]:
        """Primary model first, then configured fallbacks (deduplicated)."""
        chain: list[str] = []
        for item in [self.model] + str(self.fallback_models or "").split(","):
            name = item.strip()
            if name and name not in chain:
                chain.append(name)
        return chain


class GeminiLLM:
    """``invoke`` / ``stream`` interface over ChatOpenAI with model fallback.

    Google occasionally returns 503 (model overloaded) or retires a model for
    new API keys (404). Before giving up on Gemini entirely, the same request
    is retried on the next model in ``GEMINI_FALLBACK_MODELS``.
    """

    def __init__(self, settings: GeminiSettings):
        self.settings = settings
        self.models = settings.model_chain()

    def _build(self, model: str):
        from langchain_openai import ChatOpenAI
        from config import LLM_TEMPERATURE

        return ChatOpenAI(
            api_key=self.settings.api_key,
            base_url=self.settings.base_url,
            model=model,
            temperature=LLM_TEMPERATURE,
            timeout=self.settings.timeout,
            max_retries=0,
        )

    def invoke(self, prompt):
        last_error: Exception | None = None
        for model in self.models:
            try:
                return self._build(model).invoke(prompt)
            except Exception as error:  # try the next Gemini model
                last_error = error
                logger.warning("Gemini model %s failed: %s", model, error)
        assert last_error is not None
        raise last_error

    def stream(self, prompt):
        last_error: Exception | None = None
        for model in self.models:
            started = False
            try:
                for chunk in self._build(model).stream(prompt):
                    started = True
                    yield chunk
                return
            except Exception as error:
                last_error = error
                logger.warning("Gemini model %s stream failed: %s", model, error)
                if started:
                    raise
        assert last_error is not None
        raise last_error


def mask_secret(value: str, keep: int = 4) -> str:
    """Return a display-safe hint such as ``********abcd`` (never the full secret)."""
    value = (value or "").strip()
    if not value:
        return ""
    if len(value) <= keep * 2:
        return "*" * len(value)
    return f"{'*' * 8}{value[-keep:]}"
