import logging

from config import (
    GROQ_API_KEY,
    OPENROUTER_API_KEY,
    GROQ_MODEL,
    OPENROUTER_MODEL,
    LLM_TEMPERATURE,
    LLM_TIMEOUT_SECONDS,
    QUIZ_MAX_RETRIES,
)

from utils.json_utils import extract_json
from agents.gemini_client import GeminiLLM, GeminiSettings
from agents.openclaw_client import (
    OpenClawClient,
    OpenClawError,
    OpenClawLLM,
    OpenClawSettings,
    OllamaSettings,
    openclaw_available,
)

logger = logging.getLogger(__name__)

PROVIDER_NAMES = {
    "gemini": "Google Gemini",
    "openclaw": "OpenClaw",
    "ollama": "Ollama (local)",
    "groq": "Groq",
    "openrouter": "OpenRouter",
}

ALL_PROVIDERS = ("gemini", "openclaw", "ollama", "groq", "openrouter")


class AIProviderError(Exception):
    """Raised when every available provider failed."""


def friendly_error(error: Exception) -> str:
    """Translate raw provider exceptions into messages a student can act on."""
    text = str(error).lower()

    if isinstance(error, AIProviderError) and error.args:
        return str(error.args[0])

    if isinstance(error, OpenClawError):
        return str(error)

    if "api_key_invalid" in text or "api key not valid" in text or "invalid_api_key" in text:
        return (
            "The AI provider rejected the API key. Check GEMINI_API_KEY (or your other "
            "provider keys) in .env and make sure the key is copied completely."
        )

    if "api key" in text and "not found" in text:
        return (
            "No AI API key was found. Add GEMINI_API_KEY / GROQ_API_KEY / "
            "OPENROUTER_API_KEY to your .env file (or Streamlit secrets)."
        )

    if "429" in text or "rate limit" in text or "rate_limit" in text or "quota" in text:
        return (
            "The AI provider is rate limited right now. "
            "Please wait a minute and try again."
        )

    if "401" in text or "invalid api key" in text or "unauthorized" in text or "403" in text:
        return "The AI provider rejected the API key. Please check your keys."

    if (
        "413" in text
        or "too large" in text
        or "context length" in text
        or "maximum context" in text
    ):
        return (
            "The document section is too large for the AI model. "
            "Try a smaller document."
        )

    if "timeout" in text or "timed out" in text:
        return "The AI provider took too long to respond. Please try again."

    if (
        "connection refused" in text
        or "failed to establish" in text
        or "max retries exceeded" in text
        or "connection error" in text
    ):
        return (
            "Could not reach the AI provider. Check your internet connection or "
            "your OpenClaw / Ollama server and try again."
        )

    return "Something went wrong while contacting the AI provider. Please try again."


def _streamlit_session_id():
    """Current StudyMate browser session id, if running inside Streamlit."""
    try:
        from utils.session import get_session_id

        return get_session_id()
    except Exception:
        return None


class AIProvider:
    """Routes StudyMate AI tasks to Gemini, OpenClaw, Ollama, Groq or OpenRouter.

    Order of preference for ``auto`` routing:

    1. Gemini    (fast cloud model, if GEMINI_API_KEY is configured)
    2. OpenClaw  (the local agent gateway)
    3. Ollama    (direct local fallback when OpenClaw is unavailable)
    4. Groq / OpenRouter (cloud, task-preferred, if an API key is configured)

    Pick a specific provider (``STUDYMATE_PROVIDER``) to try it first instead;
    every other available provider remains as a fallback.
    """

    TASK_PROVIDER_MAP = {
        "summary": "groq",
        "quiz": "groq",
        "question_answering": "openrouter",
        "reflection": "openrouter",
    }

    def __init__(self):

        self.groq_api_key = GROQ_API_KEY
        self.openrouter_api_key = OPENROUTER_API_KEY

        self.groq_model = GROQ_MODEL
        self.openrouter_model = OPENROUTER_MODEL

        # Read fresh from .env on every construction so changes made on the
        # OpenClaw page apply without restarting Streamlit.
        self.gemini_settings = GeminiSettings.load()
        self.openclaw_settings = OpenClawSettings.load()
        self.ollama_settings = OllamaSettings.load()

        self._session_id = None

    # ------------------------------------------------------
    # Client factories
    # ------------------------------------------------------
    def _gemini(self, task=None):

        if not self.gemini_settings.available:
            raise ValueError(
                "Gemini API key not found. Add GEMINI_API_KEY to .env."
            )

        # Gemini's OpenAI-compatible endpoint: https://ai.google.dev/gemini-api/docs/openai
        # GeminiLLM retries on the next fallback model if a model is overloaded
        # or retired for new API keys.
        return GeminiLLM(self.gemini_settings)

    def _groq(self):

        if not self.groq_api_key:
            raise ValueError("Groq API Key not found.")

        from langchain_groq import ChatGroq

        return ChatGroq(
            groq_api_key=self.groq_api_key,
            model_name=self.groq_model,
            temperature=LLM_TEMPERATURE,
            timeout=LLM_TIMEOUT_SECONDS,
            max_retries=1,
        )

    def _openrouter(self):

        if not self.openrouter_api_key:
            raise ValueError("OpenRouter API Key not found.")

        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            api_key=self.openrouter_api_key,
            base_url="https://openrouter.ai/api/v1",
            model=self.openrouter_model,
            temperature=LLM_TEMPERATURE,
            timeout=LLM_TIMEOUT_SECONDS,
            max_retries=1,
        )

    def _ollama(self):

        if not self.ollama_settings.enabled or not self.ollama_settings.base_url:
            raise ValueError("Ollama is not enabled.")

        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            api_key="ollama",  # Ollama ignores the value but needs a non-empty key
            base_url=self.ollama_settings.base_url,
            model=self.ollama_settings.model,
            temperature=LLM_TEMPERATURE,
            timeout=self.ollama_settings.timeout,
            max_retries=1,
        )

    def _session_key(self, task=None):
        if not self._session_id:
            self._session_id = _streamlit_session_id() or "local"
        safe_task = "".join(c if c.isalnum() else "-" for c in str(task or "chat"))[:24]
        return f"studymate-{self._session_id}-{safe_task}"[:120]

    def _openclaw(self, task=None):
        client = OpenClawClient(self.openclaw_settings)
        return OpenClawLLM(client, session_key=self._session_key(task))

    def _build(self, provider, task=None):
        if provider == "gemini":
            return self._gemini(task)
        if provider == "openclaw":
            return self._openclaw(task)
        if provider == "ollama":
            return self._ollama()
        if provider == "groq":
            return self._groq()
        if provider == "openrouter":
            return self._openrouter()
        raise ValueError(f"Unknown provider: {provider}")

    def _has_key(self, provider):
        if provider == "gemini":
            return bool(self.gemini_settings.available)
        if provider == "groq":
            return bool(self.groq_api_key)
        if provider == "openrouter":
            return bool(self.openrouter_api_key)
        if provider == "openclaw":
            settings = self.openclaw_settings
            return bool(settings.enabled and openclaw_available(settings))
        if provider == "ollama":
            settings = self.ollama_settings
            return bool(settings.enabled and settings.base_url)
        return False

    # ------------------------------------------------------
    # Routing
    # ------------------------------------------------------
    def provider_order(self, provider="auto", task=None):
        """
        Providers to try, in order.

        * "gemini" / "openclaw" / "ollama" / "groq" / "openrouter": that
          provider first, then the remaining providers as fallbacks.
        * "auto": Gemini first (fast cloud, when a key is configured), then
          OpenClaw, then Ollama, then the task's preferred cloud provider.
        Only providers that are currently usable are returned.
        """
        provider = (provider or "auto").lower()

        if provider not in ("auto",) + ALL_PROVIDERS:
            raise ValueError(
                "Provider must be: auto, gemini, openclaw, ollama, groq or openrouter."
            )

        if provider == "auto":
            order = []
            for name in ("gemini", "openclaw", "ollama"):
                if self._has_key(name):
                    order.append(name)

            cloud_preferred = self.TASK_PROVIDER_MAP.get(task, "groq")
            for cloud in (cloud_preferred, "groq", "openrouter"):
                if cloud not in order:
                    order.append(cloud)

            return [c for c in order if self._has_key(c)]

        order = [provider] + [c for c in ALL_PROVIDERS if c != provider]
        return [c for c in order if self._has_key(c)]

    def get_llm(self, provider="auto", task=None):
        """Return the first usable LLM (routing is task based for 'auto')."""

        order = self.provider_order(provider, task)

        for candidate in order:
            try:
                return self._build(candidate, task=task)
            except Exception as error:
                logger.warning("%s unavailable: %s", candidate, error)

        raise AIProviderError(
            "No AI provider is available. Start OpenClaw (or Ollama), or add "
            "Groq / OpenRouter API keys, then try again."
        )

    # ------------------------------------------------------
    # Calls with runtime fallback
    # ------------------------------------------------------
    def invoke(self, prompt, provider="auto", task=None) -> str:
        """
        Call an LLM and return the reply text.

        If the preferred provider fails at call time (rate limit, timeout,
        outage), the other configured providers are tried automatically.
        """
        order = self.provider_order(provider, task)

        if not order:
            raise AIProviderError(
                "No AI provider is available. Add GEMINI_API_KEY (or Groq / "
                "OpenRouter keys) to .env, or start OpenClaw / Ollama, then try again."
            )

        last_error = None

        for candidate in order:
            try:
                response = self._build(candidate, task=task).invoke(prompt)
                return self._text(response)
            except Exception as error:
                logger.warning("%s failed: %s", candidate, error)
                last_error = error

        raise AIProviderError(friendly_error(last_error)) from last_error

    def stream(self, prompt, provider="auto", task=None):
        """
        Yield reply text piece by piece.

        Falls back to the next provider only if nothing has been streamed
        yet (so the user never sees a half answer followed by another).
        """
        order = self.provider_order(provider, task)

        if not order:
            raise AIProviderError(
                "No AI provider is available. Add GEMINI_API_KEY (or Groq / "
                "OpenRouter keys) to .env, or start OpenClaw / Ollama, then try again."
            )

        last_error = None

        for candidate in order:
            started = False

            try:
                for piece in self._build(candidate, task=task).stream(prompt):
                    text = self._text(piece, strip=False)

                    if text:
                        started = True
                        yield text

                return
            except Exception as error:
                logger.warning("%s stream failed: %s", candidate, error)
                last_error = error

                if started:
                    yield "\n\n*(The response was interrupted. Please retry.)*"
                    return

        raise AIProviderError(friendly_error(last_error)) from last_error

    def invoke_json(
        self,
        prompt,
        validator=None,
        provider="auto",
        task=None,
        retries=QUIZ_MAX_RETRIES
    ):
        """
        Call an LLM that must answer in JSON.

        The reply is parsed robustly (code fences / extra prose are
        tolerated) and passed to ``validator``. On invalid output the
        request is retried before giving up.
        """
        last_error = None

        for attempt in range(retries + 1):
            text = self.invoke(prompt, provider=provider, task=task)

            try:
                data = extract_json(text)

                return validator(data) if validator else data
            except (ValueError, TypeError, KeyError) as error:
                logger.warning("Invalid JSON (attempt %s): %s", attempt + 1, error)
                last_error = error

        raise ValueError(
            f"The AI returned an invalid format after {retries + 1} attempts: "
            f"{last_error}"
        )

    # ------------------------------------------------------
    @staticmethod
    def _text(response, strip=True) -> str:
        content = getattr(response, "content", response)

        if isinstance(content, list):  # some providers return content blocks
            content = "".join(
                part.get("text", "") if isinstance(part, dict) else str(part)
                for part in content
            )

        content = content or ""

        return content.strip() if strip else content

    def available_providers(self):

        providers = []

        for name in ALL_PROVIDERS:
            if self._has_key(name):
                providers.append(PROVIDER_NAMES[name])

        return providers
