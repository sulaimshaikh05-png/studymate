import html
import math
import uuid

import streamlit as st

from config import QUIZ_PASS_PERCENTAGE
from services.quiz_service import QUIZ_MAX_QUESTIONS, QUIZ_PART_SIZE, QuizService
from utils.i18n import t
from utils.session import get_collection_name, get_language, get_provider, has_document

PRESET_COUNTS = (5, 10, 15, 20, 25, 50, 100)

current_language = get_language()

st.title(t("quiz_title", current_language))
st.caption(t("quiz_caption", current_language))

if not has_document():
    st.info(t("quiz_need_doc", current_language))
    st.stop()

provider = get_provider()

QUIZ_DEFAULTS = {
    "quiz": None,
    "quiz_id": None,
    "quiz_parts": [],
    "quiz_language": "English",
    "quiz_difficulty": "Medium",
    "quiz_question_type": "Mixed",
    "quiz_notice": None,
    "quiz_part_index": 0,
    "score": 0,
    "answers": {},
    "local_evaluation": None,
    "current_quiz_review": None,
    "review_error": None,
    "quiz_submitted": False,
}

for key, value in QUIZ_DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = value

LATEST_QUIZ_DEFAULTS = {
    "quiz_completed": False,
    "quiz_score": None,
    "quiz_total": None,
    "quiz_correct": None,
    "quiz_wrong": None,
    "quiz_percentage": None,
    "quiz_status": None,
    "quiz_review": None,
    "quiz_overall_performance_summary": None,
    "quiz_agent_message": None,
}

for key, value in LATEST_QUIZ_DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = value

if "quiz_num_questions_input" not in st.session_state:
    st.session_state["quiz_num_questions_input"] = 10


def _get_service():
    """Lazy-init QuizService only when generating or running AI review."""
    return QuizService(collection_name=get_collection_name())


def reset_quiz():
    """Clear the active quiz so the user can configure a new evaluation."""
    for key, value in QUIZ_DEFAULTS.items():
        st.session_state[key] = list(value) if isinstance(value, list) else (
            dict(value) if isinstance(value, dict) else value
        )


def retake_quiz():
    """Keep the generated questions and clear answers to retry the evaluation."""
    st.session_state.quiz_id = uuid.uuid4().hex[:8]
    st.session_state.quiz_part_index = 0
    st.session_state.score = 0
    st.session_state.answers = {}
    st.session_state.local_evaluation = None
    st.session_state.current_quiz_review = None
    st.session_state.review_error = None
    st.session_state.quiz_submitted = False


def _store_latest_quiz(score_result, review=None):
    """Persist the latest completed evaluation for the Reflection page."""
    st.session_state.quiz_completed = True
    st.session_state.quiz_score = score_result["score"]
    st.session_state.quiz_total = score_result["total"]
    st.session_state.quiz_correct = score_result["score"]
    st.session_state.quiz_wrong = score_result["total"] - score_result["score"]
    st.session_state.quiz_percentage = score_result["percentage"]
    st.session_state.quiz_status = score_result["status"]
    st.session_state.quiz_review = review
    st.session_state.quiz_overall_performance_summary = (
        review.get("overall_learning_report", {}).get("overall_performance")
        if review
        else None
    )
    st.session_state.quiz_agent_message = QuizService.create_reflection_message(
        score_result, review
    )
    st.session_state.pop("reflection_result", None)


def _sync_answers(quiz, quiz_id):
    """Read current radio selections directly so counts are never stale."""
    answers = {}
    for idx in range(len(quiz)):
        widget_key = f"radio_{quiz_id}_{idx}"
        if widget_key in st.session_state:
            choice = st.session_state[widget_key]
            if choice:
                answers[idx] = choice[0]
        elif idx in st.session_state.answers:
            answers[idx] = st.session_state.answers[idx]
    st.session_state.answers = answers
    return answers


def submit_quiz(run_ai_review=True):
    """Evaluate locally first (instant ground truth), then attach AI review."""
    quiz = st.session_state.quiz
    answers = dict(st.session_state.answers)

    local_eval = QuizService.evaluate_locally(quiz, answers)
    score_result = local_eval["score_result"]

    st.session_state.score = score_result["score"]
    st.session_state.local_evaluation = local_eval
    st.session_state.quiz_submitted = True

    if not run_ai_review:
        st.session_state.current_quiz_review = None
        st.session_state.review_error = None
        _store_latest_quiz(score_result)
        return

    with st.spinner("Evaluating your quiz and preparing your learning report..."):
        result = _get_service().review_quiz(
            quiz,
            answers,
            provider=provider,
            language=current_language,
        )

    if result["success"]:
        st.session_state.current_quiz_review = result["review"]
        st.session_state.review_error = None
        _store_latest_quiz(score_result, result["review"])
    else:
        st.session_state.current_quiz_review = None
        st.session_state.review_error = result["message"]
        _store_latest_quiz(score_result)


def build_evaluation_markdown(score_result, review_items, report=None):
    """Export a clean Markdown evaluation report with score and explanations."""
    lines = [
        "# studymateai Quiz Evaluation",
        "",
        f"- **Score:** {score_result['score']} / {score_result['total']}",
        f"- **Accuracy:** {score_result['percentage']:.0f}%",
        f"- **Correct:** {score_result['correct']}",
        f"- **Incorrect:** {score_result['incorrect']}",
        f"- **Result:** {score_result['status']}",
        "",
        "## Question-by-Question Review",
        "",
    ]

    for item in review_items:
        lines.append(f"### Question {item['question_number']} — {item['status']}")
        if item.get("question"):
            lines.append(f"**Question:** {item['question']}")
        lines += [
            f"**Your Answer:** {item['your_answer']}",
            f"**Correct Answer:** {item['correct_answer']}",
            f"**Explanation:** {item['explanation']}",
            "",
        ]

    if report:
        lines += ["## Overall Learning Report", ""]
        for key, value in report.items():
            lines.append(f"- **{key.replace('_', ' ').title()}:** {value}")
        lines.append("")

    return "\n".join(lines)


def _format_unanswered(unanswered_nums):
    if not unanswered_nums:
        return ""
    shown = ", ".join(f"Q{n}" for n in unanswered_nums[:12])
    extra = len(unanswered_nums) - 12
    return f"{shown} (+{extra} more)" if extra > 0 else shown


# ==========================================================
# 1. Setup screen (no active quiz)
# ==========================================================
if not st.session_state.quiz:
    with st.container(border=True):
        st.subheader(t("quiz_setup_title", current_language))
        st.write(t("quiz_setup_desc", current_language))

        st.markdown(f"**{t('quiz_quick_counts', current_language)}**")
        preset_cols = st.columns(len(PRESET_COUNTS))
        for col, count in zip(preset_cols, PRESET_COUNTS):
            with col:
                if st.button(
                    str(count),
                    key=f"preset_q_{count}",
                    use_container_width=True,
                ):
                    st.session_state["quiz_num_questions_input"] = count
                    st.rerun()

        c1, c2, c3 = st.columns([1.4, 1, 1])
        with c1:
            st.markdown(f"**{t('quiz_num_label', current_language)}**")
            num_questions = st.number_input(
                "Number of questions",
                min_value=1,
                max_value=QUIZ_MAX_QUESTIONS,
                step=1,
                key="quiz_num_questions_input",
                label_visibility="collapsed",
            )
        with c2:
            st.markdown(f"**{t('quiz_difficulty', current_language)}**")
            difficulty = st.selectbox(
                "Difficulty",
                ["Easy", "Medium", "Hard"],
                index=1,
                key="_quiz_difficulty_input",
                label_visibility="collapsed",
            )
        with c3:
            st.markdown(f"**{t('quiz_type', current_language)}**")
            question_type = st.selectbox(
                "Question Type",
                ["MCQ", "True / False", "Mixed"],
                index=2,
                key="_quiz_type_input",
                label_visibility="collapsed",
            )

        num_questions = int(num_questions)
        pass_needed = max(1, math.ceil(num_questions * QUIZ_PASS_PERCENTAGE / 100))
        batch_count = math.ceil(num_questions / QUIZ_PART_SIZE)
        batch_label = "1 batch" if batch_count == 1 else f"{batch_count} batches"

        st.markdown(
            f"""
            <div class="sm-quiz-banner">
              <span class="sm-badge sm-badge-blue">{num_questions} Q</span>
              <span class="sm-badge sm-badge-green">Pass: {QUIZ_PASS_PERCENTAGE}% (≥{pass_needed})</span>
              <span class="sm-badge sm-badge-gray">{html.escape(difficulty)}</span>
              <span class="sm-badge sm-badge-gray">{html.escape(question_type)}</span>
              <span class="sm-badge sm-badge-indigo">🌐 {html.escape(current_language)}</span>
              <div style="margin-top:8px;font-size:0.88rem;color:#334155;">
                {batch_label} · ~{max(4, batch_count * 6)}–{max(10, batch_count * 15)}s
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        generate_clicked = st.button(
            t("quiz_generate_btn", current_language, n=num_questions),
            key="btn_generate_quiz",
            type="primary",
            use_container_width=True,
        )

    if generate_clicked:
        with st.spinner(
            t(
                "quiz_generating",
                current_language,
                n=num_questions,
                diff=difficulty.lower(),
                lang=current_language,
            )
        ):
            result = _get_service().generate_quiz(
                provider=provider,
                difficulty=difficulty,
                question_type=question_type,
                num_questions=num_questions,
                language=current_language,
            )

        if result["success"]:
            reset_quiz()
            st.session_state.quiz = result["quiz"]
            st.session_state.quiz_id = uuid.uuid4().hex[:8]
            st.session_state.quiz_parts = result.get("parts", [])
            st.session_state.quiz_language = current_language
            st.session_state.quiz_difficulty = difficulty
            st.session_state.quiz_question_type = question_type

            if len(result["quiz"]) < num_questions:
                st.session_state.quiz_notice = (
                    f"Generated {len(result['quiz'])} of {num_questions} requested questions."
                )
            st.rerun()
        else:
            st.error(result["message"])

    st.stop()


# ==========================================================
# Shared active quiz values & compact sidebar status
# ==========================================================
quiz = st.session_state.quiz
quiz_id = st.session_state.quiz_id
total = len(quiz)
answers = (
    st.session_state.answers
    if st.session_state.quiz_submitted
    else _sync_answers(quiz, quiz_id)
)

with st.sidebar:
    st.subheader(t("quiz_progress_title", current_language))
    st.metric(t("quiz_metric_eval", current_language), total)
    st.caption(
        f"**{len(answers)} / {total}** · "
        f"{st.session_state.quiz_difficulty} · {st.session_state.quiz_question_type}"
    )
    if st.button(t("quiz_new_btn", current_language), key="btn_quiz_new_sidebar", use_container_width=True):
        reset_quiz()
        st.rerun()


# ==========================================================
# 2. Results & Evaluation screen
# ==========================================================
if st.session_state.quiz_submitted:
    local_eval = st.session_state.local_evaluation or QuizService.evaluate_locally(quiz, answers)
    score_result = local_eval["score_result"]
    percentage = score_result["percentage"]
    passed = score_result["status"] == "PASS"

    st.header(t("quiz_results_title", current_language))

    banner_cls = "sm-quiz-pass" if passed else "sm-quiz-fail"
    banner_key = "quiz_pass_banner" if passed else "quiz_fail_banner"
    banner_text = t(
        banner_key,
        current_language,
        score=score_result["score"],
        total=score_result["total"],
        pct=percentage,
        mark=QUIZ_PASS_PERCENTAGE,
    )
    banner_icon = "✅" if passed else "❌"
    st.markdown(
        f'<div class="{banner_cls}">{banner_icon} {html.escape(banner_text)}</div>',
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(t("quiz_m_evaluated", current_language), score_result["total"])
    k2.metric(t("quiz_m_correct", current_language), score_result["correct"])
    k3.metric(t("quiz_m_incorrect", current_language), score_result["incorrect"])
    k4.metric(t("quiz_m_accuracy", current_language), f"{percentage:.0f}%")

    st.progress(min(max(percentage / 100, 0.0), 1.0))

    ai_review = st.session_state.current_quiz_review
    local_by_num = {item["question_number"]: item for item in local_eval["questions"]}

    if ai_review:
        review_items = []
        for item in ai_review["questions"]:
            base = local_by_num.get(item["question_number"], {})
            review_items.append({
                "question_number": item["question_number"],
                "question": base.get("question", ""),
                "status": base.get("status", item["status"]),
                "your_answer": base.get("your_answer", item["your_answer"]),
                "correct_answer": base.get("correct_answer", item["correct_answer"]),
                "explanation": item.get("explanation") or base.get("explanation", ""),
            })
        report = ai_review.get("overall_learning_report")
    else:
        review_items = local_eval["questions"]
        report = None

    if st.session_state.review_error:
        st.warning(st.session_state.review_error)
        if st.button(t("quiz_retry_ai", current_language), use_container_width=True):
            submit_quiz(run_ai_review=True)
            st.rerun()

    st.subheader(t("quiz_review_title", current_language))
    filter_all = t("quiz_filter_all", current_language)
    filter_wrong = t("quiz_filter_wrong", current_language)
    filter_correct = t("quiz_filter_correct", current_language)
    filter_choice = st.radio(
        "Filter questions",
        [filter_all, filter_wrong, filter_correct],
        horizontal=True,
        label_visibility="collapsed",
    )

    if filter_choice == filter_wrong:
        shown_items = [item for item in review_items if item["status"] != "Correct"]
    elif filter_choice == filter_correct:
        shown_items = [item for item in review_items if item["status"] == "Correct"]
    else:
        shown_items = review_items

    if not shown_items:
        st.info(t("quiz_filter_empty", current_language))
    else:
        for item in shown_items:
            is_correct = item["status"] == "Correct"
            badge = f"✅ {t('quiz_m_correct', current_language)}" if is_correct else f"❌ {t('quiz_m_incorrect', current_language)}"
            with st.expander(
                f"Q{item['question_number']} — {badge}",
                expanded=(not is_correct and len(shown_items) <= 15),
            ):
                if item.get("question"):
                    st.markdown(f"**{item['question']}**")
                st.write(f"**{t('quiz_your_ans', current_language)}:** {item['your_answer']}")
                st.write(f"**{t('quiz_correct_ans', current_language)}:** {item['correct_answer']}")
                st.write(f"**{t('quiz_explanation', current_language)}:** {item['explanation']}")

    if report:
        st.subheader(t("quiz_report_title", current_language))
        with st.container(border=True):
            for title, key in [
                ("Overall Performance", "overall_performance"),
                ("Strengths", "strengths"),
                ("Weak Areas", "weak_areas"),
                ("Topics To Revise", "topics_to_revise"),
                ("Study Recommendations", "study_recommendations"),
                ("Motivational Feedback", "motivational_feedback"),
                ("Estimated Readiness Level", "estimated_readiness_level"),
            ]:
                if report.get(key):
                    st.markdown(f"**{title}:** {report[key]}")

    st.divider()
    ac1, ac2, ac3 = st.columns(3)
    with ac1:
        st.download_button(
            t("quiz_dl_eval", current_language),
            data=build_evaluation_markdown(score_result, review_items, report),
            file_name="studymateai_quiz_evaluation.md",
            mime="text/markdown",
            use_container_width=True,
        )
    with ac2:
        if st.button(t("quiz_retake", current_language), key="btn_quiz_retake_results", use_container_width=True):
            retake_quiz()
            st.rerun()
    with ac3:
        if st.button(t("quiz_new_btn", current_language), key="btn_quiz_new_results", use_container_width=True):
            reset_quiz()
            st.rerun()

    st.stop()


# ==========================================================
# 3. Active quiz screen (all questions in current part)
# ==========================================================
if st.session_state.get("quiz_notice"):
    st.warning(st.session_state.quiz_notice)

num_parts = max(1, math.ceil(total / QUIZ_PART_SIZE))
part_idx = min(max(int(st.session_state.quiz_part_index), 0), num_parts - 1)
start_idx = part_idx * QUIZ_PART_SIZE
end_idx = min(start_idx + QUIZ_PART_SIZE, total)

answered_count = len(answers)
st.progress(answered_count / total if total else 0.0)

header_bits = [f"**{total}** Q"]
if num_parts > 1:
    header_bits.append(f"Part {part_idx + 1}/{num_parts} (Q{start_idx + 1}–Q{end_idx})")
header_bits.append(f"**{answered_count} / {total}**")
st.markdown(" · ".join(header_bits))

if num_parts > 1:
    part_labels = [
        f"Part {p + 1} (Q{p * QUIZ_PART_SIZE + 1}–Q{min((p + 1) * QUIZ_PART_SIZE, total)})"
        for p in range(num_parts)
    ]
    chosen_part = st.selectbox(
        t("quiz_jump_part", current_language),
        options=list(range(num_parts)),
        index=part_idx,
        format_func=lambda p: part_labels[p],
    )
    if chosen_part != part_idx:
        st.session_state.quiz_part_index = chosen_part
        st.rerun()

for idx in range(start_idx, end_idx):
    q = quiz[idx]
    letters = list(q["options"].keys())
    options = [f"{letter}. {q['options'][letter]}" for letter in letters]
    saved_answer = answers.get(idx)

    with st.container(border=True):
        st.markdown(f"**Q{idx + 1}.** {q['question']}")
        selected = st.radio(
            f"Answer for Q{idx + 1}",
            options,
            index=letters.index(saved_answer) if saved_answer in letters else None,
            key=f"radio_{quiz_id}_{idx}",
            label_visibility="collapsed",
        )
        if selected:
            st.session_state.answers[idx] = selected[0]

answers = _sync_answers(quiz, quiz_id)
unanswered_nums = [idx + 1 for idx in range(total) if idx not in answers]
all_answered = len(unanswered_nums) == 0

if num_parts > 1:
    nav1, nav2 = st.columns(2)
    with nav1:
        if st.button(t("quiz_prev_part", current_language), disabled=part_idx == 0, use_container_width=True):
            st.session_state.quiz_part_index = part_idx - 1
            st.rerun()
    with nav2:
        if st.button(t("quiz_next_part", current_language), disabled=part_idx >= num_parts - 1, use_container_width=True):
            st.session_state.quiz_part_index = part_idx + 1
            st.rerun()

st.divider()
if not all_answered:
    st.caption(
        t(
            "quiz_remaining",
            current_language,
            left=len(unanswered_nums),
            list=_format_unanswered(unanswered_nums),
        )
    )

sub1, sub2 = st.columns([2, 1])
with sub1:
    submit_clicked = st.button(
        t("quiz_submit_btn", current_language, done=len(answers), total=total),
        key="btn_quiz_submit",
        type="primary",
        disabled=not all_answered,
        use_container_width=True,
    )
with sub2:
    if st.button(t("quiz_clear_btn", current_language), key="btn_quiz_clear_answers", use_container_width=True):
        retake_quiz()
        st.rerun()

if submit_clicked:
    submit_quiz(run_ai_review=True)
    st.rerun()
