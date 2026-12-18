# Connecting OpenClaw to StudyMate AI — Step-by-Step

OpenClaw is a local agent gateway (`ws`/`http` on `127.0.0.1:18789`, default agent
`main`). StudyMate uses it in two ways:

1. **As an AI provider** for Summary, Ask AI, Quiz and Reflection (alongside Gemini,
   Ollama, Groq and OpenRouter).
2. **As a directly operated agent** — the *OpenClaw Assistant* chat on the OpenClaw page.

You can use OpenClaw with **no token (CLI bridge)** or with the **HTTP OpenAI-compatible
API + Gateway token**. Both are supported; `auto` picks HTTP when a token is saved and
CLI otherwise.

---

## Step 0 — Prerequisites (already done on this machine)

| Item | Command to verify | Expected |
| --- | --- | --- |
| OpenClaw CLI on PATH | `openclaw --version` | `OpenClaw 2026.12.15 (5a832c2)` |
| Gateway running | `openclaw health` (or open the OpenClaw app) | Gateway healthy on `127.0.0.1:18789` |
| Agent `main` exists | `openclaw agents list --json` | list containing `"id": "main"` |
| OpenAI-compatible HTTP endpoint enabled | `openclaw config get gateway.http.endpoints.chatCompletions.enabled` | `true` (set with the command in Step 2) |

If the Gateway is not running, start it with `openclaw gateway run` (or start the
installed Gateway service/app). Check with the *Check connection* button on the
OpenClaw page — it should show **Connected to OpenClaw** and list agent `main`.

> CLI calls run `openclaw agent ... --json` as a subprocess. In Task Manager you will
> see `openclaw.exe` while a request is in progress; this is normal.

---

## Step 1 — (Default) CLI bridge, no token required

`OPENCLAW_MODE=auto` with an empty `OPENCLAW_TOKEN` uses:

```
openclaw agent --agent main --session-key studymate-<session>-<task>
               --message "<prompt>" --json --timeout 240 --thinking off
```

1. Open StudyMate → **OpenClaw** (left navigation).
2. Under *Connection Settings* leave **Transport mode** = `auto` or `cli`.
3. Click **Save settings** (or keep the existing `.env`).
4. Click **Check connection** → green *Connected to OpenClaw*.
5. Click **Send test prompt** → a real agent turn; expected reply `OK`.
6. Talk to the agent in **OpenClaw Assistant** at the bottom of the page.

Why CLI is the default: the CLI authenticates to the Gateway itself, so you never have
to copy the Gateway token into StudyMate. Responses arrive as one block after the agent
turn finishes.

**Latency note (local models on this PC):** the `main` agent uses
`ollama/qwen3.5:4b`, which runs mostly on CPU here. A short turn takes ~30 s and a long
study prompt can take 2–4 minutes, so OpenClaw is placed **after Gemini** in `auto`
routing. `OPENCLAW_THINKING=off` (default) stops qwen3.5 from spending the whole
timeout on hidden reasoning. For faster local turns you can pick a lighter agent model
in OpenClaw (e.g. `ollama/qwen2.5:3b`, which answered a 400-token summary in ~6 s once
loaded) or point the agent at a cloud model.

---

## Step 2 — (Optional) HTTP mode with the Gateway token

Use this for token streaming through `POST /v1/chat/completions` (the OpenAI-compatible
endpoint) and for calling OpenClaw with the standard OpenAI protocol.

**2.1 Enable the endpoint** (already applied on this machine; safe to re-run):

```powershell
openclaw config set gateway.http.endpoints.chatCompletions.enabled true
```

It applies immediately, no Gateway restart.

**2.2 Reveal the Gateway token** in an interactive PowerShell window (it refuses to
print the token non-interactively, by design):

```powershell
openclaw gateway auth-token --show
```

> The CLI cannot read the token for you: `openclaw config get gateway.auth.token`
> returns `__OPENCLAW_REDACTED__`. You must run the command above yourself and paste
> the value into StudyMate.

**2.3 Paste it into StudyMate:**

1. Open **OpenClaw → Connection Settings**.
2. Set **Transport mode** to `http` (or `auto` — with a token saved, `auto` = HTTP).
3. Paste the token into **Gateway token (HTTP mode)** (it is a password field).
4. Leave **Gateway base URL** = `http://127.0.0.1:18789/v1`.
5. Leave **Model target** = `openclaw/default` (use `openclaw/<agentId>` for another
   agent). Optional **Backend model override** is sent as the `x-openclaw-model` header.
6. Click **Save settings** → the token is written only to the local `.env`
   (`OPENCLAW_TOKEN`). No restart needed.
7. **Check connection** now calls `GET http://127.0.0.1:18789/health` and
   `GET /v1/models` with the bearer token.

StudyMate sends:

```
POST http://127.0.0.1:18789/v1/chat/completions
Authorization: Bearer <OPENCLAW_TOKEN>
Content-Type: application/json

{"model": "openclaw/default",
 "messages": [{"role": "user", "content": "..."}],
 "user": "studymate-<browser session>-<task>",
 "stream": false}
```

Ask AI (streaming) uses the same endpoint with `stream: true` and the
`x-openclaw-session-key` header. Session keys are sanitized to `[A-Za-z0-9_.:-]`.

**Security:** the Gateway token grants full operator access to OpenClaw. Keep the
Gateway bound to loopback/private networks, never expose port 18789 to the internet,
never commit `.env`, and rotate the token if it was ever shared in plain text.

---

## Step 3 — Choose how StudyMate tasks use OpenClaw

On the **OpenClaw** page, *Connection Settings → Preferred provider*:

| Choice | Result |
| --- | --- |
| `Auto` (default) | Gemini → OpenClaw → Ollama → Groq / OpenRouter |
| `OpenClaw` | OpenClaw → Gemini → Ollama → Groq / OpenRouter |
| Others | That provider first, the rest as fallbacks |

The **AI Provider Routing** table on the same page shows the exact live order for
Summary, Ask AI, Quiz and Reflection.

Every StudyMate task runs through the same `AIProvider` (`agents/ai_provider.py`):

| Feature | Session key | Call |
| --- | --- | --- |
| Summary | `studymate-<sid>-summary` | `invoke(..., task="summary")` |
| Ask AI | `studymate-<sid>-question-answering` | `stream(..., task="question_answering")` |
| Quiz + review | `studymate-<sid>-quiz` | `invoke_json(..., task="quiz")` |
| Reflection | `studymate-<sid>-reflection` | `invoke(..., task="reflection")` |
| OpenClaw Assistant | `studymate-chat-<sid>-<thread>` | `OpenClawClient.chat()` per message |

If OpenClaw fails (Gateway down, timeout, empty reply, rejected token), StudyMate logs
the reason and automatically tries the next provider. If an OpenClaw run times out,
the run status is `timeout` — StudyMate treats that as an error and falls back instead
of displaying the timeout notice as if it were the answer.

For a 100-question quiz the quiz task runs 4 generation calls (one per 25-question
part) and the review task runs 4 batch calls + 1 overall-report call, all through the
same provider order; if Gemini returns 503 (high demand) each call automatically
retries on the next Gemini fallback model before moving to OpenClaw.

---

## Step 4 — Verify the connection

1. **OpenClaw page → Check connection**: green banner, transport `CLI` or `HTTP`,
   agent `main`, model `ollama/qwen3.5:4b`.
2. **Send test prompt**: reply `OK` within the timeout (short prompts are fastest).
3. **OpenClaw Assistant**: send a message, e.g. *"Reply with only: OPENCLAW_OK"*.
4. **Full study flow through OpenClaw**: set Preferred provider = `OpenClaw`, then
   Upload → Summary → Ask AI → Quiz → Reflection. (With the local qwen3.5 model each
   step can take minutes; switch back to `Auto` to use Gemini in seconds.)

---

## Step 5 — Troubleshooting

| Symptom | Fix |
| --- | --- |
| *OpenClaw CLI was not found on PATH* | Ensure `openclaw --version` works in PowerShell, or set the full path in **OpenClaw CLI executable** (`OPENCLAW_BIN`). |
| *Could not reach the OpenClaw Gateway* | Start it: `openclaw gateway run` (or the OpenClaw app/service), then re-check. |
| *Gateway rejected the token (HTTP 401/403)* | Run `openclaw gateway auth-token --show` again and paste the new value; confirm the endpoint is enabled. |
| *OpenClaw did not finish the agent run in time* | Local model too slow: raise `OPENCLAW_TIMEOUT_SECONDS`, keep `OPENCLAW_THINKING=off`, use a lighter model, or keep Preferred provider = `Auto` (Gemini answers immediately). |
| *OpenClaw returned an empty response* | The agent produced no text (e.g. aborted run). Retry; check the model in OpenClaw. |
| StudyMate shows *No AI provider is available* | Add `GEMINI_API_KEY` in `.env`, or connect OpenClaw/Ollama, or add Groq/OpenRouter keys. |

---

## Settings reference

| Variable | Default | Meaning |
| --- | --- | --- |
| `STUDYMATE_PROVIDER` | `auto` | `auto`, `gemini`, `openclaw`, `ollama`, `groq`, `openrouter` |
| `OPENCLAW_ENABLED` | `true` | Turn OpenClaw on/off as a provider |
| `OPENCLAW_MODE` | `auto` | `auto` (HTTP if token set, else CLI), `cli`, `http` |
| `OPENCLAW_BASE_URL` | `http://127.0.0.1:18789/v1` | OpenAI-compatible base URL |
| `OPENCLAW_TOKEN` | empty | Gateway bearer token for HTTP mode |
| `OPENCLAW_AGENT` | `main` | Agent id used by the CLI bridge |
| `OPENCLAW_MODEL` | `openclaw/default` | Agent target sent as OpenAI `model` |
| `OPENCLAW_MODEL_OVERRIDE` | empty | Optional `x-openclaw-model` header |
| `OPENCLAW_BIN` | `openclaw` | CLI executable name or full path |
| `OPENCLAW_TIMEOUT_SECONDS` | `240` | Per-request timeout |
| `OPENCLAW_THINKING` | `off` | `--thinking` level: `off`, `minimal`, `low`, `medium`, `high`, `adaptive`, `max`, `ultra` |
| `OLLAMA_ENABLED` | `true` | Local direct fallback |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434/v1` | Ollama OpenAI-compatible URL |
| `OLLAMA_MODEL` | `qwen3.5:4b` | Fallback model |
| `GEMINI_API_KEY` | empty | Google AI Studio key (used first in `auto`) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Primary Gemini model |
| `GEMINI_FALLBACK_MODELS` | `gemini-3.1-flash-lite,gemini-3-flash-preview,gemini-flash-lite-latest` | Retried in order if the primary fails with 503/404 |

All of these are editable from **OpenClaw → Connection Settings** and saved to `.env`
immediately (except `OPENCLAW_THINKING`, edit `.env` directly).
