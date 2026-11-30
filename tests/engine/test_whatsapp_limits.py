"""CI check: WhatsApp limits and code points on every data/*.json text, in all six languages."""

import json
import shutil

from app.content import Content, DATA_DIR, get_content
from app.engine import limits


def test_no_message_or_template_breaks_a_whatsapp_limit():
    found = limits.problems(get_content())
    assert not found, "\n".join(map(str, found))


def test_every_data_string_has_clean_code_points():
    found = limits.text_problems(get_content())
    assert not found, "\n".join(map(str, found))


def _content_with(tmp_path, change):
    """The data with one change to messages.json. The generated messages_<lang>.json files are
    left out: they would override the label the test puts in (they are checked by the tests above)."""
    for path in DATA_DIR.glob("*.json"):
        if path.name.startswith("messages_"):
            continue
        shutil.copy(path, tmp_path / path.name)
    messages = json.loads((tmp_path / "messages.json").read_text(encoding="utf-8"))
    change(messages)
    (tmp_path / "messages.json").write_text(json.dumps(messages, ensure_ascii=False), encoding="utf-8")
    return Content(tmp_path)


def test_one_long_gujarati_button_turns_the_step_into_a_list_for_every_language(tmp_path):
    def long_gujarati(messages):
        messages["q2_purpose"]["buttons"][0]["gu"] = "મશીન કે સાધન લેવા માટે"  # 22 code points

    content = _content_with(tmp_path, long_gujarati)
    assert limits.needs_list(content, "q2_purpose")
    assert not limits.needs_list(content, "q2_readback")
    assert not limits.problems(content)  # over a button (20) but within a list row title (24)


def test_a_label_too_long_even_for_a_list_row_fails_the_check(tmp_path):
    def too_long(messages):
        messages["q2_purpose"]["buttons"][0]["ta"] = "இயந்திரம் அல்லது உபகரணங்கள் வாங்க"

    found = limits.problems(_content_with(tmp_path, too_long))
    assert [p.where for p in found] == ["messages.q2_purpose.buttons.term.ta"]
    assert found[0].rule == "list_row_title_max_chars"


def test_indic_text_is_counted_in_code_points_not_letters():
    assert limits.length("नमस्ते") == 6  # 4 visible letters
    assert limits.length("{amount_hi} लाख") == 4  # placeholders are checked when filled


def test_a_control_character_or_decomposed_text_is_reported(tmp_path):
    def bad(messages):
        messages["greeting"]["gu"] = "નમ\u0007સ્તે"
        messages["trust_line"]["en"] = "Café"  # e + combining accent: not NFC

    found = {p.where: p.rule for p in limits.text_problems(_content_with(tmp_path, bad))}
    assert found["messages.greeting.gu"].startswith("code point U+0007")
    assert found["messages.trust_line.en"] == "not NFC"
