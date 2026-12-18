import pytest

from agents.ai_provider import AIProvider, AIProviderError, friendly_error
from agents.openclaw_client import OpenClawError


class Boom:
    def invoke(self, prompt):
        raise RuntimeError("429 rate limit")

    def stream(self, prompt):
        raise RuntimeError("429 rate limit")
        yield


class Ok:
    def __init__(self, text="ok"):
        self.text = text

    def invoke(self, prompt):
        class R:
            content = self.text
        return R()

    def stream(self, prompt):
        for word in ["Hello", " there", "!"]:
            class R:
                content = word
            yield R()


def make(groq=True, openrouter=True, openclaw=False, ollama=False, gemini=False):
    """Provider with explicit availability for deterministic tests."""
    provider = AIProvider()
    provider.groq_api_key = "g" if groq else None
    provider.openrouter_api_key = "o" if openrouter else None

    # Never inherit the real key from this machine's .env during tests.
    provider.gemini_settings.api_key = "test-gemini-key" if gemini else ""

    provider.openclaw_settings.enabled = bool(openclaw)
    if openclaw:
        # HTTP mode with a dummy token makes availability independent of the
        # machine's OpenClaw installation.
        provider.openclaw_settings.mode = "http"
        provider.openclaw_settings.token = "test-token"

    provider.ollama_settings.enabled = bool(ollama)
    return provider


def test_task_routing_order():
    provider = make(groq=True, openrouter=True, openclaw=True, ollama=True)

    assert provider.provider_order("auto", "summary") == [
        "openclaw", "ollama", "groq", "openrouter",
    ]
    assert provider.provider_order("auto", "question_answering") == [
        "openclaw", "ollama", "openrouter", "groq",
    ]
    assert provider.provider_order("openrouter", "summary")[0] == "openrouter"
    assert provider.provider_order("groq", "summary") == [
        "groq", "openclaw", "ollama", "openrouter",
    ]


def test_cloud_only_routing_without_openclaw_or_ollama():
    provider = make()

    assert provider.provider_order("auto", "summary") == ["groq", "openrouter"]
    assert provider.provider_order("auto", "question_answering") == ["openrouter", "groq"]
    assert provider.provider_order("openrouter", "summary")[0] == "openrouter"


def test_openclaw_is_first_when_available():
    provider = make(groq=True, openrouter=False, openclaw=True, ollama=False)

    assert provider.provider_order("auto", "quiz") == ["openclaw", "groq"]
    assert "OpenClaw" in provider.available_providers()


def test_only_providers_with_keys_are_used():
    assert make(openrouter=False).provider_order("auto", "reflection") == ["groq"]
    assert make(False, False).provider_order("auto") == []


def test_gemini_is_first_in_auto_when_key_is_configured():
    provider = make(groq=True, openrouter=True, openclaw=True, ollama=True, gemini=True)

    assert provider.provider_order("auto", "summary") == [
        "gemini", "openclaw", "ollama", "groq", "openrouter",
    ]
    assert provider.provider_order("auto", "question_answering") == [
        "gemini", "openclaw", "ollama", "openrouter", "groq",
    ]
    assert provider.provider_order("gemini", "summary") == [
        "gemini", "openclaw", "ollama", "groq", "openrouter",
    ]
    assert provider.provider_order("openclaw", "summary") == [
        "openclaw", "gemini", "ollama", "groq", "openrouter",
    ]


def test_auto_with_gemini_only():
    provider = make(groq=False, openrouter=False, gemini=True)

    assert provider.provider_order("auto", "quiz") == ["gemini"]
    assert provider.available_providers() == ["Google Gemini"]


def test_fallback_from_gemini_to_next_provider():
    provider = make(groq=True, openrouter=False, gemini=True)
    provider._build = (
        lambda name, task=None: Boom() if name == "gemini" else Ok("from groq")
    )

    assert provider.invoke("hi", task="summary") == "from groq"


def test_gemini_llm_falls_back_to_next_model(monkeypatch):
    from agents.gemini_client import GeminiLLM, GeminiSettings

    settings = GeminiSettings(
        api_key="k",
        model="primary-model",
        fallback_models="backup-model, primary-model",
    )
    assert settings.model_chain() == ["primary-model", "backup-model"]

    llm = GeminiLLM(settings)
    tried = []

    def fake_build(model):
        tried.append(model)
        if model == "primary-model":
            raise RuntimeError("503 model overloaded")

        class Good:
            def invoke(self, prompt):
                class R:
                    content = "from backup"
                return R()

        return Good()

    monkeypatch.setattr(llm, "_build", fake_build)

    assert llm.invoke("hi").content == "from backup"
    assert tried == ["primary-model", "backup-model"]


def test_gemini_llm_raises_when_all_models_fail(monkeypatch):
    from agents.gemini_client import GeminiLLM, GeminiSettings

    llm = GeminiLLM(GeminiSettings(api_key="k", model="only-model", fallback_models=""))

    def fake_build(model):
        class Bad:
            def invoke(self, prompt):
                raise RuntimeError("503 unavailable")

        return Bad()

    monkeypatch.setattr(llm, "_build", fake_build)

    with pytest.raises(RuntimeError):
        llm.invoke("hi")


def test_invalid_provider_name():
    with pytest.raises(ValueError):
        make().provider_order("bing")


def test_runtime_fallback_when_first_provider_fails():
    provider = make()
    provider._build = lambda name, task=None: Boom() if name == "groq" else Ok("from openrouter")

    assert provider.invoke("hi", task="summary") == "from openrouter"


def test_fallback_from_openclaw_to_ollama():
    provider = make(groq=False, openrouter=False, openclaw=True, ollama=True)

    def build(name, task=None):
        if name == "openclaw":
            raise OpenClawError("OpenClaw is not reachable")
        return Ok("from ollama")

    provider._build = build

    assert provider.invoke("hi", task="summary") == "from ollama"


def test_all_providers_failing_gives_friendly_error():
    provider = make()
    provider._build = lambda name, task=None: Boom()

    with pytest.raises(AIProviderError) as info:
        provider.invoke("hi")

    assert "rate limited" in friendly_error(info.value)


def test_no_keys():
    with pytest.raises(AIProviderError):
        make(False, False).invoke("hi")


def test_streaming_keeps_spaces_and_falls_back():
    provider = make()
    provider._build = lambda name, task=None: Boom() if name == "groq" else Ok()

    assert "".join(provider.stream("hi", task="summary")) == "Hello there!"


def test_invoke_json_retries_until_valid():
    provider = make()
    replies = iter(["not json", '```json\n[{"x": 1}]\n```'])
    provider.invoke = lambda *a, **k: next(replies)

    assert provider.invoke_json("p") == [{"x": 1}]


def test_invoke_json_gives_up():
    provider = make()
    provider.invoke = lambda *a, **k: "never json"

    with pytest.raises(ValueError):
        provider.invoke_json("p", retries=1)


def test_friendly_error_messages():
    assert "rate limited" in friendly_error(Exception("Error 429"))
    assert "API key" in friendly_error(Exception("401 unauthorized"))
    assert "rejected the API key" in friendly_error(
        Exception("Error code: 400 - API key not valid. Please pass a valid API key.")
    )
    assert "rate limited" in friendly_error(Exception("429 quota exceeded"))
    assert "too large" in friendly_error(Exception("413 request too large"))
    assert "Try again" in friendly_error(Exception("weird")) or "try again" in friendly_error(Exception("weird"))
    assert "OpenClaw Gateway" in friendly_error(
        OpenClawError("Could not reach the OpenClaw Gateway at http://127.0.0.1:18789/v1.")
    )
