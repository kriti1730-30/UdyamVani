"""Language-model understanding over an OpenAI-compatible API, with a fake transport (no key, no network)."""

import json

import httpx2
import pytest

from app.config import Settings, get_settings
from app.nlu import LLMNLU, RulesNLU, get_nlu
from app.nlu.llm import tokenise

PURPOSE = [
    {"id": "term", "hi": "मशीन या सामान", "en": "Machine/equipment"},
    {"id": "working_capital", "hi": "माल और रोज़ का खर्च", "en": "Stock & running cost"},
    {"id": "composite", "hi": "दोनों", "en": "Both"},
]


def fake(reply, seen=None, status=200):
    def handler(request):
        if seen is not None:
            seen.append(request)
        if status != 200:
            return httpx2.Response(status, json={"error": "down"})
        return httpx2.Response(200, json={"choices": [{"message": {"content": json.dumps(reply)}}]})

    return LLMNLU("https://llm.example/v1", "test-model", "test-key",
                  client=httpx2.Client(transport=httpx2.MockTransport(handler)))


def test_the_model_maps_a_mixed_sentence_to_an_expected_answer():
    seen = []
    nlu = fake({"answer_id": "term", "value": None, "confidence": 0.92}, seen)
    match = nlu.match("q2_purpose", PURPOSE, "silai machine ke liye loan chahiye", "hi")
    assert (match.answer_id, match.confidence) == ("term", 0.92)
    request = seen[0]
    assert str(request.url) == "https://llm.example/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer test-key"
    body = json.loads(request.content)
    assert body["model"] == "test-model" and body["response_format"] == {"type": "json_object"}
    assert "reasoning_effort" not in body and "max_tokens" not in body
    assert json.loads(body["messages"][1]["content"])["expected"][0]["id"] == "term"


def test_sarvam_turns_thinking_off_and_still_reads_json_wrapped_in_prose():
    seen = []
    nlu = fake({"answer_id": "term", "confidence": 0.7}, seen)
    nlu.url = "https://api.sarvam.ai/v1/chat/completions"
    match = nlu.match("q2_purpose", PURPOSE, "silai machine", "hi")
    body = json.loads(seen[0].content)
    assert body["reasoning_effort"] is None and body["max_tokens"] == 256
    assert seen[0].headers["authorization"] == "Bearer test-key"
    assert match.answer_id == "term"

    fenced = "```json\n" + json.dumps({"answer_id": "working_capital", "confidence": 0.6}) + "\n```"

    def fenced_reply(request):
        return httpx2.Response(200, json={"choices": [{"message": {"content": fenced, "reasoning_content": "thinking"}}]})

    wrapped = LLMNLU(
        "https://api.sarvam.ai/v1",
        "sarvam-105b",
        "test-key",
        client=httpx2.Client(transport=httpx2.MockTransport(fenced_reply)),
    )
    assert wrapped.match("q2_purpose", PURPOSE, "maal ke liye", "hi").answer_id == "working_capital"


def test_an_exact_title_needs_no_call():
    seen = []
    assert fake({"answer_id": "composite"}, seen).match("q2_purpose", PURPOSE, "दोनों", "hi").answer_id == "composite"
    assert seen == []


def test_unknown_or_an_unexpected_id_is_not_an_answer():
    assert fake({"answer_id": "unknown"}).match("q2_purpose", PURPOSE, "pata nahi", "hi") is None
    assert fake({"answer_id": "tractor"}).match("q2_purpose", PURPOSE, "tractor", "hi") is None


def test_an_amount_comes_back_in_rupees_and_a_bad_one_asks_again():
    expected = [{"id": "amount", "kind": "amount"}]
    match = fake({"answer_id": "amount", "value": "2,50,000", "confidence": 0.8}).match("q3_amount", expected, "dhai lakh", "hi")
    assert (match.answer_id, match.value) == ("amount", 250000)
    vague = fake({"answer_id": "amount", "value": "3-4 lakh"}).match("q3_amount", expected, "teen chaar lakh", "hi")
    assert vague.value is None


def test_an_api_failure_falls_back_to_the_rules():
    nlu = fake({}, status=503)
    assert nlu.match("q2_purpose", PURPOSE, "मुझे दोनों के लिए चाहिए", "hi").answer_id == "composite"
    assert nlu.match("q2_purpose", PURPOSE, "kuch aur", "hi") is None


def test_personal_identifiers_never_leave_the_process():
    seen = []
    nlu = fake({"answer_id": "unknown"}, seen)
    nlu.match("q2_purpose", PURPOSE, "PAN ABCDE1234F, GST 27ABCDE1234F1Z5, Aadhaar 1234 5678 9012, "
              "account 123456789012, call 9876543210 or a@b.in", "hi")
    sent = json.loads(seen[0].content)["messages"][1]["content"]
    for secret in ("ABCDE1234F", "1234 5678 9012", "123456789012", "9876543210", "a@b.in"):
        assert secret not in sent
    assert "<GSTIN_1>" in sent and "<PAN_1>" in sent


def test_tokens_keep_amounts_and_come_back_in_order():
    text, tokens = tokenise("PAN abcde1234f, loan 200000")
    assert text == "PAN <PAN_1>, loan 200000" and tokens == {"<PAN_1>": "abcde1234f"}


@pytest.mark.parametrize("name", ["llm", "openai", "xai"])
def test_settings_choose_the_provider_and_missing_ones_use_the_rules(name):
    full = Settings(_env_file=None, nlu_provider=name, nlu_base_url="https://api.x.ai/v1", nlu_model="m", nlu_api_key="k")
    provider = get_nlu(full)
    assert isinstance(provider, LLMNLU) and provider.url == "https://api.x.ai/v1/chat/completions"
    assert isinstance(get_nlu(Settings(_env_file=None, nlu_provider=name)), RulesNLU)


def test_sarvam_gets_its_own_key_header_and_other_hosts_do_not():
    seen = []

    def handler(request):
        seen.append(request)
        reply = {"answer_id": "term", "value": None, "confidence": 0.9}
        return httpx2.Response(200, json={"choices": [{"message": {"content": json.dumps(reply)}}]})

    for base in ("https://api.sarvam.ai/v1", "https://api.x.ai/v1"):
        LLMNLU(base, "sarvam-105b", "test-key", client=httpx2.Client(transport=httpx2.MockTransport(handler)))             .match("q2_purpose", PURPOSE, "silai machine ke liye", "hi")
    sarvam, other = seen
    assert sarvam.headers["api-subscription-key"] == "test-key" and sarvam.headers["authorization"] == "Bearer test-key"
    assert "api-subscription-key" not in other.headers
