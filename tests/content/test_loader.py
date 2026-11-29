import json
import logging
import re

import pytest

from app.content import DATA_DIR, Content, get_content

MESSAGES = json.loads((DATA_DIR / "messages.json").read_text(encoding="utf-8"))


def write_data(folder, **files):
    for name, data in files.items():
        (folder / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return Content(folder)


def test_every_data_file_is_loaded():
    content = get_content()
    for path in DATA_DIR.glob("*.json"):
        assert content.file(path.stem) == json.loads(path.read_text(encoding="utf-8"))
    assert content.languages == ["hi", "en", "gu", "mr", "ta", "te"]


def test_messages_come_from_messages_json_in_hindi_and_english():
    content = get_content()
    assert content.message("greeting", "hi").text == MESSAGES["greeting"]["hi"]
    assert content.message("greeting", "en").text == MESSAGES["greeting"]["en"]
    assert "_about" not in content.message_ids()


def test_buttons_carry_reply_ids_and_titles_in_his_language():
    message = get_content().message("consent_ask", "hi")
    assert [b.id for b in message.buttons] == [f"consent_ask:{b['id']}" for b in MESSAGES["consent_ask"]["buttons"]]
    assert [b.title for b in message.buttons] == [b["hi"] for b in MESSAGES["consent_ask"]["buttons"]]


def test_list_rows_carry_reply_ids_titles_and_descriptions():
    content = get_content()
    source = MESSAGES["q1_sector"]["list"]
    hindi = content.message("q1_sector", "hi").list_menu
    assert hindi.button == source["button"]["hi"]
    assert [r.id for r in hindi.rows] == [f"q1_sector:{r['id']}" for r in source["rows"]]
    assert [r.description for r in hindi.rows] == [r.get("hi_desc") for r in source["rows"]]
    # English shows an English description where there is one, and no Hindi one.
    english = content.message("q1_sector", "en").list_menu
    assert [r.description for r in english.rows] == [r.get("en_desc") for r in source["rows"]]


def test_placeholders_are_filled():
    text = get_content().text("status", "en", done=3, total=14, next_en="PAN", warnings_count=1)
    assert "{" not in text and "3" in text and "14" in text and "PAN" in text


def test_a_value_by_language_fills_the_text_of_each_language():
    content = get_content()
    names = {"hi": "पैन कार्ड", "en": "PAN card"}
    assert names["hi"] in content.text("status", "hi", done=1, total=14, next=names, warnings_count=0)
    assert names["en"] in content.text("status", "en", done=1, total=14, next=names, warnings_count=0)


def test_a_missing_placeholder_value_is_an_error():
    with pytest.raises(KeyError, match="done"):
        get_content().message("status", "en")


def test_an_unknown_message_is_an_error():
    with pytest.raises(KeyError):
        get_content().message("no_such_message", "hi")


def test_generated_language_falls_back_to_hindi_then_english_and_is_logged(tmp_path, caplog):
    content = write_data(
        tmp_path,
        messages={
            "_about": "test",
            "hello": {"hi": "नमस्ते", "en": "Hello", "buttons": [{"id": "ok", "hi": "ठीक है", "en": "OK"}]},
            "english_only": {"en": "Only English"},
        },
        messages_gu={"hello": {"gu": "નમસ્તે", "buttons": [{"id": "ok"}]}},
    )
    with caplog.at_level(logging.WARNING, logger="app.content"):
        gujarati = content.message("hello", "gu")
        marathi = content.message("hello", "mr")
        english_only = content.message("english_only", "gu")
        content.message("hello", "gu")  # logged only once

    assert gujarati.text == "નમસ્તે"
    assert gujarati.buttons[0].title == "ठीक है"  # button missing in gu: Hindi
    assert marathi.text == "नमस्ते"  # no messages_mr.json: Hindi
    assert english_only.text == "Only English"  # no Hindi either: English
    assert sorted(r.getMessage() for r in caplog.records) == [
        "message 'english_only': text missing in 'gu'; using 'en'",
        "message 'hello': button ok missing in 'gu'; using 'hi'",  # once, though asked twice
        "message 'hello': button ok missing in 'mr'; using 'hi'",
        "message 'hello': text missing in 'mr'; using 'hi'",
    ]


def test_every_message_renders_in_all_six_languages():
    content = get_content()
    for message_id in content.message_ids():
        names = set(re.findall(r"\{([A-Za-z0-9_]+)\}", json.dumps(MESSAGES[message_id], ensure_ascii=False)))
        values = {name: "x" for name in names}
        for lang in content.languages:
            message = content.message(message_id, lang, **values)
            assert message.text.strip(), (message_id, lang)
            assert all(b.title.strip() for b in message.buttons), (message_id, lang)
