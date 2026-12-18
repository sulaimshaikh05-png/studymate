import streamlit as st

from config import (
    MAX_FILES,
    MAX_UPLOAD_SIZE_MB,
    SESSION_CHUNK_COUNT,
    SESSION_DOCUMENT,
    SESSION_PAGE_COUNT,
    SESSION_SIGNATURE,
    SUPPORTED_FILE_TYPES,
)
from services.document_service import DocumentService
from utils.i18n import t
from utils.session import get_collection_name, get_language

lang = get_language()

st.title(t("up_title", lang))
st.caption(t("up_caption", lang))


def show_document_info(title, name, pages, chunks):
    with st.container(border=True):
        st.subheader(title)
        col1, col2, col3 = st.columns(3)
        col1.metric(t("up_metric_doc", lang), name)
        col2.metric(t("up_metric_pages", lang), pages)
        col3.metric(t("up_metric_chunks", lang), chunks)


st.markdown(f"**{t('up_select', lang, max_files=MAX_FILES, max_mb=MAX_UPLOAD_SIZE_MB)}**")
uploaded_files = st.file_uploader(
    "Upload lecture notes",
    type=SUPPORTED_FILE_TYPES,
    accept_multiple_files=True,
    key=f"uploader_{st.session_state.get('uploader_nonce', 0)}",
    label_visibility="collapsed",
)

if uploaded_files:
    error = DocumentService.validate(uploaded_files)
    if error:
        st.error(error)
    else:
        signature = DocumentService.signature(uploaded_files)
        if st.session_state.get(SESSION_SIGNATURE) != signature:
            progress_bar = st.progress(0.0, text=t("up_processing", lang))
            status_text = st.empty()

            def _on_progress(fraction: float, label: str):
                progress_bar.progress(fraction, text=label)

            try:
                service = DocumentService(collection_name=get_collection_name())
                result = service.process(uploaded_files, progress_callback=_on_progress)
            except Exception as exc:
                progress_bar.empty()
                status_text.empty()
                result = {
                    "success": False,
                    "message": f"Upload failed while processing the file: {exc}",
                }
            else:
                progress_bar.empty()
                status_text.empty()

            if result["success"]:
                st.session_state[SESSION_DOCUMENT] = result["file_name"]
                st.session_state[SESSION_PAGE_COUNT] = result.get("pages", "-")
                st.session_state[SESSION_CHUNK_COUNT] = result["chunks"]
                st.session_state[SESSION_SIGNATURE] = signature

                for key in (
                    "quiz", "quiz_completed", "quiz_agent_message",
                    "summary_result", "reflection_result", "messages",
                ):
                    st.session_state.pop(key, None)

                st.success(t("up_success", lang))
            else:
                st.error(result["message"])

if st.session_state.get(SESSION_DOCUMENT):
    st.divider()
    show_document_info(
        t("up_current", lang),
        st.session_state[SESSION_DOCUMENT],
        st.session_state.get(SESSION_PAGE_COUNT, "-"),
        st.session_state.get(SESSION_CHUNK_COUNT, "-"),
    )
    st.caption(t("up_next", lang))
