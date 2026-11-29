import logging

from app import config
from app.content import get_content
from app.nlu import MockNLU, get_nlu

OPTIONS = get_content().file("messages")["q2_purpose"]["buttons"]


def test_matches_an_answer_by_its_id_or_a_title_in_any_language():
    nlu = MockNLU()
    assert nlu.match("q2_purpose", OPTIONS, OPTIONS[0]["id"], "hi").answer_id == OPTIONS[0]["id"]
    assert nlu.match("q2_purpose", OPTIONS, f"  {OPTIONS[1]['hi']}! ", "hi").answer_id == OPTIONS[1]["id"]
    assert nlu.match("q2_purpose", OPTIONS, OPTIONS[2]["en"].upper(), "en").answer_id == OPTIONS[2]["id"]


def test_anything_else_is_unknown():
    nlu = MockNLU()
    assert nlu.match("q2_purpose", OPTIONS, "machine ke liye loan chahiye", "hi") is None
    assert nlu.match("q2_purpose", OPTIONS, "", "hi") is None


def test_get_nlu_gives_the_mock_for_mock_and_for_an_unknown_provider(monkeypatch, caplog):
    monkeypatch.setenv("NLU_PROVIDER", "mock")
    config.get_settings.cache_clear()
    assert isinstance(get_nlu(), MockNLU)

    monkeypatch.setenv("NLU_PROVIDER", "someprovider")
    config.get_settings.cache_clear()
    with caplog.at_level(logging.WARNING, logger="app.config"):
        assert isinstance(get_nlu(), MockNLU)
    assert "someprovider" in caplog.text
