import json
from pathlib import Path

from app.channels import MockChannel, deliver, get_channel
from app.content import get_content
from app.speech import MockTTS

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[2] / "fixtures" / "webhook_samples.json").read_text(encoding="utf-8")
)


def parse(name):
    return MockChannel().parse(FIXTURES[name])


def test_reads_every_kind_of_incoming_message():
    [text] = parse("text")
    assert (text.type, text.user_key, text.profile_name, text.message_id) == (
        "text",
        "919800000001",
        "Dada ji",
        "wamid.TEST_TEXT_1",
    )
    assert text.text == "do lakh chahiye silai machine ke liye"

    [voice] = parse("voice_note")
    assert (voice.type, voice.media_id, voice.mime_type, voice.voice) == (
        "audio",
        "<MEDIA_ID>",
        "audio/ogg; codecs=opus",
        True,
    )

    [button] = parse("button_reply")
    assert (button.type, button.reply_id) == ("interactive", "q2_purpose:term")
    [row] = parse("list_reply")
    assert (row.type, row.reply_id) == ("interactive", "q5_business_type:sole_prop")

    [pdf] = parse("document_pdf")
    assert (pdf.type, pdf.mime_type, pdf.filename, pdf.caption) == (
        "document",
        "application/pdf",
        "AIS_2025-26.pdf",
        "AIS",
    )
    [photo] = parse("image_bill_photo")
    assert (photo.type, photo.mime_type, photo.caption) == ("image", "image/jpeg", "Sharma ji ka bill")


def test_statuses_and_bad_bodies_give_no_messages():
    assert parse("status_update") == []
    assert MockChannel().parse({}) == []
    assert MockChannel().parse({"entry": "nonsense"}) == []


def test_each_reply_goes_out_as_a_voice_note_then_as_text():
    channel, tts = MockChannel(), MockTTS()
    content = get_content()
    replies = [content.message("greeting", "hi"), content.message("consent_ask", "hi")]
    deliver(channel, "919800000001", replies, tts)
    assert [(s.kind, s.message.id if s.message else None) for s in channel.sent] == [
        ("voice", None),
        ("message", "greeting"),
        ("voice", None),
        ("message", "consent_ask"),
    ]
    assert all(s.to == "919800000001" for s in channel.sent)
    assert [text for text, _, _ in tts.spoken] == [r.text for r in replies]


def test_get_channel_gives_the_mock_without_a_token():
    channel = get_channel("meta")
    assert isinstance(channel, MockChannel) and channel.name == "meta"
