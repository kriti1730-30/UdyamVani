"""The conversation engine with ENABLE_LANE_A on: S0 entry paths, understanding, global commands,
re-asks, read-backs, resuming after a break."""

import pytest
from sqlmodel import select

from app import config
from app.channels import InboundMessage
from app.content import get_content
from app.db import session_scope
from app.engine import handle
from app.models import User
from app.speech.base import Transcript

LANGS = ["hi", "en", "gu", "mr", "ta", "te"]


@pytest.fixture(autouse=True)
def lane_a(monkeypatch, database):
    monkeypatch.setenv("ENABLE_LANE_A", "true")
    config.get_settings.cache_clear()


class HeardSTT:
    """Speech-to-text that reports the language it heard."""

    def __init__(self, text, language):
        self.text, self.language = text, language

    def transcribe(self, wav, lang_hint=None):
        return Transcript(text=self.text, language=self.language, confidence=0.9)


class Chat:
    def __init__(self, key="session-a1"):
        self.key = key

    def send(self, text=None, reply=None, voice=None, file=None, stt=None):
        inbound = InboundMessage(channel="web", user_key=self.key, type="text", text=text)
        if reply:
            inbound.type, inbound.reply_id = "interactive", reply
        if voice is not None:
            inbound.type, inbound.media, inbound.voice = "audio", voice.encode("utf-8"), True
        if file:
            inbound.type, inbound.media, inbound.mime_type = "document", b"SIMULATED", "application/pdf"
        return handle(inbound, stt=stt)

    def parts(self, **kw):
        return [p for r in self.send(**kw) for p in r.parts]

    def to_q1(self, lang="hi"):
        self.send(text="namaste")
        self.send(reply=f"language_ask:{lang}")
        self.send(reply="consent_ask:start")
        return self.parts(reply="mode_ask:normal")


# S0: language first and the trust line (canonical spec 3.1, 3.2)


@pytest.mark.parametrize("lang", LANGS)
def test_auto_detect_path_first_reply_has_greeting_and_trust_line_in_his_language(lang):
    replies = Chat(f"auto-{lang}").send(voice="namaste", stt=HeardSTT("namaste", lang))
    assert len(replies) == 1  # one voice note + one button message
    reply = replies[0]
    assert reply.parts == ("greeting", "trust_line", "lang_autodetect_confirm")
    assert get_content().text("trust_line", lang) in reply.text
    assert [b.id for b in reply.buttons] == ["lang_autodetect_confirm:yes", "lang_autodetect_confirm:change"]


@pytest.mark.parametrize("lang", LANGS)
def test_picker_path_first_reply_has_greeting_and_trust_line_then_again_in_the_chosen_language(lang):
    chat = Chat(f"pick-{lang}")
    first = chat.send(text="hello")
    assert len(first) == 1 and first[0].parts[-1] == "language_ask"
    assert get_content().text("trust_line", "hi") in first[0].text
    after = chat.send(reply=f"language_ask:{lang}")
    assert after[0].parts[0] == "trust_line" and after[0].lang == lang
    assert get_content().text("trust_line", lang) in after[0].text


def test_a_gujarati_script_message_skips_the_picker():
    reply = Chat().send(text="નમસ્તે")[0]
    assert reply.parts[-1] == "lang_autodetect_confirm" and reply.lang == "gu"


def test_devanagari_gets_the_picker_and_confirming_auto_detect_sets_the_language():
    assert Chat("dev").send(text="नमस्ते")[0].parts[-1] == "language_ask"
    chat = Chat("ta")
    chat.send(text="வணக்கம்")
    assert chat.parts(reply="lang_autodetect_confirm:yes") == ["trust_line", "welcome", "trust_promise", "consent_ask"]
    with session_scope() as db:
        assert db.exec(select(User).where(User.web_session == "ta")).one().language == "ta"


def test_explain_first_then_later_pauses_and_the_next_message_resumes():
    chat = Chat()
    chat.send(text="namaste")
    chat.send(reply="language_ask:en")
    assert chat.parts(reply="consent_ask:explain") == ["explain_more", "consent_ask"]
    assert chat.parts(reply="consent_ask:later") == ["later_ok"]
    assert chat.parts(text="hello again") == ["consent_ask"]  # resumed where he stopped, no "didn't catch"
    assert chat.parts(text="Yes, start") == ["mode_ask"]  # the typed button title


# Understanding, read-backs and re-asks


def test_typed_and_spoken_answers_go_through_the_same_understanding_and_are_read_back():
    chat = Chat()
    assert chat.to_q1() == ["lang_note", "q1_sector"]
    assert chat.parts(voice="सेवा देते हैं") == ["readback_value"]  # Hindi row title, spoken
    assert chat.parts(reply="readback_value:yes") == ["q2_purpose"]
    assert chat.parts(text="मशीन या सामान") == ["q2_readback"]
    assert chat.parts(reply="q2_readback:no") == ["q2_purpose"]  # "No, change it": ask again
    assert chat.parts(text="both") == ["q2_readback"]  # an English title works in a Hindi chat
    assert chat.parts(reply="q2_readback:yes") == ["q3_amount"]
    assert chat.parts(voice="२,५०,००० chahiye") == ["q3_readback"]
    reply = chat.send(reply="q3_readback:yes")
    assert reply[0].parts == ("q4_history",)


def test_the_amount_is_read_back_in_indian_digits_with_its_category():
    chat = Chat()
    chat.to_q1("en")
    chat.send(reply="q1_sector:trading")
    chat.send(reply="q2_purpose:working_capital")
    chat.send(reply="q2_readback:yes")
    reply = chat.send(text="250000")[0]
    assert reply.id == "q3_readback" and "₹2,50,000" in reply.text and "Kishor" in reply.text


def test_a_range_is_not_an_amount_and_three_misses_offer_slow_mode_and_a_helper():
    chat = Chat()
    chat.to_q1()
    chat.send(reply="q1_sector:service")
    chat.send(reply="q2_purpose:term")
    chat.send(reply="q2_readback:yes")
    assert chat.parts(text="3-4 lakh") == ["didnt_understand_1", "q3_amount"]
    assert chat.parts(text="kuch bhi") == ["didnt_understand_2", "q3_amount"]
    assert chat.parts(text="pata nahi") == ["helper_share", "slow_mode_offer"]
    assert chat.parts(reply="slow_mode_offer:slow") == ["q3_amount"]
    with session_scope() as db:
        assert db.exec(select(User)).one().mode == "slow"


def test_a_silent_voice_note_asks_again():
    chat = Chat()
    chat.to_q1()
    assert chat.parts(voice="") == ["silent_audio", "q1_sector"]


# Global commands


def test_help_status_and_repeat_answer_and_ask_the_step_again():
    chat = Chat()
    chat.to_q1("en")
    assert chat.parts(text="help") == ["help", "q1_sector"]
    assert chat.parts(text="repeat") == ["q1_sector"]
    assert chat.parts(text="status") == ["status", "q1_sector"]


def test_changing_language_mid_flow_asks_the_same_step_in_the_new_language():
    chat = Chat()
    chat.to_q1("hi")
    assert chat.parts(text="language") == ["language_ask"]
    replies = chat.send(reply="language_ask:en")
    assert [p for r in replies for p in r.parts] == ["language_changed", "q1_sector"]
    assert {r.lang for r in replies} == {"en"}


def test_a_tapped_language_row_from_any_step_changes_language():
    chat = Chat()
    chat.to_q1("hi")
    replies = chat.send(reply="language_ask:en")
    assert [p for r in replies for p in r.parts] == ["language_changed", "q1_sector"]


def test_pause_then_resume_after_a_break_in_a_new_process():
    chat = Chat()
    chat.to_q1()
    chat.send(reply="q1_sector:service")
    assert chat.parts(text="pause") == ["pause"]
    config.get_settings.cache_clear()  # as if the server restarted: state comes from the database
    assert chat.parts(text="namaste") == ["q2_purpose"]


def test_delete_my_data_starts_again_from_the_language_picker():
    chat = Chat()
    chat.to_q1()
    assert chat.parts(text="delete") == ["delete_request_confirm"]
    assert chat.parts(reply="delete_request_confirm:yes_delete") == ["data_deleted"]
    assert chat.parts(text="namaste")[-1] == "language_ask"


# Other personas through S1


def test_persona_7_crop_farmer_gets_kcc_and_no_papers():
    chat = Chat()
    chat.to_q1()
    assert chat.parts(reply="q1_sector:agriculture") == ["q2_purpose_agri"]
    assert chat.parts(reply="q2_purpose_agri:crop") == ["agri_crop_kcc", "agri_also_business"]
    assert chat.parts(reply="agri_also_business:no") == ["agri_end"]


def test_persona_8_dairy_farmer_continues_on_the_mudra_route():
    chat = Chat()
    chat.to_q1()
    chat.send(reply="q1_sector:agriculture")
    assert chat.parts(reply="q2_purpose_agri:allied") == ["q2_purpose"]


def test_above_twenty_lakh_goes_to_other_schemes_and_tarun_plus_is_explained():
    chat = Chat()
    chat.to_q1("en")
    chat.send(reply="q1_sector:trading")
    chat.send(reply="q2_purpose:working_capital")
    chat.send(reply="q2_readback:yes")
    assert chat.parts(reply="q3_amount:above_20") == ["q3_above_mudra", "q4_history"]
    other = Chat("tarun")
    other.to_q1("en")
    other.send(reply="q1_sector:trading")
    other.send(reply="q2_purpose:working_capital")
    other.send(reply="q2_readback:yes")
    assert other.parts(reply="q3_amount:tarun_plus") == ["q3_tarun_plus_info", "q4_history"]
    assert other.parts(reply="q4_history:running") == ["q4_running_note", "q5_business_type"]
