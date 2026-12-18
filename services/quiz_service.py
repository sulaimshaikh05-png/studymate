import json
import logging

from rag.vector_store import VectorStore
from agents.ai_provider import AIProvider, friendly_error
from agents.messages import build_quiz_result_message
from agents.prompts import SAFETY_RULE, language_instruction

from config import QUIZ_PASS_PERCENTAGE

logger = logging.getLogger(__name__)

OPTION_LETTERS = ["A", "B", "C", "D"]

# Long quizzes are generated in parts of at most 25 questions so every model
# reply stays reliable. 100 questions => 4 parts (1-25, 26-50, 51-75, 76-100).
QUIZ_PART_SIZE = 25
QUIZ_MAX_QUESTIONS = 100
REVIEW_BATCH_SIZE = QUIZ_PART_SIZE


def plan_quiz_parts(num_questions, part_size=QUIZ_PART_SIZE):
    """Split ``num_questions`` into consecutive parts of at most ``part_size``."""
    total = max(int(num_questions), 1)
    parts = []
    start = 1
    while start <= total:
        end = min(start + part_size - 1, total)
        parts.append(
            {
                "part": len(parts) + 1,
                "start": start,
                "end": end,
                "count": end - start + 1,
            }
        )
        start = end + 1
    return parts


def _part_focus(part_no, parts_count):
    """What each part of a multi-part quiz should emphasise."""
    if parts_count <= 1:
        return (
            "Cover the whole document evenly: definitions, concepts, processes, "
            "relationships and applications."
        )
    if parts_count == 2:
        return [
            "Foundations and core concepts: definitions, overview and key processes.",
            "Advanced understanding: remaining processes, comparisons, applications and analysis.",
        ][part_no - 1]
    if parts_count == 3:
        return [
            "Foundations and core concepts: definitions, overview and basic processes.",
            "Detailed processes and mechanisms: steps, structures, functions and key facts.",
            "Advanced synthesis: comparisons, applications, analysis and exam-style reasoning.",
        ][part_no - 1]
    if part_no == 1:
        return (
            "Foundations: key definitions, basic concepts and the big-picture overview "
            "of the whole document."
        )
    if part_no == 2:
        return (
            "Core processes and mechanisms (first half): detailed steps, structures, "
            "functions and cause-effect relationships."
        )
    if part_no == parts_count - 1:
        return (
            "Core processes and mechanisms (last half): remaining details, quantitative "
            "or technical facts, comparisons and relationships between concepts."
        )
    if part_no == parts_count:
        return (
            "Advanced synthesis: comparisons, applications, analysis, common "
            "misconceptions and higher-order exam-style questions that connect ideas "
            "across the whole document."
        )
    return (
        "More detailed concepts, relationships, comparisons, applications and analysis "
        "drawn from across the whole document."
    )


# ==========================================================
# Quiz validation (module level so it is easy to test)
# ==========================================================
def validate_quiz(data, question_type="Mixed", num_questions=None):
    """
    Validate and normalise the quiz returned by the LLM.

    * accepts either a list or {"questions": [...]}
    * MCQ needs exactly 4 options, True / False exactly 2, Mixed either
    * the answer must be one of the option letters
    * extra questions beyond ``num_questions`` are dropped

    Raises:
        ValueError: when the quiz cannot be used.
    """
    if isinstance(data, dict):
        data = data.get("questions", data.get("quiz"))

    if not isinstance(data, list) or not data:
        raise ValueError("Quiz is not a valid list.")

    allowed_sizes = {
        "MCQ": {4},
        "True / False": {2},
    }.get(question_type, {2, 4})

    quiz = []

    for number, item in enumerate(data, start=1):

        if not isinstance(item, dict):
            raise ValueError(f"Question {number} is not an object.")

        for field in ("question", "options", "answer", "explanation"):
            if field not in item:
                raise ValueError(f"Question {number}: missing '{field}'.")

        options = item["options"]

        # accept a list of option strings too
        if isinstance(options, list):
            options = dict(zip(OPTION_LETTERS, options))

        if not isinstance(options, dict):
            raise ValueError(f"Question {number}: options must be an object.")

        options = {
            str(key).strip().upper()[:1]: str(value).strip()
            for key, value in options.items()
        }

        if len(options) not in allowed_sizes or any(
            key not in OPTION_LETTERS for key in options
        ):
            raise ValueError(
                f"Question {number}: expected {sorted(allowed_sizes)} options "
                f"labelled A-D."
            )

        answer = str(item["answer"]).strip().upper()[:1]

        if answer not in options:
            raise ValueError(f"Question {number}: answer '{answer}' is not an option.")

        quiz.append(
            {
                "question": str(item["question"]).strip(),
                "options": options,
                "answer": answer,
                "explanation": str(item["explanation"]).strip(),
            }
        )

    if num_questions:
        quiz = quiz[:num_questions]

    return quiz


class QuizService:

    def __init__(self, collection_name=None, vector_store=None, ai_provider=None):

        self.vector_store = vector_store or VectorStore(collection_name=collection_name)
        self.ai_provider = ai_provider or AIProvider()

    def generate_quiz(
        self,
        provider="auto",
        difficulty="Medium",
        question_type="Mixed",
        num_questions=5,
        language="English"
    ):
        """Generate a quiz from the uploaded notes.

        Quizzes longer than ``QUIZ_PART_SIZE`` (25) questions are generated as
        consecutive parts and returned together: ``quiz`` holds every question
        in order and ``parts`` describes the part boundaries, e.g. a 100
        question quiz has 4 parts: 1-25, 26-50, 51-75, 76-100.
        """

        try:

            # Evenly sampled text from the whole uploaded document
            context = self.vector_store.get_context()

            if not context["text"]:

                return {
                    "success": False,
                    "message": "No lecture notes found. Please upload a document first."
                }

            num_questions = max(1, min(int(num_questions), QUIZ_MAX_QUESTIONS))
            parts = plan_quiz_parts(num_questions)

            type_rule = {
                "MCQ": (
                    "Every question MUST be multiple choice with exactly 4 "
                    "options labelled A, B, C, D."
                ),
                "True / False": (
                    'Every question MUST be True / False with exactly 2 options: '
                    '"A": "True" and "B": "False".'
                ),
            }.get(
                question_type,
                "Mix multiple-choice questions (exactly 4 options A-D) and "
                'True / False questions (exactly 2 options: "A": "True", "B": "False").'
            )

            quiz = []
            used_questions = []

            for part in parts:

                prompt = self._build_quiz_prompt(
                    context_text=context["text"],
                    num_questions=num_questions,
                    parts=parts,
                    part=part,
                    difficulty=difficulty,
                    question_type=question_type,
                    type_rule=type_rule,
                    language=language,
                    used_questions=used_questions,
                )

                # One extra attempt for a whole part (provider hiccups, etc.)
                part_quiz = None
                last_error = None
                for attempt in range(2):
                    try:
                        part_quiz = self.ai_provider.invoke_json(
                            prompt,
                            validator=lambda data, expected=part["count"]: validate_quiz(
                                data, question_type, expected
                            ),
                            provider=provider,
                            task="quiz",
                        )
                        break
                    except Exception as error:
                        last_error = error
                        logger.warning(
                            "Quiz part %s/%s attempt %s failed: %s",
                            part["part"], len(parts), attempt + 1, error,
                        )

                if part_quiz is None:
                    raise last_error

                quiz.extend(part_quiz)
                used_questions.extend(item["question"] for item in part_quiz)

            if len(parts) > 1:
                deduped = []
                seen = set()
                for item in quiz:
                    norm = " ".join(str(item["question"]).lower().split())
                    if norm not in seen:
                        seen.add(norm)
                        deduped.append(item)
                quiz = deduped

            return {
                "success": True,
                "quiz": quiz,
                "parts": parts,
                "requested": num_questions,
            }

        except ValueError:

            return {
                "success": False,
                "message": "The AI returned an invalid quiz format. Please try again."
            }

        except Exception as e:

            return {
                "success": False,
                "message": friendly_error(e)
            }

    @staticmethod
    def _build_quiz_prompt(
        context_text,
        num_questions,
        parts,
        part,
        difficulty,
        question_type,
        type_rule,
        language,
        used_questions,
    ):
        parts_count = len(parts)
        part_no = part["part"]
        focus = _part_focus(part_no, parts_count)

        if parts_count > 1:
            part_line = (
                f"This is PART {part_no} OF {parts_count} of a {num_questions}-question quiz. "
                f"Write ONLY questions {part['start']} to {part['end']} "
                f"(EXACTLY {part['count']} questions) in this reply."
            )
        else:
            part_line = f"Generate exactly {num_questions} questions."

        avoid_block = ""
        if used_questions:
            listed = "\n".join(
                f"{number}. {text[:160]}"
                for number, text in enumerate(used_questions, start=1)
            )
            avoid_block = (
                "\nQUESTIONS ALREADY USED IN EARLIER PARTS "
                "(do NOT repeat or rephrase these):\n" + listed + "\n"
                "Every question in this reply must test a DIFFERENT fact or idea from "
                "every question listed above. Do not ask the same fact again with "
                "different wording.\n"
            )

        return f"""
You are StudyMate AI, an expert university examiner writing a high-quality quiz.

{part_line}
Generate a quiz ONLY from the lecture notes provided.
{SAFETY_RULE}

EXPERT QUALITY RULES

- Use ONLY the lecture notes. Never invent information.
- Part focus: {focus}
- Cover different facts and topics; never ask the same fact twice.
- Mix cognitive levels: about 30% recall, 40% understanding/application and 30% analysis or exam-style reasoning.
- Each question must have exactly ONE unambiguously correct answer.
- Distractors (wrong options) must be plausible but clearly incorrect.
- Vary the position of the correct answer across A, B, C and D, using each letter roughly equally (about 25% each).
- Keep each option short and parallel in length and grammar.
- Give a short explanation (max 30 words) of why the correct answer is right.
- Difficulty: {difficulty}
- Question Type: {question_type}
- {type_rule}
- {language_instruction(language)}
{avoid_block}
Return ONLY valid JSON: a list of {part['count']} question objects.
Do NOT use Markdown. Do NOT wrap the JSON inside ```json. Do NOT write any text before or after the JSON.

JSON FORMAT

[
  {{
    "question": "Question text",
    "options": {{
      "A": "Option A",
      "B": "Option B",
      "C": "Option C",
      "D": "Option D"
    }},
    "answer": "A",
    "explanation": "Short explanation."
  }}
]

LECTURE NOTES

{context_text}
"""

    @staticmethod
    def calculate_score(quiz, answers):
        """Calculate the final score and evaluation counts from stored answers."""
        total = len(quiz)
        answered = sum(
            1 for index in range(total) if answers.get(index) in (quiz[index].get("options") or {})
        )
        score = sum(
            1
            for index, question in enumerate(quiz)
            if answers.get(index) == question.get("answer")
        )
        unanswered = total - answered
        incorrect = total - score
        percentage = (score / total) * 100 if total else 0

        return {
            "score": score,
            "correct": score,
            "incorrect": incorrect,
            "answered": answered,
            "unanswered": unanswered,
            "total": total,
            "percentage": percentage,
            "status": "PASS" if percentage >= QUIZ_PASS_PERCENTAGE else "FAIL"
        }

    @classmethod
    def evaluate_locally(cls, quiz, answers):
        """Build an instant, ground-truth evaluation without calling an LLM."""
        score_result = cls.calculate_score(quiz, answers)
        items = []

        for index, question in enumerate(quiz):
            options = question.get("options") or {}
            user_letter = answers.get(index)
            correct_letter = question.get("answer")

            if user_letter and user_letter in options:
                your_answer = f"{user_letter}. {options[user_letter]}"
                status = "Correct" if user_letter == correct_letter else "Incorrect"
            else:
                your_answer = "Not answered"
                status = "Unanswered"

            correct_answer = f"{correct_letter}. {options.get(correct_letter, correct_letter)}"

            items.append({
                "question_number": index + 1,
                "question": question.get("question", ""),
                "status": status,
                "your_answer": your_answer,
                "correct_answer": correct_answer,
                "explanation": question.get("explanation", "No explanation available."),
            })

        return {
            "score_result": score_result,
            "questions": items,
        }

    @staticmethod
    def create_reflection_message(score_result, review=None):
        """Publish the Quiz Agent's result in the inter-agent protocol."""
        return build_quiz_result_message(score_result, review)

    QUESTION_FIELDS = {
        "question_number", "status", "your_answer",
        "correct_answer", "explanation"
    }
    REPORT_FIELDS = (
        "overall_performance", "strengths", "weak_areas",
        "topics_to_revise", "study_recommendations",
        "motivational_feedback", "estimated_readiness_level"
    )

    @staticmethod
    def _review_input(quiz, answers):
        """Build the review payload with 1-based question numbers."""
        review_input = []
        for index, question in enumerate(quiz):
            user_answer = answers.get(index)
            review_input.append({
                "question_number": index + 1,
                "question": question["question"],
                "options": question["options"],
                "your_answer": user_answer or "Not answered",
                "your_answer_text": (
                    question["options"].get(user_answer, "Not answered")
                    if user_answer else "Not answered"
                ),
                "correct_answer": question["answer"],
                "correct_answer_text": question["options"].get(
                    question["answer"], question["answer"]
                )
            })
        return review_input

    @staticmethod
    def _build_review_prompt(
        review_input,
        language="English",
        part_no=1,
        parts_count=1,
    ):
        """Prompt for reviewing one batch (<= 25) of questions.

        Single-batch quizzes also receive the overall learning report in
        the same reply. Long quizzes get their overall report from a
        separate final call after every batch has been reviewed.
        """
        include_report = parts_count <= 1
        part_line = ""
        if parts_count > 1:
            part_line = (
                f"This is PART {part_no} OF {parts_count} of the quiz review: "
                f"review ONLY questions {review_input[0]['question_number']} to "
                f"{review_input[-1]['question_number']} "
                f"(EXACTLY {len(review_input)} items).\n"
            )

        report_format = ""
        report_rule = ""
        if include_report:
            report_rule = (
                "- Also fill `overall_learning_report` with specific, encouraging "
                "feedback based on the student's answers.\n"
            )
            report_format = """,
  "overall_learning_report": {
    "overall_performance": "...",
    "strengths": "...",
    "weak_areas": "...",
    "topics_to_revise": "...",
    "study_recommendations": "...",
    "motivational_feedback": "...",
    "estimated_readiness_level": "..."
  }"""

        return f"""
You are StudyMate AI, an educational quiz review assistant.

{part_line}Review the supplied questions, student answers, options and correct answers.
Use the supplied answer text in `your_answer` and `correct_answer` (not only the
option letters). Keep the question order unchanged and return exactly one item
for every supplied question, using each supplied `question_number` unchanged.
Explain every answer in simple educational language. For incorrect answers,
explain why the student's answer is incorrect and clearly teach the correct concept.
For correct answers, briefly reinforce why the answer is right.
{SAFETY_RULE}
{language_instruction(language)} Keep the JSON keys in English.
{report_rule}
Return ONLY valid JSON. Do not use Markdown or add text outside the JSON.

JSON FORMAT
{{
  "questions": [
    {{
      "question_number": 1,
      "status": "Correct",
      "your_answer": "Answer text",
      "correct_answer": "Correct answer text",
      "explanation": "Simple educational explanation."
    }}
  ]{report_format}
}}

QUIZ REVIEW DATA
{json.dumps(review_input, ensure_ascii=False)}
"""

    @staticmethod
    def _build_report_prompt(digest, language="English"):
        """Prompt for the whole-quiz learning report after batched reviews."""
        return f"""
You are StudyMate AI, an educational study coach.

{SAFETY_RULE}
{language_instruction(language)} Keep the JSON keys in English.

Below is the student's complete quiz result, question by question. Write a
personal overall learning report for the WHOLE quiz using ONLY this result.

- overall_performance: 2-3 sentences evaluating the score, accuracy and consistency.
- strengths: specific concepts the student answered correctly.
- weak_areas: specific concepts the student missed.
- topics_to_revise: the concrete topics to revise first.
- study_recommendations: practical, actionable study steps.
- motivational_feedback: an encouraging, honest message.
- estimated_readiness_level: e.g. Needs foundation / Developing / Exam-ready with a reason.

Return ONLY valid JSON. Do not use Markdown or add text outside the JSON.

JSON FORMAT
{{
  "overall_learning_report": {{
    "overall_performance": "...",
    "strengths": "...",
    "weak_areas": "...",
    "topics_to_revise": "...",
    "study_recommendations": "...",
    "motivational_feedback": "...",
    "estimated_readiness_level": "..."
  }}
}}

QUIZ RESULT DATA
{json.dumps(digest, ensure_ascii=False)}
"""

    def review_quiz(self, quiz, answers, provider="auto", language="English"):
        """Generate one complete, structured review for the submitted quiz.

        Quizzes longer than ``REVIEW_BATCH_SIZE`` (25) questions are reviewed
        in consecutive batches so every model reply stays reliable (100
        questions = 4 batches of 25 + one whole-quiz learning report).
        """
        try:
            if not quiz:
                raise ValueError("No quiz to review.")

            review_input = self._review_input(quiz, answers)
            parts = plan_quiz_parts(len(review_input), part_size=REVIEW_BATCH_SIZE)

            # Short quiz: questions + overall report in one call (as before).
            if len(parts) == 1:
                prompt = self._build_review_prompt(review_input, language)
                review = self.ai_provider.invoke_json(
                    prompt,
                    validator=lambda data: self._validate_review(
                        data, len(review_input)
                    ),
                    provider=provider,
                    task="quiz",
                )
                self._apply_ground_truth(review, review_input)
                return {"success": True, "review": review}

            # Long quiz: review each part, then write the whole-quiz report.
            all_items = []
            digest = []
            for part in parts:
                batch = review_input[part["start"] - 1: part["end"]]
                prompt = self._build_review_prompt(
                    batch, language, part_no=part["part"], parts_count=len(parts)
                )
                part_review = self.ai_provider.invoke_json(
                    prompt,
                    validator=lambda data, expected=part["count"]: self._validate_review(
                        data, expected, require_report=False
                    ),
                    provider=provider,
                    task="quiz",
                )
                self._apply_ground_truth(part_review, batch)
                all_items.extend(part_review["questions"])

                for truth, reviewed in zip(batch, part_review["questions"]):
                    digest.append({
                        "question_number": truth["question_number"],
                        "question": str(truth["question"])[:160],
                        "status": reviewed["status"],
                        "your_answer": str(reviewed["your_answer"])[:90],
                        "correct_answer": str(reviewed["correct_answer"])[:90],
                        "explanation": str(reviewed.get("explanation", ""))[:200],
                    })

            report = self.ai_provider.invoke_json(
                self._build_report_prompt(digest, language),
                validator=self._validate_report,
                provider=provider,
                task="quiz",
            )

            return {
                "success": True,
                "review": {
                    "questions": all_items,
                    "overall_learning_report": report,
                },
            }

        except ValueError:
            return {
                "success": False,
                "message": "The AI returned an invalid quiz review format. Please try again."
            }
        except Exception as e:
            return {"success": False, "message": friendly_error(e)}

    @staticmethod
    def _apply_ground_truth(review, review_input):
        """
        Correct/Incorrect and the answer texts come from OUR scoring,
        never from the LLM, so the review can't contradict the score.
        """
        for item, truth in zip(review["questions"], review_input):
            is_correct = truth["your_answer"] == truth["correct_answer"]

            item["question_number"] = truth["question_number"]
            item["status"] = "Correct" if is_correct else "Incorrect"
            item["your_answer"] = (
                f"{truth['your_answer']}. {truth['your_answer_text']}"
                if truth["your_answer"] != "Not answered"
                else "Not answered"
            )
            item["correct_answer"] = (
                f"{truth['correct_answer']}. {truth['correct_answer_text']}"
            )

    @classmethod
    def _normalise_report(cls, report):
        """Validate a learning report and flatten list values for display."""
        if not isinstance(report, dict):
            raise ValueError("Quiz review is missing the overall learning report.")
        if not set(cls.REPORT_FIELDS).issubset(report):
            raise ValueError("Quiz review is missing report details.")

        # The UI renders these as text; models sometimes return lists
        for key in cls.REPORT_FIELDS:
            value = report[key]
            if isinstance(value, list):
                report[key] = "\n".join(f"- {v}" for v in value)

        return report

    @classmethod
    def _validate_review(cls, review, question_count, require_report=True):
        """Validate the minimum structure required by the review UI."""
        if not isinstance(review, dict):
            raise ValueError("Quiz review is not a valid object.")

        questions = review.get("questions")

        if not isinstance(questions, list) or len(questions) != question_count:
            raise ValueError("Quiz review does not contain every question.")

        for item in questions:
            if not isinstance(item, dict) or not cls.QUESTION_FIELDS.issubset(item):
                raise ValueError("Quiz review is missing question details.")

        if require_report:
            cls._normalise_report(review.get("overall_learning_report"))

        return review

    @classmethod
    def _validate_report(cls, data):
        """Validate the standalone overall report returned for a long quiz."""
        if not isinstance(data, dict):
            raise ValueError("Quiz review is not a valid object.")

        report = data.get("overall_learning_report", data)

        return cls._normalise_report(report)
