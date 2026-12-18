import json

import pytest

from tests.helpers import FakeProvider, store_chunks
from services.quiz_service import (
    QUIZ_PART_SIZE,
    QuizService,
    plan_quiz_parts,
    validate_quiz,
)


def mcq(n=1, answer="B"):
    return {
        "question": f"Q{n}?",
        "options": {"A": "a", "B": "b", "C": "c", "D": "d"},
        "answer": answer,
        "explanation": "because",
    }


def tf(n=1):
    return {
        "question": f"TF{n}?",
        "options": {"A": "True", "B": "False"},
        "answer": "A",
        "explanation": "because",
    }


# ---------------- validation ----------------
def test_valid_mcq():
    assert validate_quiz([mcq()], "MCQ")[0]["answer"] == "B"


def test_true_false_questions_are_accepted():
    """Regression: the old validator demanded A-D for every question."""
    assert validate_quiz([tf()], "True / False")[0]["options"] == {"A": "True", "B": "False"}


def test_mixed_accepts_both_and_wrapped_object():
    assert len(validate_quiz({"questions": [mcq(), tf()]}, "Mixed")) == 2


def test_mcq_rejects_two_options():
    with pytest.raises(ValueError):
        validate_quiz([tf()], "MCQ")


def test_answer_must_be_an_option():
    with pytest.raises(ValueError):
        validate_quiz([mcq(answer="Z")], "MCQ")
    with pytest.raises(ValueError):
        validate_quiz([tf() | {"answer": "C"}], "Mixed")


def test_missing_field_and_bad_shape():
    bad = mcq()
    del bad["explanation"]

    with pytest.raises(ValueError):
        validate_quiz([bad])
    with pytest.raises(ValueError):
        validate_quiz("nope")
    with pytest.raises(ValueError):
        validate_quiz([])


def test_extra_questions_are_trimmed_and_answer_normalised():
    items = [mcq(i, answer="b") for i in range(8)]

    quiz = validate_quiz(items, "MCQ", num_questions=5)

    assert len(quiz) == 5
    assert quiz[0]["answer"] == "B"


# ---------------- scoring ----------------
def test_score_and_pass_fail():
    quiz = [mcq(i, "A") for i in range(4)]

    result = QuizService.calculate_score(quiz, {0: "A", 1: "A", 2: "B", 3: "C"})

    assert result["score"] == 2 and result["percentage"] == 50 and result["status"] == "PASS"
    assert QuizService.calculate_score(quiz, {})["status"] == "FAIL"
    assert QuizService.calculate_score([], {})["percentage"] == 0


# ---------------- generation / review ----------------
@pytest.fixture
def service(make_store):
    store = make_store()
    store_chunks(store, ["Cells make energy.", "Plants use light."])
    return store


def test_generate_quiz_end_to_end(service):
    provider = FakeProvider(reply="```json\n" + json.dumps([mcq(1), mcq(2)]) + "\n```")

    result = QuizService(vector_store=service, ai_provider=provider).generate_quiz(
        question_type="MCQ", num_questions=5
    )

    assert result["success"] and len(result["quiz"]) == 2
    assert "Cells make energy." in provider.prompts[0]


def test_generate_quiz_retries_after_invalid_reply(service):
    provider = FakeProvider(replies=["garbage", json.dumps([mcq(1)])])

    result = QuizService(vector_store=service, ai_provider=provider).generate_quiz(
        question_type="MCQ", num_questions=1
    )

    assert result["success"]


def test_generate_quiz_without_document(make_store):
    result = QuizService(
        vector_store=make_store("empty"), ai_provider=FakeProvider("[]")
    ).generate_quiz()

    assert not result["success"] and "upload" in result["message"].lower()


def test_review_status_comes_from_our_scoring_not_the_llm(service):
    quiz = validate_quiz([mcq(1, "A"), mcq(2, "B")], "MCQ")
    llm_review = {
        "questions": [
            # the LLM lies: claims Correct for a wrong answer
            {"question_number": 1, "status": "Correct", "your_answer": "x",
             "correct_answer": "y", "explanation": "e"},
            {"question_number": 2, "status": "Incorrect", "your_answer": "x",
             "correct_answer": "y", "explanation": "e"},
        ],
        "overall_learning_report": {
            k: ["a", "b"] if k == "strengths" else "text"
            for k in ["overall_performance", "strengths", "weak_areas",
                      "topics_to_revise", "study_recommendations",
                      "motivational_feedback", "estimated_readiness_level"]
        },
    }

    svc = QuizService(vector_store=service, ai_provider=FakeProvider(json.dumps(llm_review)))
    result = svc.review_quiz(quiz, {0: "C", 1: "B"})

    assert result["success"]
    items = result["review"]["questions"]
    assert items[0]["status"] == "Incorrect" and items[1]["status"] == "Correct"
    assert items[0]["your_answer"] == "C. c"
    assert items[0]["correct_answer"] == "A. a"
    # list values are flattened for display
    assert result["review"]["overall_learning_report"]["strengths"] == "- a\n- b"


def test_review_rejects_wrong_question_count(service):
    quiz = validate_quiz([mcq(1), mcq(2)], "MCQ")

    svc = QuizService(
        vector_store=service,
        ai_provider=FakeProvider(json.dumps({"questions": [], "overall_learning_report": {}})),
    )

    assert not svc.review_quiz(quiz, {0: "A", 1: "A"})["success"]


# ---------------- parts for long quizzes (up to 100 questions) ----------------
def test_plan_quiz_parts_splits_100_questions_into_four_parts():
    parts = plan_quiz_parts(100)

    assert [(p["part"], p["start"], p["end"], p["count"]) for p in parts] == [
        (1, 1, 25, 25),
        (2, 26, 50, 25),
        (3, 51, 75, 25),
        (4, 76, 100, 25),
    ]


def test_plan_quiz_parts_short_and_uneven_quizzes():
    assert plan_quiz_parts(5) == [{"part": 1, "start": 1, "end": 5, "count": 5}]
    assert [(p["start"], p["end"]) for p in plan_quiz_parts(30)] == [(1, 25), (26, 30)]


def test_generate_100_question_quiz_in_four_parts(service):
    """Each part asks the model for exactly 25 questions in its own range."""
    replies = [
        json.dumps([mcq(part * 25 + i) for i in range(1, 26)])
        for part in range(4)
    ]
    provider = FakeProvider(replies=replies)

    result = QuizService(vector_store=service, ai_provider=provider).generate_quiz(
        question_type="MCQ", num_questions=100, language="English"
    )

    assert result["success"]
    assert result["requested"] == 100
    assert len(result["quiz"]) == QUIZ_PART_SIZE * 4
    assert [(p["start"], p["end"]) for p in result["parts"]] == [
        (1, 25), (26, 50), (51, 75), (76, 100),
    ]

    prompts = provider.prompts
    assert len(prompts) == 4
    assert "PART 1 OF 4" in prompts[0] and "questions 1 to 25" in prompts[0]
    assert "PART 2 OF 4" in prompts[1] and "questions 26 to 50" in prompts[1]
    assert "PART 4 OF 4" in prompts[3] and "questions 76 to 100" in prompts[3]
    # Later parts are told which questions were already used.
    assert "QUESTIONS ALREADY USED IN EARLIER PARTS" in prompts[1]
    assert "Q1?" in prompts[1]
    assert "QUESTIONS ALREADY USED IN EARLIER PARTS" not in prompts[0]


def test_quiz_prompt_follows_selected_language(service):
    provider = FakeProvider(reply=json.dumps([mcq(1)]))

    QuizService(vector_store=service, ai_provider=provider).generate_quiz(
        question_type="MCQ", num_questions=1, language="Marathi"
    )

    prompt = provider.prompts[0]
    assert "मराठी" in prompt
    assert "Write the ENTIRE response in Marathi" in prompt


# ---------------- batched review for long quizzes ----------------
def _review_batch(start_number, count, report=None):
    batch = {
        "questions": [
            {
                "question_number": number,
                "status": "Incorrect",  # deliberately wrong: our scoring must win
                "your_answer": "x",
                "correct_answer": "y",
                "explanation": "because",
            }
            for number in range(start_number, start_number + count)
        ]
    }
    if report is not None:
        batch["overall_learning_report"] = report
    return batch


REPORT = {
    k: (["a", "b"] if k == "strengths" else "text")
    for k in [
        "overall_performance", "strengths", "weak_areas", "topics_to_revise",
        "study_recommendations", "motivational_feedback",
        "estimated_readiness_level",
    ]
}


def test_review_of_long_quiz_is_generated_in_parts_then_one_report(service):
    quiz = validate_quiz([mcq(i, "A") for i in range(1, 31)], "MCQ")
    # Answer the first 20 correctly and the rest incorrectly.
    answers = {i: ("A" if i < 20 else "B") for i in range(30)}

    provider = FakeProvider(replies=[
        json.dumps(_review_batch(1, 25)),
        json.dumps(_review_batch(26, 5)),
        json.dumps({"overall_learning_report": REPORT}),
    ])

    result = QuizService(vector_store=service, ai_provider=provider).review_quiz(
        quiz, answers, language="Hindi"
    )

    assert result["success"]
    review = result["review"]
    assert len(review["questions"]) == 30
    assert [q["question_number"] for q in review["questions"]] == list(range(1, 31))
    assert [q["status"] for q in review["questions"]] == (
        ["Correct"] * 20 + ["Incorrect"] * 10
    )
    assert review["questions"][0]["your_answer"] == "A. a"
    assert review["questions"][-1]["your_answer"] == "B. b"
    # List values in the report are flattened for display.
    assert review["overall_learning_report"]["strengths"] == "- a\n- b"

    prompts = provider.prompts
    assert len(prompts) == 3
    assert "PART 1 OF 2" in prompts[0] and "questions 1 to 25" in prompts[0]
    assert "PART 2 OF 2" in prompts[1] and "questions 26 to 30" in prompts[1]
    format_section = prompts[0].split("JSON FORMAT")[1].split("QUIZ REVIEW DATA")[0]
    assert "overall_learning_report" not in format_section
    # The final call asks for the whole-quiz report using our ground-truth status.
    assert "QUIZ RESULT DATA" in prompts[2]
    assert '"status": "Correct"' in prompts[2]
    assert '"status": "Incorrect"' in prompts[2]
    # Review prompts honour the selected language.
    assert "हिन्दी" in prompts[0]
    assert "हिन्दी" in prompts[2]


# ---------------- local evaluation & score counts ----------------
def test_calculate_score_includes_evaluation_counts():
    quiz = [mcq(1, "A"), mcq(2, "B"), mcq(3, "C"), mcq(4, "D")]

    result = QuizService.calculate_score(quiz, {0: "A", 1: "C", 2: "C"})

    assert result["score"] == 2
    assert result["correct"] == 2
    assert result["incorrect"] == 2
    assert result["answered"] == 3
    assert result["unanswered"] == 1
    assert result["total"] == 4
    assert result["percentage"] == 50
    assert result["status"] == "PASS"


def test_evaluate_locally_produces_ground_truth_review():
    quiz = validate_quiz([mcq(1, "A"), mcq(2, "B")], "MCQ")

    evaluation = QuizService.evaluate_locally(quiz, {0: "A"})

    assert evaluation["score_result"]["score"] == 1
    assert evaluation["score_result"]["unanswered"] == 1
    items = evaluation["questions"]
    assert items[0]["status"] == "Correct"
    assert items[0]["your_answer"] == "A. a"
    assert items[0]["correct_answer"] == "A. a"
    assert items[0]["explanation"] == "because"
    assert items[1]["status"] == "Unanswered"
    assert items[1]["your_answer"] == "Not answered"
    assert items[1]["correct_answer"] == "B. b"


def test_generate_quiz_deduplicates_exact_repeats_across_parts(service):
    replies = [
        json.dumps([mcq(i) for i in range(1, 26)]),
        # Part 2 repeats Q1? once, plus 4 unique questions
        json.dumps([mcq(1), mcq(26), mcq(27), mcq(28), mcq(29)]),
    ]
    provider = FakeProvider(replies=replies)

    result = QuizService(vector_store=service, ai_provider=provider).generate_quiz(
        question_type="MCQ", num_questions=30
    )

    assert result["success"]
    questions = [q["question"] for q in result["quiz"]]
    assert len(questions) == 29
    assert questions.count("Q1?") == 1
