"""Robust JSON extraction from LLM output."""

import json
import re

_FENCE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$", re.MULTILINE)


def extract_json(text: str):
    """
    Parse JSON from an LLM reply.

    Handles Markdown code fences and extra prose before/after the JSON by
    locating the outermost {...} or [...] block.

    Raises:
        ValueError: if no valid JSON could be found.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Empty response.")

    cleaned = _FENCE.sub("", text.strip()).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    starts = [i for i in (cleaned.find("["), cleaned.find("{")) if i != -1]

    if not starts:
        raise ValueError("No JSON found in response.")

    start = min(starts)
    closer = "]" if cleaned[start] == "[" else "}"
    end = cleaned.rfind(closer)

    if end <= start:
        raise ValueError("Incomplete JSON in response.")

    try:
        return json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON: {error}") from error
