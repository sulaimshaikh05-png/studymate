from agents.messages import build_quiz_result_message


def test_message_built_from_score_and_review():
    score = {"score": 3, "total": 5, "percentage": 60.0, "status": "PASS"}
    review = {"overall_learning_report": {
        "topics_to_revise": "- Embeddings\n- Chunking",
        "strengths": "RAG basics",
        "study_recommendations": "Practice more.",
    }}

    message = build_quiz_result_message(score, review)

    assert message.correct_answers == 3 and message.wrong_answers == 2
    assert message.weak_topics == ["Embeddings", "Chunking"]
    assert message.to_dict()["message_type"] == "quiz_result"


def test_message_without_review_has_default_recommendation():
    message = build_quiz_result_message({"score": 0, "total": 5, "percentage": 0, "status": "FAIL"})

    assert message.weak_topics == [] and "Review" in message.recommendation
