"""OpenClaw integration for StudyMate AI.

OpenClaw is a local-first agent gateway. StudyMate can talk to it in two ways:

* ``http`` - the Gateway's OpenAI-compatible API
  (``POST /v1/chat/completions`` on ``http://127.0.0.1:18789/v1``). Needs the
  Gateway bearer token and ``gateway.http.endpoints.chatCompletions.enabled``.
* ``cli``  - the ``openclaw agent --json`` bridge (same Gateway agent run, but
  authenticated by the CLI itself, so no token has to be copied around).

``auto`` mode uses ``http`` when a token is configured and ``cli`` otherwise.
Nothing in this module talks to the network at import time.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterable, Optional

from dotenv import dotenv_values, set_key

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"

PROVIDER_NAMES = {
    "gemini": "Google Gemini",
    "openclaw": "OpenClaw",
    "ollama": "Ollama (local)",
    "groq": "Groq",
    "openrouter": "OpenRouter",
}

DEFAULTS = {
    "STUDYMATE_PROVIDER": "auto",
    "OPENCLAW_ENABLED": "true",
    "OPENCLAW_MODE": "auto",
    "OPENCLAW_BASE_URL": "http://127.0.0.1:18789/v1",
    "OPENCLAW_TOKEN": "",
    "OPENCLAW_AGENT": "main",
    "OPENCLAW_MODEL": "openclaw/default",
    "OPENCLAW_MODEL_OVERRIDE": "",
    "OPENCLAW_BIN": "openclaw",
    "OPENCLAW_TIMEOUT_SECONDS": "240",
    "OPENCLAW_THINKING": "off",
    "OLLAMA_ENABLED": "true",
    "OLLAMA_BASE_URL": "http://127.0.0.1:11434/v1",
    "OLLAMA_MODEL": "qwen3.5:4b",
    "OLLAMA_TIMEOUT_SECONDS": "180",
}

VALID_PROVIDERS = ("auto", "gemini", "openclaw", "ollama", "groq", "openrouter")


class OpenClawError(RuntimeError):
    """A user-actionable OpenClaw connection or agent error."""


# ---------------------------------------------------------------------------
# Settings helpers (always read .env fresh so saved changes apply immediately)
# ---------------------------------------------------------------------------
def _truthy(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on", "enabled")


def _number(value: Any, default: int, minimum: int = 1) -> int:
    try:
        return max(minimum, int(float(str(value).strip())))
    except (TypeError, ValueError):
        return default


_ENV_CACHE: dict[str, tuple[int, dict[str, Optional[str]]]] = {}


def _load_env_cached() -> dict[str, Optional[str]]:
    """Read .env only when its mtime changes instead of on every Streamlit rerun."""
    key = str(ENV_PATH)
    try:
        mtime = ENV_PATH.stat().st_mtime_ns
    except OSError:
        _ENV_CACHE.pop(key, None)
        return {}

    cached = _ENV_CACHE.get(key)
    if cached is not None and cached[0] == mtime:
        return cached[1]

    values = dict(dotenv_values(ENV_PATH))
    _ENV_CACHE[key] = (mtime, values)
    return values


def read_setting(key: str, default: Optional[str] = None) -> str:
    """Read one setting from .env first (mtime-cached), then env, then defaults."""
    file_values = _load_env_cached()
    value = file_values.get(key)
    if value is None or str(value).strip() == "":
        value = os.environ.get(key)
    if value is None or str(value).strip() == "":
        value = DEFAULTS.get(key, default if default is not None else "")
    return str(value).strip()


def save_settings(values: dict[str, Any]) -> None:
    """Persist settings to ``.env`` and the current process environment."""
    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not ENV_PATH.exists():
        ENV_PATH.write_text("", encoding="utf-8")

    for key, value in values.items():
        text = "" if value is None else str(value)
        set_key(str(ENV_PATH), key, text, quote_mode="always")
        os.environ[key] = text

    _ENV_CACHE.pop(str(ENV_PATH), None)


def reset_settings(keys: Iterable[str]) -> None:
    """Reset the given keys to their built-in defaults."""
    save_settings({key: DEFAULTS[key] for key in keys if key in DEFAULTS})


@dataclass
class OpenClawSettings:
    enabled: bool = True
    mode: str = "auto"
    base_url: str = "http://127.0.0.1:18789/v1"
    token: str = ""
    agent: str = "main"
    model: str = "openclaw/default"
    model_override: str = ""
    cli_bin: str = "openclaw"
    timeout: int = 240
    thinking: str = "off"

    @classmethod
    def load(cls) -> "OpenClawSettings":
        mode = read_setting("OPENCLAW_MODE", "auto").lower()
        if mode not in ("auto", "cli", "http"):
            mode = "auto"
        return cls(
            enabled=_truthy(read_setting("OPENCLAW_ENABLED", "true"), True),
            mode=mode,
            base_url=read_setting("OPENCLAW_BASE_URL", DEFAULTS["OPENCLAW_BASE_URL"]).rstrip("/"),
            token=read_setting("OPENCLAW_TOKEN", ""),
            agent=read_setting("OPENCLAW_AGENT", "main") or "main",
            model=read_setting("OPENCLAW_MODEL", "openclaw/default") or "openclaw/default",
            model_override=read_setting("OPENCLAW_MODEL_OVERRIDE", ""),
            cli_bin=read_setting("OPENCLAW_BIN", "openclaw") or "openclaw",
            timeout=_number(read_setting("OPENCLAW_TIMEOUT_SECONDS", "240"), 240, 10),
            thinking=read_setting("OPENCLAW_THINKING", "off").lower(),
        )

    @property
    def resolved_mode(self) -> str:
        if self.mode in ("http", "cli"):
            return self.mode
        return "http" if self.token else "cli"

    @property
    def gateway_root(self) -> str:
        root = self.base_url.rstrip("/")
        if root.endswith("/v1"):
            root = root[:-3]
        return root.rstrip("/")

    def describe(self) -> str:
        mode = self.resolved_mode
        if mode == "http":
            return f"HTTP {self.base_url} ({self.model})"
        return f"CLI agent '{self.agent}'"


@dataclass
class OllamaSettings:
    enabled: bool = True
    base_url: str = "http://127.0.0.1:11434/v1"
    model: str = "qwen3.5:4b"
    timeout: int = 180

    @classmethod
    def load(cls) -> "OllamaSettings":
        return cls(
            enabled=_truthy(read_setting("OLLAMA_ENABLED", "true"), True),
            base_url=read_setting("OLLAMA_BASE_URL", DEFAULTS["OLLAMA_BASE_URL"]).rstrip("/"),
            model=read_setting("OLLAMA_MODEL", DEFAULTS["OLLAMA_MODEL"]) or DEFAULTS["OLLAMA_MODEL"],
            timeout=_number(read_setting("OLLAMA_TIMEOUT_SECONDS", "180"), 180, 10),
        )


def get_preferred_provider() -> str:
    """Provider chosen on the OpenClaw page (``auto`` by default)."""
    value = read_setting("STUDYMATE_PROVIDER", "auto").lower()
    return value if value in VALID_PROVIDERS else "auto"


# ---------------------------------------------------------------------------
# CLI helpers
# ---------------------------------------------------------------------------
def resolve_cli_bin(settings: OpenClawSettings) -> Optional[str]:
    """Return an executable path for the OpenClaw CLI, or None."""
    candidate = (settings.cli_bin or "openclaw").strip().strip('"')
    if not candidate:
        return None

    path = Path(candidate).expanduser()
    if path.exists() and path.is_file():
        return str(path)

    found = shutil.which(candidate)
    if found:
        return found

    if os.name == "nt" and not candidate.lower().endswith((".exe", ".cmd", ".bat")):
        for suffix in (".exe", ".cmd", ".bat"):
            found = shutil.which(candidate + suffix)
            if found:
                return found
    return None


def _decode(data: Any) -> str:
    if data is None:
        return ""
    if isinstance(data, bytes):
        return data.decode("utf-8", errors="replace")
    return str(data)


def _extract_json(stdout: str) -> Optional[dict]:
    """Pull the outermost JSON object out of noisy CLI output."""
    text = (stdout or "").strip()
    if not text:
        return None

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        parsed = json.loads(text[start:end + 1])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _content_to_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict):
                parts.append(str(part.get("text", "")))
            else:
                parts.append(str(part))
        return "".join(parts)
    return str(content)


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------
class OpenClawClient:
    """Thin wrapper around the OpenClaw Gateway (HTTP or CLI transport)."""

    def __init__(self, settings: Optional[OpenClawSettings] = None, run=None):
        self._settings = settings
        self._run = run or subprocess.run

    @property
    def settings(self) -> OpenClawSettings:
        return self._settings or OpenClawSettings.load()

    @property
    def mode(self) -> str:
        return self.settings.resolved_mode

    def available(self) -> bool:
        settings = self.settings
        if not settings.enabled:
            return False
        if settings.resolved_mode == "http":
            return bool(settings.base_url and settings.token)
        return resolve_cli_bin(settings) is not None

    # ----------------------------- Chat ------------------------------------
    def chat(
        self,
        prompt: str,
        session_key: Optional[str] = None,
        timeout: Optional[int] = None,
        agent: Optional[str] = None,
        model_override: Optional[str] = None,
    ) -> str:
        """Run one OpenClaw agent turn and return the reply text."""
        settings = self.settings
        if not settings.enabled:
            raise OpenClawError(
                "OpenClaw is disabled. Enable it on the OpenClaw page in StudyMate."
            )

        if settings.resolved_mode == "http":
            return self._chat_http(
                prompt, session_key=session_key, timeout=timeout,
                model_override=model_override,
            )
        return self._chat_cli(
            prompt, session_key=session_key, timeout=timeout, agent=agent
        )

    # ----------------------------- HTTP ------------------------------------
    def _chat_http(
        self,
        prompt: str,
        session_key: Optional[str] = None,
        timeout: Optional[int] = None,
        model_override: Optional[str] = None,
    ) -> str:
        import urllib.error
        import urllib.request

        settings = self.settings
        if not settings.token:
            raise OpenClawError(
                "No OpenClaw Gateway token is configured. Add it on the OpenClaw "
                "page (run `openclaw gateway auth-token --show` in a terminal), "
                "or set OPENCLAW_MODE=cli to use the CLI bridge."
            )

        url = settings.base_url + "/chat/completions"
        body: dict[str, Any] = {
            "model": settings.model or "openclaw/default",
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }
        if session_key:
            body["user"] = re.sub(r"[^A-Za-z0-9_.:-]", "-", session_key)[:120]

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.token}",
        }
        override = model_override if model_override is not None else settings.model_override
        if override:
            headers["x-openclaw-model"] = override

        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=timeout or settings.timeout) as response:
                payload = json.loads(_decode(response.read()))
        except urllib.error.HTTPError as error:
            detail = _decode(error.read())[:400].strip()
            if error.code in (401, 403):
                raise OpenClawError(
                    "The OpenClaw Gateway rejected the token "
                    f"(HTTP {error.code}). Check OPENCLAW_TOKEN on the OpenClaw page."
                ) from error
            raise OpenClawError(
                f"OpenClaw Gateway returned HTTP {error.code}: "
                f"{detail or error.reason}"
            ) from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            reason = getattr(error, "reason", error)
            raise OpenClawError(
                "Could not reach the OpenClaw Gateway at "
                f"{settings.base_url}. Make sure it is running "
                "(`openclaw gateway run`) and the base URL is correct. "
                f"Details: {reason}"
            ) from error
        except Exception as error:  # malformed JSON etc.
            raise OpenClawError(f"Unexpected OpenClaw Gateway response: {error}") from error

        try:
            content = payload["choices"][0]["message"].get("content")
        except (KeyError, IndexError, TypeError):
            content = None

        text = _content_to_text(content).strip()
        if not text:
            error_info = payload.get("error") if isinstance(payload, dict) else None
            raise OpenClawError(
                "OpenClaw returned an empty response."
                + (f" ({error_info})" if error_info else "")
            )
        return text

    # ----------------------------- CLI -------------------------------------
    def _run_cli(self, args: list[str], timeout: int) -> subprocess.CompletedProcess:
        settings = self.settings
        exe = resolve_cli_bin(settings)
        if not exe:
            raise OpenClawError(
                "OpenClaw CLI was not found. Install OpenClaw and make sure "
                "`openclaw` is on PATH (or set OPENCLAW_BIN on the OpenClaw page), "
                "or use HTTP mode with a Gateway token."
            )

        command = [exe] + args
        env = os.environ.copy()
        env["NO_COLOR"] = "1"

        try:
            return self._run(
                command,
                capture_output=True,
                timeout=timeout,
                env=env,
                shell=False,
            )
        except subprocess.TimeoutExpired as error:
            raise OpenClawError(
                f"OpenClaw did not answer in time (limit: {timeout}s). "
                "Check that the OpenClaw Gateway is running and that your local "
                "model is responsive, or raise OPENCLAW_TIMEOUT_SECONDS."
            ) from error
        except FileNotFoundError as error:
            raise OpenClawError(
                "OpenClaw CLI executable was not found. Check OPENCLAW_BIN."
            ) from error
        except OSError as error:
            raise OpenClawError(f"Could not start the OpenClaw CLI: {error}") from error

    def _chat_cli(
        self,
        prompt: str,
        session_key: Optional[str] = None,
        timeout: Optional[int] = None,
        agent: Optional[str] = None,
    ) -> str:
        settings = self.settings
        seconds = int(timeout or settings.timeout)
        key = session_key or f"studymate-{uuid.uuid4().hex[:12]}"
        key = re.sub(r"[^A-Za-z0-9_.:-]", "-", key)[:120]

        args = [
            "agent",
            "--agent", agent or settings.agent or "main",
            "--session-key", key,
            "--message", prompt,
            "--json",
            "--timeout", str(seconds),
        ]
        # Thinking models such as qwen3.5 can spend the whole timeout on hidden
        # reasoning. `--thinking off` keeps local agent turns responsive.
        if settings.thinking in (
            "off", "minimal", "low", "medium", "high", "adaptive", "max", "ultra",
        ):
            args += ["--thinking", settings.thinking]
        process = self._run_cli(args, timeout=seconds + 45)

        stdout = _decode(process.stdout)
        stderr = _decode(process.stderr).strip()
        payload = _extract_json(stdout)

        if process.returncode != 0 and payload is None:
            raise OpenClawError(
                "OpenClaw CLI failed"
                + (f": {stderr[:500]}" if stderr else f" (exit code {process.returncode}).")
            )

        if payload is None:
            raise OpenClawError(
                "OpenClaw returned output that was not valid JSON."
                + (f" Details: {stderr[:300]}" if stderr else "")
            )

        result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
        status = str(payload.get("status", "")).lower()
        if status == "error" or (
            payload.get("error") and status != "ok"
        ):
            message = payload.get("error") or payload.get("summary") or stderr
            raise OpenClawError(f"OpenClaw run failed: {str(message)[:500]}")

        # A timed-out run still carries a *text payload* like "Request timed out
        # before a response was generated: ...". Never surface that as an answer;
        # raise so AIProvider can fall back to the next provider.
        if status == "timeout" or payload.get("timeoutPhase"):
            detail = ""
            for item in result.get("payloads") or []:
                if isinstance(item, dict) and _content_to_text(item.get("text")).strip():
                    detail = _content_to_text(item.get("text")).strip()
                    break
            raise OpenClawError(
                "OpenClaw did not finish the agent run in time"
                + (f" ({detail[:240]})" if detail else ".")
                + " Raise OPENCLAW_TIMEOUT_SECONDS or the OpenClaw agent timeout."
            )

        texts = []
        for item in result.get("payloads") or []:
            if isinstance(item, dict):
                text = _content_to_text(item.get("text"))
                if text.strip():
                    texts.append(text.strip())

        answer = "\n\n".join(texts).strip()
        if not answer:
            for value in (result.get("text"), payload.get("text"), payload.get("summary")):
                if isinstance(value, str) and value.strip():
                    answer = value.strip()
                    break

        if not answer:
            raise OpenClawError(
                "OpenClaw finished without producing a text answer."
                + (f" Details: {stderr[:300]}" if stderr else "")
            )
        return answer

    # ----------------------------- Status ----------------------------------
    def list_agents(self) -> list[dict]:
        """Return known OpenClaw agents (CLI) or model targets (HTTP)."""
        settings = self.settings

        if settings.resolved_mode == "http":
            targets = self.list_model_targets()
            return [{"id": target, "model": target} for target in targets]

        process = self._run_cli(["agents", "list", "--json"], timeout=30)
        if process.returncode != 0:
            raise OpenClawError(
                "Could not list OpenClaw agents: "
                + _decode(process.stderr).strip()[:300]
            )

        parsed: Any = None
        stdout = _decode(process.stdout).strip()
        try:
            parsed = json.loads(stdout)
        except json.JSONDecodeError:
            start, end = stdout.find("["), stdout.rfind("]")
            if start != -1 and end > start:
                try:
                    parsed = json.loads(stdout[start:end + 1])
                except json.JSONDecodeError:
                    parsed = None

        if isinstance(parsed, dict):
            parsed = parsed.get("agents") or parsed.get("data") or []
        if not isinstance(parsed, list):
            return []
        return [item for item in parsed if isinstance(item, dict)]

    def list_model_targets(self) -> list[str]:
        """GET /v1/models from the OpenAI-compatible surface."""
        import urllib.error
        import urllib.request

        settings = self.settings
        request = urllib.request.Request(
            settings.base_url + "/models",
            headers={"Authorization": f"Bearer {settings.token}"},
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                data = json.loads(_decode(response.read()))
        except urllib.error.HTTPError as error:
            raise OpenClawError(f"GET /v1/models failed with HTTP {error.code}.") from error
        except Exception as error:
            raise OpenClawError(f"Could not list OpenClaw models: {error}") from error

        items = data.get("data") if isinstance(data, dict) else data
        targets = []
        for item in items or []:
            if isinstance(item, dict) and item.get("id"):
                targets.append(str(item["id"]))
        return targets

    def health(self) -> dict:
        """Lightweight health check for the status card."""
        import urllib.error
        import urllib.request

        settings = self.settings
        info: dict[str, Any] = {
            "ok": False,
            "mode": settings.resolved_mode,
            "detail": "",
            "version": "",
            "agents": [],
        }

        if not settings.enabled:
            info["detail"] = "OpenClaw is disabled in StudyMate settings."
            return info

        try:
            exe = resolve_cli_bin(settings)
            if exe:
                proc = self._run_cli(["--version"], timeout=20)
                info["version"] = _decode(proc.stdout).strip().splitlines()[0] if proc.stdout else ""
        except Exception:
            pass

        if settings.resolved_mode == "http":
            if not settings.token:
                info["detail"] = "HTTP mode needs a Gateway token (OPENCLAW_TOKEN)."
                return info
            try:
                request = urllib.request.Request(settings.gateway_root + "/health")
                with urllib.request.urlopen(request, timeout=8) as response:
                    payload = json.loads(_decode(response.read()))
                info["ok"] = bool(payload.get("ok", True))
                info["detail"] = (
                    f"Gateway is live ({payload.get('status', 'ok')}). "
                    f"Using model target '{settings.model}'."
                )
                try:
                    info["agents"] = [
                        {"id": target, "model": target}
                        for target in self.list_model_targets()
                    ]
                except OpenClawError:
                    info["agents"] = []
            except urllib.error.HTTPError as error:
                info["detail"] = f"Gateway answered HTTP {error.code}."
            except Exception as error:
                info["detail"] = (
                    f"Could not reach the Gateway at {settings.base_url}: {error}"
                )
            return info

        # CLI transport
        if not exe:
            info["detail"] = (
                "OpenClaw CLI was not found on PATH. Install OpenClaw or set "
                "OPENCLAW_BIN on the OpenClaw page."
            )
            return info
        try:
            agents = self.list_agents()
            info["agents"] = agents
            info["ok"] = True
            configured = {a.get("id") for a in agents}
            if agents and settings.agent not in configured:
                info["detail"] = (
                    f"OpenClaw CLI is installed, but agent '{settings.agent}' was "
                    f"not found. Available: {', '.join(sorted(a for a in configured if a))}."
                )
                info["ok"] = False
            else:
                info["detail"] = (
                    f"OpenClaw CLI is ready (agent '{settings.agent}'). "
                    "Requests run through the local Gateway without needing a token."
                )
        except OpenClawError as error:
            info["detail"] = str(error)
        return info


# ---------------------------------------------------------------------------
# LangChain-style wrapper used by AIProvider
# ---------------------------------------------------------------------------
class OpenClawLLM:
    """Minimal ``invoke`` / ``stream`` interface matching LangChain chat models."""

    def __init__(self, client: OpenClawClient, session_key: Optional[str] = None):
        self.client = client
        self.session_key = session_key

    def invoke(self, prompt: str):
        text = self.client.chat(prompt, session_key=self.session_key)
        return SimpleNamespace(content=text)

    def stream(self, prompt: str):
        settings = self.client.settings

        if settings.resolved_mode == "http":
            yield from self._stream_http(prompt)
            return

        # The CLI bridge returns the final answer once the agent run finishes.
        text = self.client.chat(prompt, session_key=self.session_key)
        yield SimpleNamespace(content=text)

    def _stream_http(self, prompt: str):
        from langchain_openai import ChatOpenAI
        import config as app_config

        settings = self.client.settings
        headers: dict[str, str] = {}
        if settings.model_override:
            headers["x-openclaw-model"] = settings.model_override
        if self.session_key:
            headers["x-openclaw-session-key"] = re.sub(
                r"[^A-Za-z0-9_.:-]", "-", self.session_key
            )[:120]

        llm = ChatOpenAI(
            api_key=settings.token,
            base_url=settings.base_url,
            model=settings.model or "openclaw/default",
            temperature=app_config.LLM_TEMPERATURE,
            timeout=settings.timeout,
            max_retries=0,
            default_headers=headers or None,
        )
        try:
            yield from llm.stream(prompt)
        except Exception as error:
            raise OpenClawError(_http_stream_error(error)) from error


def _http_stream_error(error: Exception) -> str:
    text = str(error)
    lowered = text.lower()
    if "401" in lowered or "403" in lowered or "unauthorized" in lowered:
        return (
            "The OpenClaw Gateway rejected the token. "
            "Check OPENCLAW_TOKEN on the OpenClaw page."
        )
    if "connection" in lowered or "connect" in lowered or "refused" in lowered:
        return (
            "Could not reach the OpenClaw Gateway for streaming. "
            "Make sure the Gateway is running and OPENCLAW_BASE_URL is correct."
        )
    return f"OpenClaw streaming failed: {text[:300]}"


# ---------------------------------------------------------------------------
# Convenience functions
# ---------------------------------------------------------------------------
def openclaw_available(settings: Optional[OpenClawSettings] = None) -> bool:
    return OpenClawClient(settings).available()


def run_openclaw(
    prompt: str,
    session_key: Optional[str] = None,
    timeout: Optional[int] = None,
) -> str:
    return OpenClawClient().chat(prompt, session_key=session_key, timeout=timeout)


def provider_summary() -> dict:
    """Snapshot of every provider for the UI (no network calls, no secrets)."""
    from agents.gemini_client import GeminiSettings, mask_secret
    from config import GROQ_API_KEY, OPENROUTER_API_KEY

    gemini = GeminiSettings.load()
    openclaw = OpenClawSettings.load()
    ollama = OllamaSettings.load()

    return {
        "gemini": {
            "available": bool(gemini.available),
            "enabled": bool(gemini.available),
            "detail": (
                f"{gemini.model} (key {mask_secret(gemini.api_key)})"
                if gemini.available
                else "no API key (set GEMINI_API_KEY)"
            ),
        },
        "openclaw": {
            "available": openclaw_available(openclaw),
            "enabled": openclaw.enabled,
            "mode": openclaw.resolved_mode,
            "detail": openclaw.describe() if openclaw.enabled else "disabled",
        },
        "ollama": {
            "available": bool(ollama.enabled and ollama.base_url),
            "enabled": ollama.enabled,
            "detail": f"{ollama.base_url} ({ollama.model})" if ollama.enabled else "disabled",
        },
        "groq": {
            "available": bool(GROQ_API_KEY),
            "enabled": bool(GROQ_API_KEY),
            "detail": "API key configured" if GROQ_API_KEY else "no API key",
        },
        "openrouter": {
            "available": bool(OPENROUTER_API_KEY),
            "enabled": bool(OPENROUTER_API_KEY),
            "detail": "API key configured" if OPENROUTER_API_KEY else "no API key",
        },
    }
