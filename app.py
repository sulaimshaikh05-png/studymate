import html
from pathlib import Path

import streamlit as st

from components.styles import load_css
from config import (
    APP_VERSION,
    DEFAULT_LANGUAGE,
    LANGUAGES,
    SESSION_CHUNK_COUNT,
    SESSION_DOCUMENT,
    SESSION_ID,
    SESSION_LANGUAGE,
    SESSION_PAGE_COUNT,
)
from utils.i18n import t
from utils.session import get_collection_name, get_session_id

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
LOGO_PATH = str(ASSETS_DIR / "studymateai-logo.svg")
ICON_PATH = str(ASSETS_DIR / "studymateai-icon.svg")

# One page config for the whole app (pages must not call it again)
st.set_page_config(
    page_title="studymateai — AI Learning Studio",
    page_icon=ICON_PATH,
    layout="wide",
    initial_sidebar_state="expanded",
)

# Brand logo rendered at the very top of the navigation bar (sidebar)
st.logo(LOGO_PATH, size="large", icon_image=ICON_PATH)

load_css()
get_session_id()

# Single source of truth for language (never wiped by dynamic widget labels)
if SESSION_LANGUAGE not in st.session_state or st.session_state[SESSION_LANGUAGE] not in LANGUAGES:
    st.session_state[SESSION_LANGUAGE] = DEFAULT_LANGUAGE

if "_lang_picker" not in st.session_state or st.session_state["_lang_picker"] not in LANGUAGES:
    st.session_state["_lang_picker"] = st.session_state[SESSION_LANGUAGE]


def _on_language_change():
    """Persist the user's selected language immediately across the whole app."""
    chosen = st.session_state.get("_lang_picker", DEFAULT_LANGUAGE)
    if chosen in LANGUAGES:
        st.session_state[SESSION_LANGUAGE] = chosen


def clear_session():
    """Delete this session's document and reset every page."""
    try:
        from rag.vector_store import VectorStore

        VectorStore(collection_name=get_collection_name()).clear_collection()
    except Exception:
        pass

    keep = {SESSION_ID, SESSION_LANGUAGE, "_lang_picker"}
    nonce = st.session_state.get("uploader_nonce", 0) + 1

    for key in list(st.session_state.keys()):
        if key not in keep:
            del st.session_state[key]

    st.session_state["uploader_nonce"] = nonce


@st.cache_data(ttl=15, show_spinner=False)
def _cached_provider_status():
    """Fast cached snapshot of configured providers so sidebar reruns stay instant."""
    from agents.openclaw_client import OpenClawSettings, PROVIDER_NAMES, provider_summary

    summary = provider_summary()
    settings = OpenClawSettings.load()
    available = [
        PROVIDER_NAMES[name]
        for name in ("gemini", "openclaw", "ollama", "groq", "openrouter")
        if summary.get(name, {}).get("available")
    ]
    return summary["openclaw"], settings.agent, settings.model, available


# ---------- Sidebar (shown on every page) ----------
with st.sidebar:
    active_lang = st.session_state[SESSION_LANGUAGE]
    st.markdown(f"### {t('sb_language', active_lang)}")
    st.markdown(f"**{t('sb_output_language', active_lang)}**")

    # CONSTANT internal label & no dynamic help= so Streamlit never resets the widget ID!
    st.selectbox(
        "Application Language",
        LANGUAGES,
        key="_lang_picker",
        on_change=_on_language_change,
        label_visibility="collapsed",
    )
    # Keep SESSION_LANGUAGE synced even if mutated programmatically (e.g. tests)
    if st.session_state["_lang_picker"] != st.session_state[SESSION_LANGUAGE]:
        st.session_state[SESSION_LANGUAGE] = st.session_state["_lang_picker"]
        active_lang = st.session_state[SESSION_LANGUAGE]

    st.caption(t("sb_language_note", active_lang))

    st.divider()

    st.markdown(f"### {t('sb_session', active_lang)}")

    if st.session_state.get(SESSION_DOCUMENT):
        st.success(st.session_state[SESSION_DOCUMENT])
        st.caption(
            t(
                "sb_pages_chunks",
                active_lang,
                pages=st.session_state.get(SESSION_PAGE_COUNT, "-"),
                chunks=st.session_state.get(SESSION_CHUNK_COUNT, "-"),
            )
        )
    else:
        st.info(t("sb_no_doc", active_lang))

    if st.button(
        t("sb_clear_session", active_lang),
        key="btn_clear_session_sidebar",
        use_container_width=True,
    ):
        clear_session()
        st.rerun()

    st.divider()

    st.markdown(f"### {t('sb_openclaw', active_lang)}")
    try:
        info, agent_name, model_name, available_names = _cached_provider_status()

        if info["available"]:
            st.success(t("sb_openclaw_ready", active_lang))
            st.caption(
                f"Mode: {info['mode'].upper()} | Agent: "
                f"{agent_name if info['mode'] == 'cli' else model_name}"
            )
        elif not info.get("enabled", True):
            st.info(t("sb_openclaw_disabled", active_lang))
        else:
            st.warning(t("sb_openclaw_unavail", active_lang))
            st.caption(info["detail"])

        providers_label = ", ".join(available_names) or t("sb_none", active_lang)
        st.caption(f"{t('sb_providers', active_lang)}: {providers_label}")
    except Exception as error:
        st.caption(f"OpenClaw status unavailable: {error}")

active_lang = st.session_state[SESSION_LANGUAGE]


def app_page():
    lang = st.session_state.get(SESSION_LANGUAGE, DEFAULT_LANGUAGE)

    # ---------- Hero Banner ----------
    st.markdown(
        f"""
        <div class="sm-hero">
          <div class="sm-hero-eyebrow">
            <span class="sm-pulse-dot"></span>
            {html.escape(t('home_eyebrow', lang))}
          </div>
          <div class="sm-hero-title">
            {html.escape(t('home_title_1', lang))} <span>{html.escape(t('home_title_2', lang))}</span>
          </div>
          <p class="sm-hero-sub">
            {html.escape(t('home_subtitle', lang, lang=lang))}
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ---------- Key Features Grid ----------
    st.markdown(f"### {t('home_key_features', lang)}")

    key_features = [
        ("🌐", t("kf_1_title", lang), t("kf_1_desc", lang)),
        ("📚", t("kf_2_title", lang), t("kf_2_desc", lang)),
        ("🎯", t("kf_3_title", lang), t("kf_3_desc", lang)),
        ("📝", t("kf_4_title", lang), t("kf_4_desc", lang)),
        ("🔒", t("kf_5_title", lang), t("kf_5_desc", lang)),
        ("⚡", t("kf_6_title", lang), t("kf_6_desc", lang)),
    ]

    cards_html = []
    for icon, title, desc in key_features:
        cards_html.append(
            f'<div class="sm-feature-card">'
            f'<div class="sm-feature-icon">{icon}</div>'
            f'<div class="sm-feature-card-title">{html.escape(title)}</div>'
            f'<p class="sm-feature-card-text">{html.escape(desc)}</p>'
            f'</div>'
        )
    st.markdown(f'<div class="sm-feature-grid">{"".join(cards_html)}</div>', unsafe_allow_html=True)

    # ---------- Explore Your Workspace ----------
    st.markdown(f"### {t('home_explore', lang)}")

    workspace_items = [
        ("📤", t("card_upload_title", lang), t("card_upload_desc", lang), "pages/Upload.py", t("card_upload_btn", lang)),
        ("📝", t("card_summary_title", lang), t("card_summary_desc", lang), "pages/Summary.py", t("card_summary_btn", lang)),
        ("🤖", t("card_ask_title", lang), t("card_ask_desc", lang), "pages/Ask_AI.py", t("card_ask_btn", lang)),
        ("🎯", t("card_quiz_title", lang), t("card_quiz_desc", lang), "pages/Quiz.py", t("card_quiz_btn", lang)),
    ]

    cols = st.columns(4)
    for col, (icon, title, desc, page_path, btn_label) in zip(cols, workspace_items):
        with col:
            with st.container(border=True):
                st.markdown(f'<div class="sm-feature-icon">{icon}</div>', unsafe_allow_html=True)
                st.subheader(title)
                st.write(desc)
                st.page_link(page_path, label=btn_label, use_container_width=True)

    st.markdown("")

    r1, r2 = st.columns(2)
    with r1:
        with st.container(border=True):
            st.markdown('<div class="sm-feature-icon">📘</div>', unsafe_allow_html=True)
            st.subheader(t("card_reflection_title", lang))
            st.write(t("card_reflection_desc", lang))
            st.page_link("pages/Reflection.py", label=t("card_reflection_btn", lang), use_container_width=True)
    with r2:
        with st.container(border=True):
            st.markdown('<div class="sm-feature-icon">🔌</div>', unsafe_allow_html=True)
            st.subheader(t("card_openclaw_title", lang))
            st.write(t("card_openclaw_desc", lang))
            st.page_link("pages/OpenClaw.py", label=t("card_openclaw_btn", lang), use_container_width=True)

    st.divider()
    st.caption(t("home_footer", lang, version=APP_VERSION))


# Explicit url_path keeps URLs (/Ask_AI, /Quiz, etc.) stable in every language
pages = [
    st.Page(app_page, title=t("nav_home", active_lang), icon="\U0001F3E0", default=True, url_path=""),
    st.Page("pages/Upload.py", title=t("nav_upload", active_lang), icon="\U0001F4C4", url_path="Upload"),
    st.Page("pages/Summary.py", title=t("nav_summary", active_lang), icon="\U0001F4DD", url_path="Summary"),
    st.Page("pages/Ask_AI.py", title=t("nav_ask_ai", active_lang), icon="\U0001F916", url_path="Ask_AI"),
    st.Page("pages/Quiz.py", title=t("nav_quiz", active_lang), icon="\u2753", url_path="Quiz"),
    st.Page("pages/Reflection.py", title=t("nav_reflection", active_lang), icon="\U0001F4D8", url_path="Reflection"),
    st.Page("pages/OpenClaw.py", title=t("nav_openclaw", active_lang), icon="\U0001F50C", url_path="OpenClaw"),
]

navigation = st.navigation(pages)
navigation.run()
