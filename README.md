# StudyMate AI — Local Setup Guide (Gemini + OpenClaw)

StudyMate AI is a Streamlit study assistant: upload lecture notes (PDF, DOCX, PPTX, TXT)
and get an AI **Summary**, **Ask AI** with page citations, a **Quiz** with review, and a
**Reflection**. It runs on localhost and uses Google Gemini by default, with OpenClaw
(local agent gateway), Ollama, Groq and OpenRouter as automatic fallbacks.

> Quick OpenClaw steps are in [OPENCLAW.md](OPENCLAW.md).

---

## 1. Start the app

```powershell
cd "C:\Users\Sulaim\OneDrive\Documents\Default Project\StudyMate-AI-Improved"
.\run_studymate.ps1            # or double-click run_studymate.bat
```

Open <http://localhost:8501>.

- `-Headless` starts without opening a browser.
- The virtual environment is already created in `.venv` with every dependency installed.
- First upload downloads the embedding model (`all-MiniLM-L6-v2`, ~90 MB) once.

## 2. AI provider routing

`STUDYMATE_PROVIDER=auto` (default) tries providers in this order, falling through on
any error (rate limit, invalid key, timeout, 503, unreachable server):

| Task | Auto order |
| --- | --- |
| Summary | Google Gemini → OpenClaw → Ollama → Groq → OpenRouter |
| Ask AI | Google Gemini → OpenClaw → Ollama → OpenRouter → Groq |
| Quiz / Quiz review | Google Gemini → OpenClaw → Ollama → Groq → OpenRouter |
| Reflection | Google Gemini → OpenClaw → Ollama → OpenRouter → Groq |

Only providers that are configured and available are tried. To make **OpenClaw first**
instead, choose *Preferred provider → OpenClaw* on the **OpenClaw** page (or set
`STUDYMATE_PROVIDER=openclaw` in `.env`).

### Google Gemini

- `GEMINI_API_KEY` in `.env` (already saved on this machine).
- `GEMINI_MODEL` default `gemini-3.5-flash-lite` (the model Google currently recommends
  for new API keys; `gemini-2.5-flash` is no longer issued to new keys).
- `GEMINI_FALLBACK_MODELS` default
  `gemini-3.1-flash-lite,gemini-3-flash-preview,gemini-flash-lite-latest` — if the
  primary model returns 503 (overloaded) or 404 (retired), the same request is retried
  on the next model before giving up on Gemini.
- Manage the key, model and fallbacks on the **OpenClaw** page → *Connection Settings*
  → *Google Gemini*. "Remove saved Gemini key" clears it from `.env`.

Get or rotate a key at <https://aistudio.google.com/apikey>. Never share `.env`.

## 3. OpenClaw in StudyMate (summary)

Full steps: **[OPENCLAW.md](OPENCLAW.md)**. In short:

1. OpenClaw Gateway must be running (`openclaw gateway run` or the installed service).
2. StudyMate → **OpenClaw** page → *Check connection* (should say *Connected to OpenClaw*).
3. Default transport is the **CLI bridge** (`openclaw agent --json`): no token needed.
4. Optional **HTTP transport**: enable `gateway.http.endpoints.chatCompletions.enabled`,
   reveal the token with `openclaw gateway auth-token --show`, paste it on the OpenClaw
   page, transport mode `auto` or `http`.
5. Use the **OpenClaw Assistant** on the same page to talk to the agent directly, or
   select *Preferred provider → OpenClaw* to route Summary / Ask AI / Quiz / Reflection
   through OpenClaw first.

## 4. Stability, performance, security and quality

| Area | Improvement |
| --- | --- |
| Stability | Timeout payloads from `openclaw agent --json` (which look like normal text) are now detected (`status: timeout`) and raise `OpenClawError` so the request falls back to the next provider instead of showing "Request timed out…" as the answer. |
| Stability | Gemini model fallback chain (`GEMINI_FALLBACK_MODELS`) handles 503 overloaded / 404 retired models automatically. |
| Stability | Every provider error is logged and the next configured provider is tried; streaming falls back only before the first token so a half answer is never mixed with another model. |
| Performance | Gemini answers in ~1–8 s with real token streaming for Ask AI, replacing 2–4 minute local CPU turns as the default path. |
| Performance | `OPENCLAW_THINKING=off` is passed as `--thinking off` to `openclaw agent`; hybrid thinking models such as `qwen3.5` otherwise spend the whole timeout on hidden reasoning. |
| Security | API keys and the Gateway token live only in `.env` (git-ignored), are entered as password fields, and are only ever shown masked (`********abcd`) in status cards. |
| Security | Error messages never echo keys or tokens. The OpenClaw Gateway stays on loopback (`127.0.0.1:18789`); the docs warn that its token equals full operator access. |
| Quality | 100+ automated tests (provider routing, Gemini model fallback, OpenClaw CLI/HTTP parsing, timeout handling, settings persistence, RAG, services, language instructions, long-quiz parts and batched review). |
| Quality | Provider notification updated across Home, sidebar, OpenClaw page and docs. |

## 5. Study features

### Expert summary in the selected language

- **Summary** uses an expert-lecturer prompt with 11 required sections: Summary,
  Learning Objectives, Key Points, Detailed Explanation, Key Functions & Processes,
  Important Terms & Definitions, Formulas / Equations / Values, Applications &
  Examples, Common Misconceptions, Exam Tips and Quick Revision (up to 16,000
  characters of document context per call).
- The sidebar **Response Language** (`English`, `Hindi`, `Marathi`, `Sinhala`, `Mixed`)
  controls the language of the whole reply — headings, bullets, options and
  explanations — for Summary, Ask AI, Quiz, Quiz review, the Overall Learning Report
  and Reflection. Hindi/Marathi are written in Devanagari and Sinhala in Sinhala script;
  `Mixed` writes simple English with short Hindi glosses in brackets after key terms.
- If you change the language after a Summary or Reflection was generated, the old
  result is removed and StudyMate tells you to regenerate, so text is never shown in a
  language other than the one selected.
- Ask AI questions typed in Hindi / Marathi / Sinhala (or other non-Latin scripts) are
  translated to an English search query for document retrieval, then answered in the
  selected language with page citations.

### Quiz up to 100 questions (4 parts)

- The sidebar **Number of Questions** slider goes from 5 to 100 in steps of 5.
  Quizzes longer than 25 questions are generated in consecutive parts of 25 —
  **Part 1: 1–25, Part 2: 26–50, Part 3: 51–75, Part 4: 76–100** — each part a
  separate Gemini call that is told which questions were already used.
- The quiz page shows the current part ("Part X of 4 · Questions a–b"), and long
  quizzes get a **Go to question** selector so you can jump between parts. Answered
  questions show a ✓ in the selector.
- **Submit Quiz** reviews long quizzes in batches of 25 (per-question status,
  correct answer and explanation), then makes one final call for the whole-quiz
  **Overall Learning Report**; scoring is still done locally from your answers.
- A real 100-question run through Gemini is saved in `sample_quiz_100.json` /
  `sample_quiz_100.md` (4 parts of 25), and its 100-question review in
  `sample_quiz_100_review.json` / `sample_quiz_100_review.md`; an English expert
  summary is in `sample_summary_enhanced.md`.

### Blue buttons and tabs

- All blue action buttons (Generate Summary, Generate Quiz, Submit Quiz, Generate
  Reflection, OpenClaw buttons, download buttons, form submit buttons) and selected
  blue tabs use **white text** throughout the app (`components/styles.py`).

## 6. Configuration reference (`.env`)

See [.env.example](.env.example) for every variable. Main ones:

| Variable | Default | Purpose |
| --- | --- | --- |
| `STUDYMATE_PROVIDER` | `auto` | `auto`, `gemini`, `openclaw`, `ollama`, `groq`, `openrouter` |
| `GEMINI_API_KEY` | empty | Google AI Studio key |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Primary Gemini model |
| `GEMINI_FALLBACK_MODELS` | see above | Models retried if primary fails |
| `OPENCLAW_ENABLED` | `true` | Enable OpenClaw provider |
| `OPENCLAW_MODE` | `auto` | `auto` (HTTP if token set, else CLI), `cli`, `http` |
| `OPENCLAW_BASE_URL` | `http://127.0.0.1:18789/v1` | OpenAI-compatible Gateway URL |
| `OPENCLAW_TOKEN` | empty | Gateway bearer token (HTTP mode only) |
| `OPENCLAW_AGENT` | `main` | Agent id for the CLI bridge |
| `OPENCLAW_MODEL` | `openclaw/default` | Agent target sent as `model` in HTTP mode |
| `OPENCLAW_TIMEOUT_SECONDS` | `240` | Per-request OpenClaw timeout |
| `OPENCLAW_THINKING` | `off` | `--thinking` level passed to the CLI |
| `OLLAMA_*` | qwen3.5:4b | Optional local fallback |
| `MAX_CONTEXT_CHARS` | `16000` | Document context sent to summary / quiz prompts |

Settings saved on the OpenClaw page are written to `.env` and take effect without a restart.

## 7. Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```

## 8. Project layout

```
app.py                  Home page, navigation, sidebar status
pages/                  Upload, Summary, Ask_AI, Quiz, Reflection, OpenClaw
agents/                 ai_provider.py (routing), gemini_client.py, openclaw_client.py, prompts.py
services/               Summary, Chat, Quiz, Reflection, Document services
rag/                    PDF/text loaders, chunking, ChromaDB vector store, retriever
utils/                  Session helpers, JSON extraction
tests/                  pytest suite
```
