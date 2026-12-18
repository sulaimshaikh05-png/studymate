import json
import subprocess
from types import SimpleNamespace

import pytest

from agents import openclaw_client as oc


class FakeRun:
    """Stands in for subprocess.run inside OpenClawClient."""

    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode
        self.calls = []

    def __call__(self, command, **kwargs):
        self.calls.append((command, kwargs))
        return subprocess.CompletedProcess(
            command, self.returncode, self.stdout, self.stderr
        )


def settings(**overrides):
    base = dict(
        enabled=True,
        mode="cli",
        base_url="http://127.0.0.1:18789/v1",
        token="",
        agent="main",
        model="openclaw/default",
        model_override="",
        cli_bin="openclaw",
        timeout=90,
    )
    base.update(overrides)
    return oc.OpenClawSettings(**base)


def test_resolved_mode_auto_prefers_http_only_with_token():
    assert settings(mode="auto", token="").resolved_mode == "cli"
    assert settings(mode="auto", token="secret").resolved_mode == "http"
    assert settings(mode="cli", token="secret").resolved_mode == "cli"
    assert settings(mode="http", token="").resolved_mode == "http"


def test_gateway_root_strips_v1():
    assert settings().gateway_root == "http://127.0.0.1:18789"
    assert settings(base_url="http://localhost:18789/v1/").gateway_root == "http://localhost:18789"


def test_cli_chat_parses_json_payload(monkeypatch):
    fake = FakeRun(stdout=json.dumps({
        "status": "ok",
        "result": {"payloads": [{"text": "Hello from OpenClaw"}]},
    }))
    monkeypatch.setattr(oc, "resolve_cli_bin", lambda s: r"C:\fake\openclaw.exe")

    client = oc.OpenClawClient(settings(), run=fake)
    reply = client.chat("hi", session_key="studymate-test-1")

    assert reply == "Hello from OpenClaw"

    command, kwargs = fake.calls[0]
    assert command[0] == r"C:\fake\openclaw.exe"
    assert command[1] == "agent"
    assert "--agent" in command and command[command.index("--agent") + 1] == "main"
    assert command[command.index("--session-key") + 1] == "studymate-test-1"
    assert command[command.index("--message") + 1] == "hi"
    assert "--json" in command
    assert kwargs["shell"] is False


def test_cli_chat_joins_multiple_payloads(monkeypatch):
    fake = FakeRun(stdout=json.dumps({
        "status": "ok",
        "result": {"payloads": [{"text": "Part one"}, {"text": "Part two"}]},
    }))
    monkeypatch.setattr(oc, "resolve_cli_bin", lambda s: "openclaw")

    assert oc.OpenClawClient(settings(), run=fake).chat("hi") == "Part one\n\nPart two"


def test_cli_chat_reports_failure(monkeypatch):
    fake = FakeRun(stdout="", stderr="Gateway not reachable", returncode=1)
    monkeypatch.setattr(oc, "resolve_cli_bin", lambda s: "openclaw")

    with pytest.raises(oc.OpenClawError) as info:
        oc.OpenClawClient(settings(), run=fake).chat("hi")

    assert "Gateway not reachable" in str(info.value)


def test_cli_chat_timeout_status_raises_instead_of_returning_warning(monkeypatch):
    fake = FakeRun(stdout=json.dumps({
        "status": "timeout",
        "summary": "aborted",
        "timeoutPhase": "provider",
        "result": {"payloads": [{
            "text": "Request timed out before a response was generated: the run reached its 12s limit."
        }]},
    }), returncode=1)
    monkeypatch.setattr(oc, "resolve_cli_bin", lambda s: "openclaw")

    with pytest.raises(oc.OpenClawError) as info:
        oc.OpenClawClient(settings(), run=fake).chat("hi")

    assert "did not finish" in str(info.value)


def test_cli_chat_missing_binary():
    client = oc.OpenClawClient(settings(cli_bin="definitely-not-a-real-openclaw-bin"))
    assert client.available() is False
    with pytest.raises(oc.OpenClawError):
        client.chat("hi")


def test_cli_chat_timeout(monkeypatch):
    def boom(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="openclaw", timeout=5)

    monkeypatch.setattr(oc, "resolve_cli_bin", lambda s: "openclaw")
    client = oc.OpenClawClient(settings(), run=boom)

    with pytest.raises(oc.OpenClawError) as info:
        client.chat("hi", timeout=5)

    assert "did not answer in time" in str(info.value)


def test_http_chat_success(monkeypatch):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "choices": [{"message": {"content": "HTTP reply"}}],
            }).encode("utf-8")

    def fake_urlopen(request, timeout=None):
        captured["url"] = request.full_url
        captured["headers"] = {k.lower(): v for k, v in request.header_items()}
        captured["body"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return FakeResponse()

    import urllib.request

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    client = oc.OpenClawClient(
        settings(mode="http", token="tok-123", model="openclaw/default", model_override="ollama/qwen3.5:4b")
    )
    reply = client.chat("hello", session_key="studymate-abc-quiz")

    assert reply == "HTTP reply"
    assert captured["url"] == "http://127.0.0.1:18789/v1/chat/completions"
    assert captured["headers"]["authorization"] == "Bearer tok-123"
    assert captured["headers"]["x-openclaw-model"] == "ollama/qwen3.5:4b"
    assert captured["body"]["model"] == "openclaw/default"
    assert captured["body"]["messages"] == [{"role": "user", "content": "hello"}]
    assert captured["body"]["user"] == "studymate-abc-quiz"
    assert captured["body"]["stream"] is False


def test_http_chat_unauthorized_message(monkeypatch):
    import io
    import urllib.error
    import urllib.request

    def fake_urlopen(request, timeout=None):
        raise urllib.error.HTTPError(
            request.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"error":"bad token"}')
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    client = oc.OpenClawClient(settings(mode="http", token="wrong"))
    with pytest.raises(oc.OpenClawError) as info:
        client.chat("hello")

    assert "rejected the token" in str(info.value)


def test_health_cli_with_agents(monkeypatch):
    def fake_run(command, **kwargs):
        if "--version" in command:
            return subprocess.CompletedProcess(command, 0, "OpenClaw 2026.12.15\n", "")
        return subprocess.CompletedProcess(
            command, 0,
            json.dumps([{"id": "main", "model": "ollama/qwen3.5:4b", "isDefault": True}]),
            "",
        )

    monkeypatch.setattr(oc, "resolve_cli_bin", lambda s: "openclaw")
    health = oc.OpenClawClient(settings(), run=fake_run).health()

    assert health["ok"] is True
    assert health["version"] == "OpenClaw 2026.12.15"
    assert health["agents"][0]["id"] == "main"


def test_health_cli_warns_about_unknown_agent(monkeypatch):
    def fake_run(command, **kwargs):
        if "--version" in command:
            return subprocess.CompletedProcess(command, 0, "OpenClaw 2026.12.15\n", "")
        return subprocess.CompletedProcess(command, 0, json.dumps([{"id": "main"}]), "")

    monkeypatch.setattr(oc, "resolve_cli_bin", lambda s: "openclaw")
    health = oc.OpenClawClient(settings(agent="missing"), run=fake_run).health()

    assert health["ok"] is False
    assert "missing" in health["detail"]


def test_settings_round_trip(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    monkeypatch.setattr(oc, "ENV_PATH", env_file)

    keys = [
        "OPENCLAW_TOKEN", "OPENCLAW_MODE", "OPENCLAW_AGENT",
        "OPENCLAW_ENABLED", "OPENCLAW_TIMEOUT_SECONDS", "STUDYMATE_PROVIDER",
    ]
    for key in keys:
        monkeypatch.delenv(key, raising=False)

    oc.save_settings({
        "OPENCLAW_TOKEN": "secret-token",
        "OPENCLAW_MODE": "http",
        "OPENCLAW_AGENT": "research",
        "OPENCLAW_ENABLED": "true",
        "OPENCLAW_TIMEOUT_SECONDS": "120",
        "STUDYMATE_PROVIDER": "openclaw",
    })

    loaded = oc.OpenClawSettings.load()
    assert loaded.token == "secret-token"
    assert loaded.mode == "http"
    assert loaded.agent == "research"
    assert loaded.timeout == 120
    assert oc.get_preferred_provider() == "openclaw"

    oc.reset_settings(["OPENCLAW_MODE", "OPENCLAW_AGENT", "STUDYMATE_PROVIDER"])
    loaded = oc.OpenClawSettings.load()
    assert loaded.mode == "auto"
    assert loaded.agent == "main"
    assert oc.get_preferred_provider() == "auto"


def test_openclaw_llm_stream_cli_yields_single_chunk(monkeypatch):
    client = oc.OpenClawClient(settings())
    monkeypatch.setattr(client, "chat", lambda prompt, session_key=None: "The answer")

    chunks = list(oc.OpenClawLLM(client, session_key="s").stream("prompt"))

    assert [chunk.content for chunk in chunks] == ["The answer"]
