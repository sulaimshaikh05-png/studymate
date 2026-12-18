import streamlit as st

from services.reflection_service import ReflectionService
from utils.i18n import t
from utils.session import get_collection_name, get_language, get_provider, has_document

current_language = get_language()

st.title(t("ref_title", current_language))
st.caption(t("ref_caption", current_language))

provider = get_provider()

if not st.session_state.get("quiz_completed", False):
    st.info(t("ref_no_quiz", current_language))
    st.stop()

st.subheader(t("ref_latest", current_language))

c1, c2, c3, c4 = st.columns(4)
c1.metric(t("ref_m_questions", current_language), st.session_state.get("quiz_total", 0))
c2.metric(t("ref_m_correct", current_language), st.session_state.get("quiz_correct", 0))
c3.metric(t("ref_m_incorrect", current_language), st.session_state.get("quiz_wrong", 0))
c4.metric(t("ref_m_score", current_language), f"{st.session_state.get('quiz_percentage', 0):.0f}%")

st.write(f"**{t('ref_status', current_language)}:** {st.session_state.get('quiz_status', 'FAIL')}")

generate = st.button(
    t("ref_generate_btn", current_language),
    key="btn_generate_reflection",
    use_container_width=True,
)

if (
    not generate
    and st.session_state.get("reflection_result") is not None
    and st.session_state.get("reflection_language") != current_language
):
    st.session_state.pop("reflection_result", None)
    st.info(t("ref_lang_changed", current_language, lang=current_language))

if generate:
    if not has_document():
        st.error(t("sum_need_doc", current_language))
        st.stop()

    service = ReflectionService(collection_name=get_collection_name())
    with st.spinner(t("ref_spinner", current_language, lang=current_language)):
        result = service.generate_reflection(
            provider=provider,
            quiz_message=st.session_state.get("quiz_agent_message"),
            language=current_language,
        )

    st.session_state["reflection_result"] = result
    st.session_state["reflection_language"] = current_language

result = st.session_state.get("reflection_result")

if result:
    if result["success"]:
        st.success(t("ref_success", current_language))
        st.caption(f"{t('sum_out_lang', current_language)}: {result.get('language', current_language)}")
        with st.container(border=True):
            st.markdown(result["reflection"])

        st.download_button(
            t("ref_dl", current_language),
            data=result["reflection"],
            file_name=f"studymateai_reflection_{current_language.lower()}.md",
            mime="text/markdown",
            use_container_width=True,
        )
    else:
        st.error(result["message"])
