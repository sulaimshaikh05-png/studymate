import re

from rag.vector_store import VectorStore
from agents.ai_provider import AIProvider, friendly_error
from agents.prompts import SAFETY_RULE, language_instruction

from config import CHAT_HISTORY_MESSAGES, MAX_CONTEXT_CHUNKS, RETRIEVAL_TOP_K

NOT_FOUND_MESSAGE = "I couldn't find this information in the uploaded lecture notes."

_HISTORY_ITEM_MAX_CHARS = 700

# Broad questions ("summarize the notes") do not match any single chunk,
# so they are answered from an even sample of the whole document.
_OVERVIEW = re.compile(
    r"\b(summar\w*|overview|outline|revision|revise|main (concepts?|topics?|points?)"
    r"|key (concepts?|topics?|points?)|important (topics?|concepts?|points?)"
    r"|exam topics?|whole (document|notes)|entire (document|notes))\b",
    re.IGNORECASE,
)

_COMPARISON = re.compile(
    r"\b(compar\w*|contrast|difference\w*|differentiate|distinguish|vs\.?|versus|similarit\w*)\b",
    re.IGNORECASE,
)

_DEFINITION = re.compile(
    r"\b(defin\w*|what is|what are|meaning of|glossary|terminology|terms?)\b",
    re.IGNORECASE,
)

_PROCESS = re.compile(
    r"\b(how does|how do|steps?|stages?|process|mechanism|workflow|procedure|cycle|explain how)\b",
    re.IGNORECASE,
)

_EXAMPLE = re.compile(
    r"\b(examples?|real[- ]world|applications?|use cases?|case stud\w*|illustrat\w*)\b",
    re.IGNORECASE,
)

_EXAM = re.compile(
    r"\b(exam|viva|marks?|model answer|short note|write a note|practice question|rubric)\b",
    re.IGNORECASE,
)

# Devanagari (Hindi, Marathi), Sinhala, Bengali, Tamil, Telugu, Kannada,
# Malayalam, Gujarati, Punjabi, Odia and Arabic-script questions.
_NON_LATIN_QUERY = re.compile(
    r"[\u0600-\u06FF\u0900-\u0DFF\u0E00-\u0E7F]"
)

# How detailed the AI answer should be.
ANSWER_STYLES = ("Balanced", "Concise", "Detailed", "Exam-focused", "Step-by-step")

STYLE_DESCRIPTIONS = {
    "Balanced": "Direct answer followed by structured key points and citations.",
    "Concise": "High-signal executive answer with up to 5 crisp bullets.",
    "Detailed": "Comprehensive, textbook-quality explanation with examples.",
    "Exam-focused": "Model answer, examiner marking points, and common pitfalls.",
    "Step-by-step": "Logical numbered walkthrough breaking the concept down sequentially.",
}

_STYLE_RULES = {
    "Balanced": (
        "Start with a crisp 1–2 sentence direct answer, then present a clean, "
        "well-structured explanation with only the detail needed for strong comprehension."
    ),
    "Concise": (
        "Be brief and high-signal. Give a one-sentence direct answer followed by "
        "at most 5 tight bullet points. Omit long paragraphs and omit closing tips."
    ),
    "Detailed": (
        "Provide a thorough, textbook-quality explanation: define key terms, "
        "explain underlying mechanisms (how and why), include examples strictly "
        "from the notes, and connect related concepts clearly."
    ),
    "Exam-focused": (
        "Structure as an exam-ready response: (1) a concise model answer suitable "
        "for full marks, (2) bulleted marking points an examiner looks for, "
        "(3) essential terminology to include, and (4) one common mistake to avoid."
    ),
    "Step-by-step": (
        "Break the answer into clearly titled numbered steps (Step 1, Step 2, …) "
        "showing cause, mechanism, and outcome in logical order. End with a short "
        "one-line summary of the complete flow."
    ),
}

_INTENT_TEMPLATES = {
    "comparison": (
        "QUESTION TYPE: Comparison. Give a one-sentence verdict summarizing the "
        "core distinction, followed by a clean Markdown comparison table covering "
        "the main attributes supported by the notes, then a short key takeaway."
    ),
    "definition": (
        "QUESTION TYPE: Definition / Concept. Provide a crisp formal definition "
        "first, then 3–5 bullet points covering essential characteristics, role, "
        "or distinguishing features, plus an example if present in the notes."
    ),
    "process": (
        "QUESTION TYPE: Process / Mechanism. Give a brief overview sentence, then "
        "present the sequence as numbered stages with clear bold stage names and "
        "inputs/outputs or cause-effect details strictly from the notes."
    ),
    "summary": (
        "QUESTION TYPE: Overview / Summary. Organize the answer as a crisp study "
        "brief with: Executive Summary, Core Concepts (grouped bullets), Key "
        "Definitions to Remember, and High-Yield Exam Focus areas."
    ),
    "example": (
        "QUESTION TYPE: Examples / Applications. State the core principle briefly, "
        "then list each example or application from the notes with a short line "
        "explaining how it illustrates the concept."
    ),
    "exam": (
        "QUESTION TYPE: Exam Preparation. Deliver a high-scoring structured "
        "response: direct thesis/answer, crisp key points examiners reward, "
        "must-use terminology, and a brief pitfall to avoid."
    ),
    "general": (
        "QUESTION TYPE: Focused Explanation. Lead directly with the answer, "
        "organize supporting details into clean scannable sections or bullets, "
        "and keep every claim grounded in the excerpts."
    ),
}


def is_overview_question(question: str) -> bool:
    return bool(_OVERVIEW.search(question or ""))


def detect_question_intent(question: str) -> str:
    """Classify the student's question to choose the sharpest output layout."""
    text = question or ""
    if _COMPARISON.search(text):
        return "comparison"
    if _OVERVIEW.search(text):
        return "summary"
    if _EXAM.search(text):
        return "exam"
    if _PROCESS.search(text):
        return "process"
    if _DEFINITION.search(text):
        return "definition"
    if _EXAMPLE.search(text):
        return "example"
    return "general"


def needs_english_query(question: str) -> bool:
    """True when the question uses a non-Latin script.

    The local embedding model (all-MiniLM-L6-v2) is English-centric, so a
    Hindi / Marathi / Sinhala question would not match English lecture notes
    unless it is translated into English for retrieval first.
    """
    return bool(_NON_LATIN_QUERY.search(question or ""))


def format_source_label(metadata: dict) -> str:
    """Human readable citation such as 'notes.pdf - Page 4'."""
    if not metadata:
        return "Source"

    source = metadata.get("source", "")
    unit = metadata.get("unit", "Page")
    page = metadata.get("page")

    parts = [p for p in (source, f"{unit} {page}" if page else "") if p]

    return " - ".join(parts) or "Source"


def _distance_to_relevance(distance) -> int | None:
    """Convert cosine distance (0 = identical) into a 0–100 relevance percent."""
    if distance is None:
        return None
    try:
        return max(0, min(100, round((1.0 - float(distance)) * 100)))
    except (TypeError, ValueError):
        return None


def _truncate(text: str, limit: int = _HISTORY_ITEM_MAX_CHARS) -> str:
    cleaned = (text or "").strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rstrip() + "…"


class ChatService:

    def __init__(self, collection_name=None, vector_store=None, ai_provider=None):

        self.vector_store = vector_store or VectorStore(collection_name=collection_name)
        self.ai_provider = ai_provider or AIProvider()

    # ------------------------------------------------------
    def _history_text(self, history):
        recent = (history or [])[-CHAT_HISTORY_MESSAGES:]

        lines = []

        for message in recent:
            role = "Student" if message.get("role") == "user" else "StudyMate"
            content = _truncate(message.get("content", ""))
            if content:
                lines.append(f"{role}: {content}")

        return "\n".join(lines) if lines else "(no previous messages)"

    def _search_question(self, question, provider="auto"):
        """Translate a non-Latin question into English for retrieval only.

        The original question is still sent to the answering model, which
        replies in the language selected in the sidebar.
        """
        if not needs_english_query(question):
            return question

        try:
            translated = self.ai_provider.invoke(
                "Translate this student question into a short English search query. "
                "Output ONLY the English question, with no extra text.\n\n"
                f"Question: {question}",
                provider=provider,
                task="question_answering",
            )
            translated = (translated or "").strip().splitlines()[0].strip()
            if translated and not needs_english_query(translated):
                return translated
        except Exception:
            pass

        return question

    def _retrieve(self, question):
        """Return (documents, sources) for a question, or ([], [])."""

        if self.vector_store.is_empty():
            return None, None

        if is_overview_question(question):
            context = self.vector_store.get_context()
            chunks = context.get("chunks") or []

            if chunks:
                documents = [c["text"] for c in chunks]
                sources = [
                    {"text": c["text"], "label": format_source_label(c.get("metadata") or {})}
                    for c in chunks[:MAX_CONTEXT_CHUNKS]
                ]
                return documents, sources

            return ([context["text"]] if context["text"] else []), []

        results = self.vector_store.search(
            query=question,
            n_results=RETRIEVAL_TOP_K
        )

        documents = results["documents"]
        metadatas = results.get("metadatas") or [{}] * len(documents)
        distances = results.get("distances") or [None] * len(documents)

        sources = []
        for text, metadata, distance in zip(documents, metadatas, distances):
            entry = {
                "text": text,
                "label": format_source_label(metadata),
            }
            relevance = _distance_to_relevance(distance)
            if relevance is not None:
                entry["relevance"] = relevance
                entry["distance"] = float(distance)
            sources.append(entry)

        return documents, sources

    def _format_context(self, documents, sources=None):
        """Format retrieved chunks with explicit citation headers for inline citing."""
        blocks = []
        for i, doc in enumerate(documents, start=1):
            label = None
            if sources and i - 1 < len(sources):
                src = sources[i - 1]
                label = src.get("label") if isinstance(src, dict) else None
            header = f"[Source {i}: {label}]" if label else f"[Excerpt {i}]"
            blocks.append(f"{header}\n{doc}")
        return "\n\n-----------------------------\n\n".join(blocks)

    def build_prompt(
        self,
        question,
        documents,
        history=None,
        language="English",
        style="Balanced",
        sources=None,
    ):

        context = self._format_context(documents, sources=sources)

        style = style if style in _STYLE_RULES else "Balanced"
        style_rule = _STYLE_RULES[style]
        intent = detect_question_intent(question)
        intent_rule = _INTENT_TEMPLATES[intent]

        closing_rule = (
            "End right after the last bullet point. Do NOT add a closing tip, summary box, or filler line."
            if style == "Concise"
            else (
                "Close with a brief **Key Takeaways** section (2–3 crisp, non-repetitive bullets "
                "capturing the core mental model) — skip filler or generic advice."
            )
        )

        return f"""
You are studymateai — a world-class university tutor and academic writer. Write with the clarity, precision, structure, and polish of Google Gemini answering a serious student.
{SAFETY_RULE}

ACCURACY & RELEVANCE (STRICT)

1. **Answer ONLY from the lecture notes below.** Never fabricate facts, numbers, formulas, names, or outside examples.
2. **Filter out irrelevant excerpts:** You may receive excerpts from nearby chapters that do not directly answer the student's question. IGNORE off-topic excerpts — include only material genuinely relevant to the exact question asked.
3. **Verify every technical detail:** Double-check every symbol, equation, unit, voltage/value, and definition against the excerpts before writing it.
4. **Match the question's intent & depth:** If the student asks to explain something "simply", build clear intuition in plain language before mentioning any equation. If they ask for a comparison, use a clean Markdown table. If they ask for steps, use numbered stages.
5. **Partial or missing information:** If only part of the question is covered in the excerpts, answer the supported part accurately and add one brief, polite note stating what is not covered in the notes. If the answer is genuinely absent, reply with this exact sentence only:
   "{NOT_FOUND_MESSAGE}"
6. **Follow-up context:** Use PREVIOUS CONVERSATION only to resolve follow-up references (such as "explain that more simply" or "give an example").

PRESENTATION & GEMINI-GRADE EDITORIAL QUALITY

- **Direct opening (no filler, no robotic heading):** Start immediately with a clear, confident 2–3 sentence answer in natural prose. Never open with "Sure!", "Great question!", "Based on the uploaded notes...", or a robotic heading like "Direct Answer" or "Structured Breakdown".
- **Clean visual hierarchy:** Use concise, topic-specific `###` headings, short scannable paragraphs (2–3 sentences max), and bullets with **bold lead-ins** (e.g., `- **Step-up transformation:** Raises generation voltage for low-loss transmission.`).
- **Equations & tables:** Put key formulas on their own display line (`$$...$$`) and briefly define variables underneath when helpful. Use neat Markdown tables for comparisons or classifications.
- **Subtle, plain citations (NO clutter):** Place a plain, unbolded short page tag like `[p. 41]` only at the end of a paragraph or bullet (never `**[p. 41]**`, never backticks, never repeat the full PDF filename). Never invent a page number not shown in the excerpt headers.
- **Impeccable language & grammar:** Maintain flawless spelling, punctuation, subject-verb agreement, active voice, and parallel bullet grammar. Never copy prompt labels into headings. In Hindi, Marathi, or Sinhala, write smooth, natural native prose — include an English technical term in brackets only once when genuinely helpful for exams.
- {style}: {style_rule}
- {intent_rule}
- {closing_rule}
- {language_instruction(language)}

====================================

PREVIOUS CONVERSATION

{self._history_text(history)}

====================================

LECTURE NOTES

{context}

====================================

STUDENT QUESTION

{question}

====================================

Write an accurate, calm, executive-quality academic answer.
"""

    # ------------------------------------------------------
    def ask_question(
        self,
        question,
        provider="auto",
        history=None,
        language="English",
        style="Balanced",
    ):
        """Return the complete answer at once."""
        question = (question or "").strip()
        if not question:
            return {
                "success": False,
                "message": "Please enter a question about your uploaded lecture notes.",
            }

        try:

            documents, sources = self._retrieve(
                self._search_question(question, provider)
            )

            if documents is None:

                return {
                    "success": False,
                    "message": "No uploaded lecture notes were found. Please upload a document first."
                }

            if not documents:

                return {
                    "success": True,
                    "answer": NOT_FOUND_MESSAGE,
                    "sources": []
                }

            prompt = self.build_prompt(
                question, documents, history, language, style, sources=sources
            )

            answer = self.ai_provider.invoke(
                prompt, provider=provider, task="question_answering"
            )

            return {
                "success": True,
                "answer": answer,
                "sources": sources,
                "style": style if style in _STYLE_RULES else "Balanced",
                "intent": detect_question_intent(question),
            }

        except Exception as e:

            return {
                "success": False,
                "message": friendly_error(e)
            }

    def ask_question_stream(
        self,
        question,
        provider="auto",
        history=None,
        language="English",
        style="Balanced",
    ):
        """
        Like ask_question, but ``result["stream"]`` is a generator that
        yields the answer piece by piece (use with st.write_stream).
        """
        question = (question or "").strip()
        if not question:
            return {
                "success": False,
                "message": "Please enter a question about your uploaded lecture notes.",
            }

        try:

            documents, sources = self._retrieve(
                self._search_question(question, provider)
            )

            if documents is None:

                return {
                    "success": False,
                    "message": "No uploaded lecture notes were found. Please upload a document first."
                }

            if not documents:

                return {
                    "success": True,
                    "stream": iter([NOT_FOUND_MESSAGE]),
                    "sources": []
                }

            prompt = self.build_prompt(
                question, documents, history, language, style, sources=sources
            )

            return {
                "success": True,
                "stream": self.ai_provider.stream(
                    prompt, provider=provider, task="question_answering"
                ),
                "sources": sources,
                "style": style if style in _STYLE_RULES else "Balanced",
                "intent": detect_question_intent(question),
            }

        except Exception as e:

            return {
                "success": False,
                "message": friendly_error(e)
            }
