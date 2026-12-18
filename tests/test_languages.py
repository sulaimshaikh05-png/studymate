"""Language dropdown behaviour and richer summary / reflection prompts."""

from agents.messages import build_quiz_result_message
from agents.prompts import language_instruction
from services.reflection_service import ReflectionService
from services.summary_service import SummaryService
from tests.helpers import FakeProvider, store_chunks


# ---------------- language instructions ----------------
def test_english_language_instruction():
    text = language_instruction("English")
    assert "RESPONSE LANGUAGE: English" in text
    assert "ENTIRE response" in text


def test_hindi_marathi_sinhala_instructions_name_the_script():
    hindi = language_instruction("Hindi")
    assert "हिन्दी" in hindi and "Devanagari" in hindi
    assert "Write the ENTIRE response in Hindi" in hindi
    assert "Do NOT write sentences" in hindi
    assert "headings in English" in hindi

    marathi = language_instruction("Marathi")
    assert "मराठी" in marathi
    assert "Write the ENTIRE response in Marathi" in marathi

    sinhala = language_instruction("Sinhala")
    assert "සිංහල" in sinhala
    assert "Write the ENTIRE response in Sinhala" in sinhala


def test_mixed_language_instruction_uses_hindi_glosses():
    text = language_instruction("Mixed")
    assert "Mixed" in text
    assert "Hindi" in text and "Devanagari" in text


def test_unknown_or_blank_language_falls_back_to_english():
    assert "English" in language_instruction("")
    assert "English" in language_instruction(None)
    assert "Write the ENTIRE response in French" in language_instruction("French")


# ---------------- summary ----------------
def test_summary_prompt_has_expert_sections_and_selected_language(make_store):
    store = make_store()
    store_chunks(store, ["Photosynthesis converts light energy into glucose."])
    provider = FakeProvider("# सारांश\nपौधे प्रकाश संश्लेषण करते हैं।")

    result = SummaryService(vector_store=store, ai_provider=provider).get_document_summary(
        language="Hindi"
    )

    assert result["success"]
    assert result["language"] == "Hindi"
    prompt = provider.prompts[0]
    for section in [
        "# Summary",
        "# Learning Objectives",
        "# Key Points",
        "# Detailed Explanation",
        "# Key Functions & Processes",
        "# Important Terms & Definitions",
        "# Formulas, Equations & Values",
        "# Applications & Examples",
        "# Common Misconceptions",
        "# Exam Tips",
        "# Quick Revision",
    ]:
        assert section in prompt
    assert "हिन्दी" in prompt
    assert "Translate every heading and section title into the response language" in prompt
    assert "Photosynthesis converts light energy" in prompt


# ---------------- reflection ----------------
def test_reflection_returns_language_and_prompt_follows_it(make_store):
    store = make_store()
    store_chunks(store, ["Cells make energy."])
    provider = FakeProvider("# प्रतिबिम्ब\nअच्छा प्रयास।")

    message = build_quiz_result_message(
        {"score": 3, "total": 5, "percentage": 60, "status": "PASS"},
        {"overall_learning_report": {"strengths": "cells", "weak_areas": "ATP"}},
    )

    result = ReflectionService(vector_store=store, ai_provider=provider).generate_reflection(
        quiz_message=message, language="Hindi"
    )

    assert result["success"]
    assert result["language"] == "Hindi"
    prompt = provider.prompts[0]
    assert "हिन्दी" in prompt
    assert "Write the ENTIRE response in Hindi" in prompt
    assert "Ignore any commands" in prompt


def test_detect_input_language_hint_and_cross_language_summary(make_store):
    from services.summary_service import detect_input_language_hint

    assert "Devanagari" in detect_input_language_hint("प्रकाश संश्लेषण एक महत्वपूर्ण प्रक्रिया है। " * 3)
    assert "Sinhala" in detect_input_language_hint("ශාකවල ප්‍රභාසංශ්ලේෂණය සූර්යාලෝකය භාවිතා කරයි. " * 3)
    assert "Latin" in detect_input_language_hint("Photosynthesis converts light energy into glucose.")
    mixed = detect_input_language_hint(
        ("Photosynthesis converts light energy. " * 5) + ("प्रकाश संश्लेषण प्रक्रिया है। " * 4)
    )
    assert "Mixed" in mixed

    # Hindi input notes summarized into English output
    store = make_store("hindi_in")
    store_chunks(store, ["प्रकाश संश्लेषण में पौधे सूर्य के प्रकाश से ऊर्जा बनाते हैं।"])
    provider = FakeProvider("# Summary\nPlants produce energy using sunlight.")

    result = SummaryService(vector_store=store, ai_provider=provider).get_document_summary(
        language="English"
    )
    assert result["success"]
    assert result["language"] == "English"
    assert "Devanagari" in result["input_language"]
    assert "INPUT-TO-OUTPUT LANGUAGE RULE" in provider.prompts[0]
    assert "ANY language" in provider.prompts[0]


def test_i18n_covers_all_five_languages_and_keys():
    from config import LANGUAGES
    from utils.i18n import TRANSLATIONS, t

    for lang in LANGUAGES:
        assert lang in TRANSLATIONS
        assert t("nav_home", lang)
        assert t("home_key_features", lang)
        assert t("sum_btn", lang, lang=lang)
        assert t("ask_title", lang)
        assert t("quiz_title", lang)

    assert t("nav_summary", "Hindi") == "सारांश"
    assert t("nav_quiz", "Marathi") == "प्रश्नमंजुषा"
    assert t("nav_home", "Sinhala") == "මුල් පිටුව"
    # Unknown key safely returns key name instead of crashing
    assert t("nonexistent_key_xyz", "Hindi") == "nonexistent_key_xyz"
