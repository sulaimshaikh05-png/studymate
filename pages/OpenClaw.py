import time
import uuid

import streamlit as st

from agents.ai_provider import AIProvider, friendly_error
from agents.gemini_client import GEMINI_DEFAULTS, GeminiSettings
from agents.openclaw_client import (
    DEFAULTS,
    PROVIDER_NAMES,
    VALID_PROVIDERS,
    OpenClawClient,
    OpenClawSettings,
    get_preferred_provider,
    provider_summary,
    reset_settings,
    save_settings,
)
from utils.i18n import t
from utils.session import get_language, get_session_id

current_language = get_language()

st.title(t("oc_title", current_language))
st.caption(t("oc_caption", current_language))

OPENCLAW_KEYS = [key for key in DEFAULTS if key.startswith("OPENCLAW_") or key == "STUDYMATE_PROVIDER"]
OLLAMA_KEYS = [key for key in DEFAULTS if key.startswith("OLLAMA_")]
GEMINI_KEYS = list(GEMINI_DEFAULTS)


def _flash(message, kind="success"):
    st.session_state["openclaw_flash"] = (kind, message)


def _refresh_health():
    with st.spinner("Checking OpenClaw connection..."):
        st.session_state["openclaw_health"] = OpenClawClient().health()
    st.session_state["openclaw_health_at"] = time.time()


if st.session_state.get("openclaw_flash"):
    kind, message = st.session_state.pop("openclaw_flash")
    (st.success if kind == "success" else st.error)(message)

settings = OpenClawSettings.load()
gemini = GeminiSettings.load()
preferred = get_preferred_provider()

# Avoid blocking page load with a 30s subprocess; probe only when user clicks Check connection
health = st.session_state.get("openclaw_health") or {}
health_at = st.session_state.get("openclaw_health_at")
connected = bool(health.get("ok"))

# ---------------------------------------------------------------------------
# 1. Connection status
# ---------------------------------------------------------------------------
st.subheader(t("oc_status", current_language))

status_col, mode_col, agent_col = st.columns(3)
with status_col:
    if connected:
        st.success("Connected to OpenClaw")
    else:
        st.error("Not connected")
with mode_col:
    st.metric("Transport", health.get("mode", settings.resolved_mode).upper())
with agent_col:
    st.metric("Agent", settings.agent if settings.resolved_mode == "cli" else settings.model)

with st.container(border=True):
    st.write(health.get("detail") or t("oc_not_checked", current_language))

    if health.get("version"):
        st.caption(f"CLI: {health['version']}")

    agents = health.get("agents") or []
    if agents:
        st.markdown("**Available OpenClaw agents / model targets**")
        for agent in agents[:12]:
            agent_id = agent.get("id") or agent.get("name") or "?"
            default_badge = " · default" if agent.get("isDefault") else ""
            model = agent.get("model") or agent.get("model_target") or ""
            st.markdown(f"- `{agent_id}`{default_badge}" + (f" — model `{model}`" if model else ""))

    if health_at:
        st.caption(f"Last checked: {time.strftime('%H:%M:%S', time.localtime(health_at))}")

    b1, b2, b3 = st.columns([1, 1, 1.4])
    with b1:
        if st.button(t("oc_check_btn", current_language), use_container_width=True):
            _refresh_health()
            st.rerun()
    with b2:
        test_clicked = st.button(
            t("oc_test_btn", current_language),
            use_container_width=True,
            disabled=not (settings.enabled and settings.resolved_mode == "http" and settings.token)
            and not connected,
        )
    with b3:
        st.caption(
            "`Send test prompt` performs a real agent turn through OpenClaw "
            "(local models can take 30-60 s)."
        )

    if test_clicked:
        with st.spinner("Asking OpenClaw to answer a test prompt..."):
            started = time.time()
            try:
                reply = OpenClawClient().chat(
                    "Reply with only: OK",
                    session_key=f"studymate-test-{uuid.uuid4().hex[:8]}",
                )
                st.success(f"OpenClaw replied in {time.time() - started:.1f}s: **{reply[:300]}**")
            except Exception as error:
                st.error(friendly_error(error))

# ---------------------------------------------------------------------------
# 2. Settings form
# ---------------------------------------------------------------------------
st.subheader(t("oc_settings", current_language))

mode_labels = {
    "auto": "Auto (HTTP when a token is set, otherwise CLI)",
    "cli": "CLI bridge — openclaw agent --json (no token needed)",
    "http": "HTTP — OpenAI-compatible /v1/chat/completions (needs Gateway token)",
}
mode_values = ["auto", "cli", "http"]

with st.form("openclaw_settings_form", border=True):
    enabled = st.checkbox(
        "Enable OpenClaw in StudyMate",
        value=settings.enabled,
        help=(
            "When enabled, OpenClaw is tried automatically after Google Gemini "
            "in Auto mode, or first when Preferred provider is set to OpenClaw."
        ),
    )

    c1, c2 = st.columns(2)
    with c1:
        mode = st.selectbox(
            "Transport mode",
            mode_values,
            index=mode_values.index(settings.mode),
            format_func=lambda value: mode_labels[value],
            help=(
                "Auto picks HTTP if OPENCLAW_TOKEN is present, otherwise the CLI bridge. "
                "The CLI bridge works with a normal local OpenClaw install and uses the "
                "same Gateway agent run, authenticated by the OpenClaw CLI itself."
            ),
        )
        base_url = st.text_input(
            "Gateway base URL (HTTP mode)",
            value=settings.base_url,
            help="OpenClaw's OpenAI-compatible base URL. Default: http://127.0.0.1:18789/v1",
        )
        token = st.text_input(
            "Gateway token (HTTP mode)",
            value=settings.token,
            type="password",
            help=(
                "Shared Gateway bearer token. Run `openclaw gateway auth-token --show` in an "
                "interactive terminal to reveal it. Treat it like an owner password and keep "
                "the Gateway on loopback/private networks only."
            ),
        )
        agent = st.text_input(
            "Agent id (CLI mode)",
            value=settings.agent,
            help="OpenClaw agent that runs StudyMate requests. Default agent is 'main'.",
        )

    with c2:
        model = st.text_input(
            "Model target (HTTP mode)",
            value=settings.model,
            help="OpenClaw treats the OpenAI 'model' field as an agent target: openclaw/default or openclaw/<agentId>.",
        )
        model_override = st.text_input(
            "Backend model override (optional)",
            value=settings.model_override,
            placeholder="e.g. ollama/qwen3.5:4b",
            help="Sent as x-openclaw-model to override the agent's configured model for each request.",
        )
        cli_bin = st.text_input(
            "OpenClaw CLI executable",
            value=settings.cli_bin,
            help="Name on PATH or full path to openclaw.exe / openclaw.cmd.",
        )
        timeout = st.number_input(
            "Timeout per request (seconds)",
            min_value=30,
            max_value=1800,
            step=30,
            value=int(settings.timeout),
            help="How long StudyMate waits for one OpenClaw agent turn.",
        )

    st.markdown("##### AI provider used by StudyMate")
    preferred_index = list(VALID_PROVIDERS).index(preferred)
    preferred_choice = st.selectbox(
        "Preferred provider",
        list(VALID_PROVIDERS),
        index=preferred_index,
        format_func=lambda value: (
            "Auto — Gemini (if key), then OpenClaw, then local/cloud fallbacks"
            if value == "auto"
            else PROVIDER_NAMES.get(value, value)
        ),
        help=(
            "'Auto' tries Gemini first when a Google API key is saved, then OpenClaw, "
            "then Ollama, Groq and OpenRouter. Pick a specific provider to try it "
            "first instead; the others stay as fallbacks."
        ),
    )

    st.markdown("##### Google Gemini (fast cloud provider)")
    st.caption(
        "Used first in Auto mode when an API key is saved. Get a free key at "
        "https://aistudio.google.com/apikey — it is stored only in your local .env."
    )
    g1, g2, g3 = st.columns([1.6, 1, 1.2])
    with g1:
        gemini_api_key = st.text_input(
            "Gemini API key",
            value=gemini.api_key,
            type="password",
            help="Stored in .env as GEMINI_API_KEY. Never shared with OpenClaw.",
        )
    with g2:
        gemini_model = st.text_input(
            "Gemini model",
            value=gemini.model,
            help="Primary model, e.g. gemini-3.5-flash-lite.",
        )
    with g3:
        gemini_fallbacks = st.text_input(
            "Fallback models (comma separated)",
            value=gemini.fallback_models,
            help="Tried in order if the primary model is overloaded (503) or unavailable.",
        )

    st.markdown("##### Local fallback model (Ollama)")
    st.caption(
        "If OpenClaw is unavailable, StudyMate can fall back to a local Ollama model "
        "through its OpenAI-compatible endpoint. This is optional."
    )
    from agents.openclaw_client import OllamaSettings

    ollama = OllamaSettings.load()
    o1, o2, o3 = st.columns([0.7, 1.6, 1])
    with o1:
        ollama_enabled = st.checkbox("Enable Ollama fallback", value=ollama.enabled)
    with o2:
        ollama_base_url = st.text_input("Ollama base URL", value=ollama.base_url)
    with o3:
        ollama_model = st.text_input("Ollama model", value=ollama.model)

    submitted = st.form_submit_button(t("oc_save_btn", current_language), type="primary", use_container_width=True)

    if submitted:
        if gemini_api_key.strip() and not gemini_model.strip():
            _flash("Enter a Gemini model name (for example gemini-3.5-flash-lite).", "error")
        elif mode == "http" and not token.strip():
            _flash(
                "HTTP mode needs a Gateway token. Paste it above, or choose Auto / CLI mode.",
                "error",
            )
        elif mode == "http" and base_url.strip() and not base_url.strip().startswith(("http://", "https://")):
            _flash("Gateway base URL must start with http:// or https://.", "error")
        else:
            values = {
                "GEMINI_API_KEY": gemini_api_key.strip(),
                "GEMINI_MODEL": gemini_model.strip() or GEMINI_DEFAULTS["GEMINI_MODEL"],
                "GEMINI_FALLBACK_MODELS": gemini_fallbacks.strip(),
                "OPENCLAW_ENABLED": "true" if enabled else "false",
                "OPENCLAW_MODE": mode,
                "OPENCLAW_BASE_URL": base_url.strip().rstrip("/") or DEFAULTS["OPENCLAW_BASE_URL"],
                "OPENCLAW_TOKEN": token.strip(),
                "OPENCLAW_AGENT": agent.strip() or "main",
                "OPENCLAW_MODEL": model.strip() or "openclaw/default",
                "OPENCLAW_MODEL_OVERRIDE": model_override.strip(),
                "OPENCLAW_BIN": cli_bin.strip() or "openclaw",
                "OPENCLAW_TIMEOUT_SECONDS": str(int(timeout)),
                "STUDYMATE_PROVIDER": preferred_choice,
                "OLLAMA_ENABLED": "true" if ollama_enabled else "false",
                "OLLAMA_BASE_URL": ollama_base_url.strip().rstrip("/") or DEFAULTS["OLLAMA_BASE_URL"],
                "OLLAMA_MODEL": ollama_model.strip() or DEFAULTS["OLLAMA_MODEL"],
            }
            try:
                save_settings(values)
                st.cache_data.clear()
                st.session_state.pop("openclaw_health", None)
                _flash("Settings saved to .env and applied.")
            except Exception as error:
                _flash(f"Could not save settings: {error}", "error")
            st.rerun()

with st.expander("Reset settings / how to enable the HTTP endpoint"):
    st.markdown(
        "**Enable OpenClaw's OpenAI-compatible endpoint** (needed for HTTP mode and token streaming):"
    )
    st.code(
        "openclaw config set gateway.http.endpoints.chatCompletions.enabled true\n"
        "openclaw gateway auth-token --show   # copy the token into Gateway token above",
        language="powershell",
    )
    st.markdown(
        "**Security:** a valid Gateway token has full operator access to OpenClaw. "
        "Keep the gateway on loopback or a private network and never commit `.env` "
        "containing the token."
    )
    rc1, rc2 = st.columns(2)
    with rc1:
        if st.button("Reset OpenClaw settings", use_container_width=True):
            reset_settings(OPENCLAW_KEYS)
            st.session_state.pop("openclaw_health", None)
            _flash("OpenClaw settings were reset to defaults.")
            st.rerun()
    with rc2:
        if st.button("Reset Ollama settings", use_container_width=True):
            reset_settings(OLLAMA_KEYS)
            _flash("Ollama settings were reset to defaults.")
            st.rerun()
    if st.button("Remove saved Gemini key", use_container_width=True):
        save_settings({"GEMINI_API_KEY": ""})
        _flash("Saved Gemini API key was removed from .env.")
        st.rerun()

# ---------------------------------------------------------------------------
# 3. Provider routing overview
# ---------------------------------------------------------------------------
st.subheader(t("oc_routing", current_language))

summary = provider_summary()
provider_keys = ("gemini", "openclaw", "ollama", "groq", "openrouter")
cols = st.columns(len(provider_keys))
for column, key in zip(cols, provider_keys):
    info = summary[key]
    with column:
        with st.container(border=True):
            st.markdown(f"**{PROVIDER_NAMES[key]}**")
            if info["available"]:
                st.success("Available")
            elif not info.get("enabled", True):
                st.info("Disabled")
            else:
                st.warning("Not available")
            st.caption(info["detail"])

provider = AIProvider()
tasks = [
    ("Summary", "summary"),
    ("Ask AI", "question_answering"),
    ("Quiz", "quiz"),
    ("Quiz review", "quiz"),
    ("Reflection", "reflection"),
]
routing_rows = []
for label, task in tasks:
    order = provider.provider_order(preferred, task)
    routing_rows.append(
        {
            "StudyMate task": label,
            "Try order": " → ".join(PROVIDER_NAMES.get(name, name) for name in order)
            or "Nothing available",
        }
    )
table_lines = [
    "| StudyMate task | Providers tried, in order |",
    "| --- | --- |",
]
for row in routing_rows:
    table_lines.append(f"| {row['StudyMate task']} | {row['Try order']} |")
st.markdown("\n".join(table_lines))

auto_order = provider.provider_order("auto", "summary")
if preferred == "auto" and "openclaw" not in auto_order:
    st.warning(
        "OpenClaw is not currently part of the automatic routing chain, so tasks will "
        "use the remaining providers. Check the connection status above or review the settings."
    )

# ---------------------------------------------------------------------------
# 4. OpenClaw assistant (operate the agent directly)
# ---------------------------------------------------------------------------
st.subheader(t("oc_assistant", current_language))
st.caption(
    "Talk to the OpenClaw agent directly. Messages are kept in one OpenClaw session "
    "per conversation, so the agent remembers the thread inside OpenClaw as well."
)

if "openclaw_chat" not in st.session_state:
    st.session_state["openclaw_chat"] = []
if "openclaw_chat_thread" not in st.session_state:
    st.session_state["openclaw_chat_thread"] = uuid.uuid4().hex[:8]

chat_session_key = f"studymate-chat-{get_session_id()}-{st.session_state['openclaw_chat_thread']}"

cc1, cc2 = st.columns([1, 3])
with cc1:
    if st.button(t("oc_new_chat", current_language), use_container_width=True):
        st.session_state["openclaw_chat"] = []
        st.session_state["openclaw_chat_thread"] = uuid.uuid4().hex[:8]
        st.rerun()
with cc2:
    st.caption(f"OpenClaw session key: `{chat_session_key}`")

suggestions = [
    "What can you do?",
    "List your available tools and skills briefly.",
    "Give me a 3-step revision plan for a biology exam.",
]
pending_prompt = None
sugg_cols = st.columns(len(suggestions))
for column, text in zip(sugg_cols, suggestions):
    with column:
        if st.button(text, key=f"openclaw_sugg_{text}", use_container_width=True):
            pending_prompt = text

for message in st.session_state["openclaw_chat"]:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

prompt = st.chat_input(t("oc_chat_placeholder", current_language)) or pending_prompt

if prompt:
    st.session_state["openclaw_chat"].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("OpenClaw is working on it... (local models can take 30-60 s)"):
            try:
                answer = OpenClawClient().chat(prompt, session_key=chat_session_key)
                st.markdown(answer)
                st.session_state["openclaw_chat"].append(
                    {"role": "assistant", "content": answer}
                )
            except Exception as error:
                message = friendly_error(error)
                st.error(message)
                st.session_state["openclaw_chat"].append(
                    {"role": "assistant", "content": f"**OpenClaw error:** {message}"}
                )
