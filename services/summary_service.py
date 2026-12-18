import re

from rag.vector_store import VectorStore
from agents.ai_provider import AIProvider, friendly_error
from agents.prompts import SAFETY_RULE, language_instruction

# Lightweight Unicode script ranges to detect input material language family
_SCRIPT_PATTERNS = (
    ("Devanagari (Hindi/Marathi)", re.compile(r"[\u0900-\u097F]")),
    ("Sinhala", re.compile(r"[\u0D80-\u0DFF]")),
    ("Bengali", re.compile(r"[\u0980-\u09FF]")),
    ("Tamil", re.compile(r"[\u0B80-\u0BFF]")),
    ("Telugu", re.compile(r"[\u0C00-\u0C7F]")),
    ("Gujarati", re.compile(r"[\u0A80-\u0AFF]")),
    ("Kannada", re.compile(r"[\u0C80-\u0CFF]")),
    ("Malayalam", re.compile(r"[\u0D00-\u0D7F]")),
    ("Arabic", re.compile(r"[\u0600-\u06FF]")),
    ("Cyrillic", re.compile(r"[\u0400-\u04FF]")),
    ("CJK", re.compile(r"[\u4E00-\u9FFF\u3040-\u30FF\uAC00-\uD7AF]")),
    ("Latin (English/European)", re.compile(r"[A-Za-z]")),
)


def detect_input_language_hint(text: str) -> str:
    """Return a friendly description of the script(s) detected in the source text."""
    sample = (text or "")[:6000]
    counts = []
    for name, pattern in _SCRIPT_PATTERNS:
        hits = len(pattern.findall(sample))
        if hits >= 15:
            counts.append((hits, name))

    if not counts:
        return "Auto-detected"

    counts.sort(reverse=True)
    if len(counts) == 1:
        return counts[0][1]

    top_hits, top_name = counts[0]
    second_hits, second_name = counts[1]
    if second_hits >= top_hits * 0.18:
        return f"Mixed ({top_name} + {second_name})"
    return top_name


class SummaryService:

    def __init__(self, collection_name=None, vector_store=None, ai_provider=None):
        self.vector_store = vector_store or VectorStore(collection_name=collection_name)
        self.ai_provider = ai_provider or AIProvider()

    def get_document_summary(self, provider="auto", language="English"):

        try:

            context = self.vector_store.get_context()

            if not context["text"]:

                return None

            input_hint = detect_input_language_hint(context["text"])
            target_language = (language or "English").strip() or "English"

            prompt = f"""
You are an expert study assistant, multilingual translator, and university lecturer.
Your task is to read the lecture notes below (which may be written in ANY language or script, detected hint: {input_hint}) and create a comprehensive, publication-grade study summary STRICTLY in the requested output language ({target_language}).
{SAFETY_RULE}
{language_instruction(target_language)}

PROFESSIONAL WRITING & GRAMMATICAL RULES
- Use ONLY the lecture notes. Never invent facts that are not in the notes.
- Translate and synthesize faithfully even if the input document is written in a completely different language from {target_language}.
- Follow impeccable grammatical standards, proper punctuation, clear subject-verb agreement, formal academic tone, and natural phrasing in {target_language}.
- Be thorough: explain every important concept, process, structure, function, and relationship found in the notes.
- Keep the notes' own facts, figures, equations, units, and scientific/technical terminology accurate.
- Translate every heading and section title into the response language too.

Use EXACTLY these sections, in this order. The heading names below are written in
English only to show the structure: in your reply, translate EVERY section heading
and sub-heading into the response language (keep the same order and meaning).
Do NOT leave any heading in English unless the response language is English.

# Summary
Write a rich, well-structured overview (2–3 polished paragraphs) of what the notes cover, the core thesis, and why it matters.

# Learning Objectives
- 3–6 crisp bullets describing what the student should be able to explain or apply after studying these notes.

# Key Points
- 8–15 parallel, high-signal bullets covering all essential facts and ideas in the notes.

# Detailed Explanation
Explain each major topic or section of the notes under its own short sub-heading with sufficient depth to learn from (steps, stages, locations, causes, and effects).

# Key Functions & Processes
- For each key structure, organ, molecule, stage, or process in the notes, state its FUNCTION (what it does), HOW it works, and WHERE/WHEN it happens.

# Important Terms & Definitions
- Term — clear, accurate definition (include every important term supported by the notes).

# Formulas, Equations & Values
- Any equations, reactions, values, or numbers given in the notes; if none exist, state clearly that none appear in the notes (in {target_language}).

# Applications & Examples
- Real-world relevance, uses, or examples mentioned in (or directly supported by) the notes.

# Common Misconceptions
- Common mistakes students make about this topic contrasted with the correct concept.

# Exam Tips
- Practical, specific exam preparation advice strictly grounded in these notes.

# Quick Revision
- 5–8 concise one-line takeaways for last-minute revision.

Lecture Notes:

{context["text"]}
"""

            summary = self.ai_provider.invoke(
                prompt, provider=provider, task="summary"
            )

            return {
                "success": True,
                "summary": summary,
                "language": target_language,
                "input_language": input_hint,
                "chunks": context["chunks_used"],
                "chunks_total": context["chunks_total"],
                "characters": context["characters"],
                "sampled": context["sampled"],
            }

        except Exception as e:

            return {
                "success": False,
                "message": friendly_error(e)
            }
