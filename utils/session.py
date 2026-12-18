"""Per-browser-session helpers (each user gets an isolated document store)."""

import re
import uuid

import streamlit as st

from config import (
    COLLECTION_PREFIX,
    DEFAULT_LANGUAGE,
    SESSION_ID,
    SESSION_LANGUAGE,
)


def get_session_id() -> str:
    """Return a stable random id for the current browser session."""
    if SESSION_ID not in st.session_state:
        st.session_state[SESSION_ID] = uuid.uuid4().hex[:16]

    return st.session_state[SESSION_ID]


def collection_name_for(session_id: str) -> str:
    """Chroma collection names allow only [a-zA-Z0-9._-]."""
    safe_id = re.sub(r"[^a-zA-Z0-9]", "", session_id)

    return f"{COLLECTION_PREFIX}_{safe_id}"


def get_collection_name() -> str:
    return collection_name_for(get_session_id())


def get_language() -> str:
    return st.session_state.get(SESSION_LANGUAGE, DEFAULT_LANGUAGE)


def has_document() -> bool:
    from config import SESSION_DOCUMENT

    return bool(st.session_state.get(SESSION_DOCUMENT))


def get_provider() -> str:
    """Preferred AI provider for this task run (auto = OpenClaw first)."""
    from agents.openclaw_client import get_preferred_provider

    return get_preferred_provider()
