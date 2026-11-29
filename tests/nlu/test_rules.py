"""Keyword-rules understanding and the language a first message gives away."""

from app.config import get_settings
from app.nlu import RulesNLU, get_nlu
from app.nlu.language import detected_language, script_language

LANGS = ["hi", "en", "gu", "mr", "ta", "te"]
PURPOSE = [
    {"id": "term", "hi": "मशीन या सामान", "en": "Machine/equipment"},
    {"id": "working_capital", "hi": "माल और रोज़ का खर्च", "en": "Stock & running cost"},
    {"id": "composite", "hi": "दोनों", "en": "Both"},
]


def test_rules_is_the_default_provider():
    assert isinstance(get_nlu(get_settings()), RulesNLU)


def test_an_exact_title_in_any_language_matches():
    nlu = RulesNLU()
    assert nlu.match("q2_purpose", PURPOSE, "मशीन या सामान", "gu").answer_id == "term"
    assert nlu.match("q2_purpose", PURPOSE, "both", "hi").answer_id == "composite"
    assert nlu.match("q2_purpose", PURPOSE, "working capital", "en").answer_id == "working_capital"


def test_a_title_inside_a_sentence_matches_when_only_one_answer_fits():
    nlu = RulesNLU()
    match = nlu.match("q2_purpose", PURPOSE, "मुझे दोनों के लिए चाहिए", "hi")
    assert match.answer_id == "composite" and match.confidence < 1


def test_two_answers_in_one_sentence_are_unknown():
    assert RulesNLU().match("q2_purpose", PURPOSE, "मशीन या सामान, या दोनों", "hi") is None


def test_an_amount_step_uses_the_number_parser():
    match = RulesNLU().match("q3_amount", [{"id": "amount", "kind": "amount"}], "200000 chahiye", "hi")
    assert (match.answer_id, match.value) == ("amount", 200000)


def test_scripts_that_belong_to_one_language_are_detected():
    assert script_language("નમસ્તે", LANGS) == "gu"
    assert script_language("வணக்கம்", LANGS) == "ta"
    assert script_language("నమస్కారం", LANGS) == "te"


def test_devanagari_and_latin_are_not_certain():
    assert script_language("नमस्ते", LANGS) is None
    assert script_language("namaste", LANGS) is None


def test_the_language_speech_to_text_heard_wins():
    assert detected_language("namaste", "mr", LANGS) == "mr"
    assert detected_language("namaste", "hi-IN", LANGS) == "hi"
    assert detected_language("namaste", "fr", LANGS) is None
