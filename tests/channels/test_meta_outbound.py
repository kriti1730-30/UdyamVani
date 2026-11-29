"""Lane 0: outgoing WhatsApp messages built from data/messages.json, and voice notes."""

import pytest

from app.channels.meta import check_template, message_payload
from app.content import get_content
from app.speech.audio import ffmpeg_available, to_voice_notes, voice_note_limit_bytes, wav_seconds
from app.speech.mock import silent_wav

needs_ffmpeg = pytest.mark.skipif(not ffmpeg_available(), reason="ffmpeg is not installed")


def test_a_list_message_matches_the_language_picker():
    message = get_content().message("language_ask", "hi")
    payload = message_payload("919800000001", message)
    interactive = payload["interactive"]
    assert payload["to"] == "919800000001" and interactive["type"] == "list"
    assert interactive["body"]["text"] == message.text
    rows = interactive["action"]["sections"][0]["rows"]
    assert [row["id"] for row in rows] == [f"language_ask:{code}" for code in ("hi", "en", "gu", "mr", "ta", "te")]
    assert interactive["action"]["button"] == message.list_menu.button


def test_reply_buttons_keep_their_step_ids():
    message = get_content().message("consent_ask", "hi")
    interactive = message_payload("919800000001", message)["interactive"]
    assert interactive["type"] == "button"
    assert [b["reply"]["id"] for b in interactive["action"]["buttons"]] == [b.id for b in message.buttons]


def test_plain_text_goes_out_as_text():
    message = get_content().message("greeting", "en")
    assert message_payload("919800000001", message) == {
        "to": "919800000001",
        "type": "text",
        "text": {"body": message.text, "preview_url": False},
    }


def test_templates_are_checked_against_whatsapp_templates_json():
    first = get_content().templates["templates"][0]
    check_template(first["name"], "hi", ["x"] * first["body"]["hi"].count("{{"))
    with pytest.raises(KeyError):
        check_template("not_a_template", "hi", [])
    with pytest.raises(ValueError):
        check_template(first["name"], "hi", ["x"] * 9)


def test_documents_upload_then_send(meta, graph):
    meta.send_document("919800000001", b"%PDF-1.4 test", "draft_itr.pdf", caption="ITR")
    uploads = [c for c in graph.calls if c[1].endswith("/media")]
    assert len(uploads) == 1 and b"draft_itr.pdf" in uploads[0][2]
    send = graph.sends()[-1]
    assert send["type"] == "document"
    assert send["document"] == {"id": "uploaded-media-1", "filename": "draft_itr.pdf", "caption": "ITR"}


@needs_ffmpeg
def test_a_voice_note_is_ogg_opus_sent_with_voice_true(meta, graph):
    meta.send_voice("919800000001", silent_wav(1.0))
    upload = next(c for c in graph.calls if c[1].endswith("/media"))
    assert b"audio/ogg" in upload[2] and b"OggS" in upload[2]
    assert graph.sends()[-1] == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "919800000001",
        "type": "audio",
        "audio": {"id": "uploaded-media-1", "voice": True},
    }


@needs_ffmpeg
def test_long_speech_is_split_into_notes_under_the_limit():
    wav = silent_wav(30.0)
    [single] = to_voice_notes(wav)
    assert single.startswith(b"OggS") and len(single) <= voice_note_limit_bytes()
    limit = len(single) // 3
    notes = to_voice_notes(wav, limit_bytes=limit)
    assert len(notes) >= 3 and all(len(n) <= limit and n.startswith(b"OggS") for n in notes)
    assert wav_seconds(wav) == 30.0
