import html

import streamlit as st

from config import (
    SESSION_CHUNK_COUNT,
    SESSION_DOCUMENT,
    SESSION_PAGE_COUNT,
)
from services.summary_service import SummaryService
from utils.i18n import t
from utils.session import get_collection_name, get_language, get_provider

current_language = get_language()

st.title(t("sum_title", current_language))
st.caption(t("sum_caption", current_language))

if SESSION_DOCUMENT not in st.session_state:
    st.info(t("sum_need_doc", current_language))
    st.stop()

provider = get_provider()

doc_name = html.escape(str(st.session_state[SESSION_DOCUMENT]))
pages = html.escape(str(st.session_state.get(SESSION_PAGE_COUNT, "-")))
chunks = html.escape(str(st.session_state.get(SESSION_CHUNK_COUNT, "-")))

st.markdown(
    f"""
    <div class="sm-context-bar">
      <span class="sm-badge sm-badge-blue">📄 {doc_name}</span>
      <span class="sm-badge sm-badge-gray">{html.escape(t('ask_pages_badge', current_language, pages=pages))}</span>
      <span class="sm-badge sm-badge-gray">{html.escape(t('ask_chunks_badge', current_language, chunks=chunks))}</span>
      <span class="sm-badge sm-badge-indigo">🌐 {html.escape(t('sum_lang_badge', current_language, lang=current_language))}</span>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.container(border=True):
    col1, col2 = st.columns([2, 1])
    with col1:
        st.markdown(f"**{t('sum_engine_title', current_language)}**")
        st.caption(t("sum_engine_desc", current_language, lang=current_language))
    with col2:
        generate_summary = st.button(
            t("sum_btn", current_language, lang=current_language),
            key="btn_generate_summary",
            type="primary",
            use_container_width=True,
        )

if (
    not generate_summary
    and st.session_state.get("summary_result") is not None
    and st.session_state.get("summary_language") != current_language
):
    st.session_state.pop("summary_result", None)
    st.info(t("sum_lang_changed", current_language, lang=current_language))

if generate_summary:
    service = SummaryService(collection_name=get_collection_name())
    with st.spinner(t("sum_spinner", current_language, lang=current_language)):
        result = service.get_document_summary(
            provider=provider,
            language=current_language,
        )
    st.session_state["summary_result"] = result
    st.session_state["summary_language"] = current_language

result = st.session_state.get("summary_result")

if generate_summary or result is not None:
    if result is None:
        st.warning(t("sum_no_notes", current_language))
    elif not result["success"]:
        st.error(result["message"])
    else:
        input_lang = result.get("input_language", "Auto-detected")
        output_lang = result.get("language", current_language)

        st.markdown(
            f"""
            <div class="sm-quiz-pass">
              <span class="sm-pulse-dot"></span>
              {html.escape(t('sum_ready', current_language, inp=input_lang, out=output_lang))}
            </div>
            """,
            unsafe_allow_html=True,
        )

        m1, m2, m3 = st.columns(3)
        m1.metric(t("sum_chunks", current_language), f"{result['chunks']} / {result['chunks_total']}")
        m2.metric(t("sum_chars", current_language), f"{result['characters']:,}")
        m3.metric(t("sum_out_lang", current_language), output_lang)

        if result.get("sampled"):
            st.caption(t("sum_sampled", current_language))

        st.markdown(f"### {t('sum_heading', current_language)}")
        with st.container(border=True):
            st.markdown(result["summary"])

        dl1, dl2 = st.columns(2)
        dl1.download_button(
            label=t("sum_dl_md", current_language),
            data=result["summary"],
            file_name=f"studymateai_summary_{output_lang.lower()}.md",
            mime="text/markdown",
            use_container_width=True,
        )
        dl2.download_button(
            label=t("sum_dl_txt", current_language),
            data=result["summary"],
            file_name=f"studymateai_summary_{output_lang.lower()}.txt",
            mime="text/plain",
            use_container_width=True,
        )
