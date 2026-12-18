import json

from rag.vector_store import VectorStore
from agents.ai_provider import AIProvider, friendly_error
from agents.messages import QuizResultMessage
from agents.prompts import SAFETY_RULE, language_instruction


class ReflectionService:

    def __init__(self, collection_name=None, vector_store=None, ai_provider=None):
        self.vector_store = vector_store or VectorStore(collection_name=collection_name)
        self.ai_provider = ai_provider or AIProvider()

    def generate_reflection(
        self,
        provider="auto",
        quiz_message=None,
        language="English"
    ):

        try:

            if not isinstance(quiz_message, QuizResultMessage):
                return {
                    "success": False,
                    "message": "No QuizResultMessage was provided by the Quiz Agent."
                }

            context = self.vector_store.get_context()

            if not context["text"]:

                return {
                    "success": False,
                    "message": "No lecture notes found. Please upload a document first."
                }

            prompt = f"""
You are an intelligent AI Study Coach.
{SAFETY_RULE}
{language_instruction(language)}

The Quiz Agent has sent the following structured message. Use it directly;
do not recalculate the score or rebuild the quiz analysis:

{json.dumps(quiz_message.to_dict(), ensure_ascii=False)}

Analyze the following lecture notes in light of that message.

Generate a personalized learning reflection using the following format.

# Learning Reflection

## Overall Performance
Write a short paragraph evaluating the student's understanding.

## Strengths
- Point 1
- Point 2
- Point 3

## Weak Areas
- Point 1
- Point 2
- Point 3

## Topics to Revise
- Topic 1
- Topic 2
- Topic 3

## Study Recommendations
Provide practical study tips to improve understanding.

## Motivation
Write a short motivational message.

Lecture Notes:

{context["text"]}
"""

            reflection = self.ai_provider.invoke(
                prompt, provider=provider, task="reflection"
            )

            return {
                "success": True,
                "reflection": reflection,
                "language": language
            }

        except Exception as e:

            return {
                "success": False,
                "message": friendly_error(e)
            }
