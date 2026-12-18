import html
import time

import streamlit as st

from agents.ai_provider import friendly_error
from config import SESSION_CHUNK_COUNT, SESSION_DOCUMENT, SESSION_PAGE_COUNT
from services.chat_service import ANSWER_STYLES, ChatService
from utils.i18n import t
from utils.session import get_collection_name, get_language, get_provider, has_document

current_language = get_language()

st.title(t("ask_title", current_language))
st.caption(t("ask_caption", current_language))

if not has_document():
    st.info(t("ask_need_doc", current_language))
    st.stop()

provider = get_provider()

if "messages" not in st.session_state:
    st.session_state.messages = []

suggested_questions = [
    (t("ask_sugg_1_tag", current_language), t("ask_sugg_1_q", current_language)),
    (t("ask_sugg_2_tag", current_language), t("ask_sugg_2_q", current_language)),
    (t("ask_sugg_3_tag", current_language), t("ask_sugg_3_q", current_language)),
    (t("ask_sugg_4_tag", current_language), t("ask_sugg_4_q", current_language)),
    (t("ask_sugg_5_tag", current_language), t("ask_sugg_5_q", current_language)),
]


def _relevance_badge(relevance):
    if relevance is None:
        return ""
    if relevance >= 70:
        cls = "sm-badge-green"
        label = t("ask_match_high", current_language, score=relevance)
    elif relevance >= 45:
        cls = "sm-badge-blue"
        label = t("ask_match_rel", current_language, score=relevance)
    else:
        cls = "sm-badge-amber"
        label = t("ask_match_part", current_language, score=relevance)
    return f'<span class="sm-badge {cls}">{html.escape(label)}</span>'


def render_sources(sources):
    """Display retrieved lecture excerpts with page citations and match badges."""
    if not sources:
        return

    count = len(sources)
    suffix = "s" if count != 1 else ""
    with st.expander(f"📚 {t('ask_sources', current_language, count=count, s=suffix)}"):
        for i, source in enumerate(sources, start=1):
            if isinstance(source, str):
                label, text, relevance = f"Excerpt {i}", source, None
            else:
                label = source.get("label", f"Excerpt {i}")
                text = source.get("text", "")
                relevance = source.get("relevance")

            badge = _relevance_badge(relevance)
            st.markdown(
                f"<strong>{i}. {html.escape(label)}</strong> {badge}",
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="sm-source-quote">{html.escape(text)}</div>',
                unsafe_allow_html=True,
            )


def render_meta(meta):
    """Render a compact metadata footer beneath an assistant response."""
    if not meta:
        return
    parts = []
    if meta.get("style"):
        parts.append(t("ask_style_badge", current_language, style=meta["style"]))
    if meta.get("language"):
        parts.append(t("ask_output_badge", current_language, lang=meta["language"]))
    if meta.get("source_count") is not None:
        parts.append(f"{meta['source_count']} src")
    if meta.get("elapsed") is not None:
        parts.append(f"{meta['elapsed']:.1f}s")
    if parts:
        st.markdown(
            f'<div class="sm-meta-line">{html.escape(" · ".join(parts))}</div>',
            unsafe_allow_html=True,
        )


def export_chat_markdown(messages, document_name):
    """Export the full Ask AI conversation as a structured Markdown study guide."""
    lines = [
        "# studymateai — Ask AI Study Notes",
        "",
        f"**Document:** {document_name}",
        "",
        "---",
        "",
    ]
    q_num = 0
    for msg in messages:
        if msg["role"] == "user":
            q_num += 1
            lines += [f"## Q{q_num}: {msg['content']}", ""]
        else:
            lines += [msg["content"], ""]
            sources = msg.get("sources") or []
            if sources:
                labels = [
                    s["label"] if isinstance(s, dict) else f"Excerpt {i}"
                    for i, s in enumerate(sources, start=1)
                ]
                unique_labels = list(dict.fromkeys(labels))
                lines.append(f"*Sources: {', '.join(unique_labels)}*")
                lines.append("")
            lines += ["---", ""]
    return "\n".join(lines)


# -----------------------------
# Sidebar controls
# -----------------------------
pending_prompt = None

with st.sidebar:
    st.subheader(t("ask_style_heading", current_language))
    st.markdown(f"**{t('ask_style_label', current_language)}**")

    answer_style = st.selectbox(
        "Answer Style",
        ANSWER_STYLES,
        index=0,
        key="_ask_answer_style",
        label_visibility="collapsed",
    )
    st.caption(t(f"style_{answer_style}", current_language))

    st.divider()

    st.subheader(t("ask_suggestions", current_language))
    for idx_s, (_, q) in enumerate(suggested_questions):
        if st.button(q, key=f"sidebar_suggest_{idx_s}", use_container_width=True):
            pending_prompt = q

    st.divider()

    user_count = sum(1 for m in st.session_state.messages if m["role"] == "user")
    st.metric(t("ask_questions_asked", current_language), user_count)

    if st.session_state.messages:
        st.download_button(
            t("ask_export", current_language),
            data=export_chat_markdown(
                st.session_state.messages,
                st.session_state.get(SESSION_DOCUMENT, "Lecture Notes"),
            ),
            file_name="studymateai_askai_notes.md",
            mime="text/markdown",
            use_container_width=True,
        )

    if st.button(t("ask_clear", current_language), key="btn_clear_chat_askai", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

# -----------------------------
# Grounding context bar
# -----------------------------
doc_name = html.escape(str(st.session_state.get(SESSION_DOCUMENT, "Document")))
page_count = html.escape(str(st.session_state.get(SESSION_PAGE_COUNT, "-")))
chunk_count = html.escape(str(st.session_state.get(SESSION_CHUNK_COUNT, "-")))

st.markdown(
    f"""
    <div class="sm-context-bar">
      <span class="sm-badge sm-badge-blue">📄 {doc_name}</span>
      <span class="sm-badge sm-badge-gray">{html.escape(t('ask_pages_badge', current_language, pages=page_count))}</span>
      <span class="sm-badge sm-badge-gray">{html.escape(t('ask_chunks_badge', current_language, chunks=chunk_count))}</span>
      <span class="sm-badge sm-badge-indigo">{html.escape(t('ask_style_badge', current_language, style=answer_style))}</span>
      <span class="sm-badge sm-badge-green">🌐 {html.escape(t('ask_output_badge', current_language, lang=current_language))}</span>
    </div>
    """,
    unsafe_allow_html=True,
)

# -----------------------------
# Empty state quick-start cards
# -----------------------------
if not st.session_state.messages and not pending_prompt:
    with st.container(border=True):
        st.subheader(t("ask_welcome_title", current_language))
        st.write(t("ask_welcome_desc", current_language))
        cols = st.columns(2)
        for idx, (tag, question) in enumerate(suggested_questions[:4]):
            with cols[idx % 2]:
                if st.button(
                    f"{tag}: {question}",
                    key=f"welcome_suggest_{idx}",
                    use_container_width=True,
                ):
                    pending_prompt = question

# -----------------------------
# Chat history
# -----------------------------
total_messages = len(st.session_state.messages)
for idx, message in enumerate(st.session_state.messages):
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

        if message["role"] == "assistant":
            render_meta(message.get("meta"))
            render_sources(message.get("sources"))

            if idx == total_messages - 1 and message.get("content") and not message.get("failed"):
                st.download_button(
                    t("ask_dl_latest", current_language),
                    data=message["content"],
                    file_name="studymateai_answer.md",
                    mime="text/markdown",
                    key=f"dl_answer_{idx}",
                )

# -----------------------------
# User input & streaming answer (lazy service init for speed)
# -----------------------------
prompt = st.chat_input(t("ask_placeholder", current_language)) or pending_prompt

if prompt:
    prompt = prompt.strip()

def _show_typing_loader(slot, label: str):
    """Render a crisp circular loading spinner pill that clears on first token."""
    slot.markdown(
        f"""
        <div class="sm-typing-loader">
          <div class="sm-circle-spinner" aria-hidden="true"></div>
          <span>{html.escape(label)}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


if prompt:
    history = list(st.session_state.messages)
    st.session_state.messages.append({"role": "user", "content": prompt})

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        started = time.time()
        loader_slot = st.empty()
        answer_slot = st.empty()

        # Phase 1: Searching notes
        _show_typing_loader(loader_slot, t("ask_searching", current_language))

        service = ChatService(collection_name=get_collection_name())
        result = service.ask_question_stream(
            prompt,
            provider=provider,
            history=history,
            language=current_language,
            style=answer_style,
        )

        answer, sources, failed, meta = None, [], False, None

        if result["success"]:
            try:
                # Phase 2: Waiting for first token from AI
                _show_typing_loader(loader_slot, t("ask_thinking", current_language))

                pieces = []
                first_token = True
                for chunk in result["stream"]:
                    if not chunk:
                        continue
                    if first_token:
                        loader_slot.empty()
                        first_token = False
                    pieces.append(chunk)
                    answer_slot.markdown("".join(pieces) + " ▌")

                loader_slot.empty()
                answer = "".join(pieces).strip()
                if answer:
                    answer_slot.markdown(answer)
                else:
                    answer_slot.empty()

                elapsed = time.time() - started
                sources = result.get("sources", [])
                meta = {
                    "style": result.get("style", answer_style),
                    "language": current_language,
                    "source_count": len(sources),
                    "elapsed": elapsed,
                }
                render_meta(meta)
                render_sources(sources)

                if answer:
                    st.download_button(
                        t("ask_dl_latest", current_language),
                        data=answer,
                        file_name="studymateai_answer.md",
                        mime="text/markdown",
                        key=f"dl_answer_live_{len(st.session_state.messages)}",
                    )

            except Exception as e:
                loader_slot.empty()
                failed = True
                answer = friendly_error(e)
                st.error(answer)
        else:
            loader_slot.empty()
            failed = True
            answer = result["message"]
            st.error(answer)

        stored = {
            "role": "assistant",
            "content": answer or "",
            "failed": failed,
        }
        if not failed:
            stored["sources"] = sources
            stored["meta"] = meta

        st.session_state.messages.append(stored)
