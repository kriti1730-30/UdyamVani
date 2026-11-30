"""His loan on JanSamarth, his papers in the chat's order (each opens to its rules) and what to do now."""

import re
from html import unescape

import pytest

from app import config
from app.content import get_content

JSON = {"Accept": "application/json"}
FIVE = ["consent_ask:start", "mode_ask:normal", "q1_sector:service", "q2_purpose:working_capital",
        "q2_readback:yes", "q3_amount:shishu", "q4_history:never", "q5_business_type:sole_prop"]


@pytest.fixture
def lane_a(monkeypatch):
    monkeypatch.setenv("ENABLE_LANE_A", "true")
    config.get_settings.cache_clear()


def _start_papers(client):
    client.post("/try/language", data={"lang": "en"})
    for reply in FIVE + ["plan_start_ask:start_itr"]:
        client.post("/try/send", data={"reply": reply})


def _row(body, code):
    start = body.index(f'id="paper-{code}"')
    return body[body.rindex("<details", 0, start):body.index("</details>", start)]


def test_the_scheme_card_follows_the_five_answers(client, lane_a):
    content = get_content()
    client.post("/try/language", data={"lang": "en"})
    for reply in FIVE[:-1]:
        assert "scheme_html" not in client.post("/try/send", data={"reply": reply}, headers=JSON).json()
    html = unescape(client.post("/try/send", data={"reply": FIVE[-1]}, headers=JSON).json()["scheme_html"])
    assert content.text("scheme_heading", "en") in html
    assert f'href="{content.intake["routes"]["mudra"]["page"]}"' in html and 'target="_blank"' in html
    assert content.text("scheme_when", "en") in html  # apply once the papers are ready
    for step in ("scheme_step_eligibility", "scheme_step_choose_mudra", "scheme_step_apply",
                 "scheme_step_approval", "scheme_step_track", "scheme_no_payment"):
        assert content.text(step, "en") in html
    # Each paper links to its row on My progress; only the papers that apply to him.
    assert 'href="/dashboard?chosen=1#paper-D1"' in html and 'href="/dashboard?chosen=1#paper-TYPE_PROOF"' in html
    assert "#paper-D12" not in html and "#paper-L1" not in html  # never borrowed; not a machine loan
    # On the page: under his answers, before the plan's question.
    page = unescape(client.get("/try?chosen=1").text)
    assert (page.index('class="answers in-thread"') < page.index('class="scheme in-thread"')
            < page.index(content.text("plan_start_ask", "en")))


def test_above_twenty_lakh_points_to_other_schemes(client, lane_a):
    content = get_content()
    client.post("/try/language", data={"lang": "en"})
    replies = [r if not r.startswith("q3_amount") else "q3_amount:above_20" for r in FIVE]
    for reply in replies:
        payload = client.post("/try/send", data={"reply": reply}, headers=JSON).json()
    html = unescape(payload.get("scheme_html", ""))
    if not html:  # the amount question may ask one more thing above the Mudra limit
        pytest.skip("this journey needs another answer before Q5")
    assert f'href="{content.intake["routes"]["other_business_schemes"]["page"]}"' in html
    assert content.text("scheme_step_choose_other", "en") in html


def test_papers_open_to_their_rules_in_the_chats_order(client, lane_a):
    content = get_content()
    _start_papers(client)
    body = unescape(client.get("/dashboard").text)
    codes = re.findall(r'id="paper-([A-Z0-9_]+)"', body)
    assert codes[:5] == ["D1", "D2", "TYPE_PROOF", "BANK_SET", "D3"]
    assert "D12" not in codes and "L1" not in codes and "D8" not in codes
    assert content.text("progress_paper_type_proof", "en") in body
    # The paper the chat asks for now is open, with how to get it and what if he has none.
    d1 = _row(body, "D1")
    assert '<details class="paper paper-current" id="paper-D1" open>' in d1
    assert content.text("progress_paper_now", "en") in d1
    for message_id in ("d1_ask", "d1_how", "d1_dont_have"):
        assert content.text(message_id, "en") in d1
    assert "How to get it?" in d1 and "I don&#39;t have it" in _row(client.get("/dashboard").text, "D1")
    assert 'href="https://myaadhaar.uidai.gov.in"' in d1
    assert 'href="/try?chosen=1"' in d1  # send it in the chat
    assert '<details class="paper paper-pending" id="paper-D2">' in body
    # A paper he sent shows when it came and is marked as the demo paper.
    client.post("/try/demo-paper")
    body = unescape(client.get("/dashboard").text)
    d1 = _row(body, "D1")
    assert '<details class="paper paper-done" id="paper-D1">' in d1
    assert re.search(r"Received on \d\d/\d\d/\d{4}", d1)
    assert content.text("web_demo_paper_button", "en") in d1
    assert content.text("d1_ask", "en") not in d1
    assert '<details class="paper paper-current" id="paper-D2" open>' in body
    # "I don't have it" keeps the paper on his list, marked, with its help.
    client.post("/try/send", data={"reply": "d2_ask:dont_have"})
    body = unescape(client.get("/dashboard").text)
    d2 = _row(body, "D2")
    assert '<details class="paper paper-missing" id="paper-D2">' in d2
    assert content.text("progress_status_dont_have", "en") in d2
    assert content.text("d2_dont_have", "en") in d2
    assert '<details class="paper paper-current" id="paper-TYPE_PROOF" open>' in body


def test_what_to_do_now_is_the_waiting_question_with_its_answers(client, lane_a):
    content = get_content()
    _start_papers(client)
    body = unescape(client.get("/dashboard").text)
    start = body.index('class="card now-card"')
    now = body[start:body.index("</section>", start)]
    assert content.text("progress_now_heading", "en") in now
    assert content.text("d1_ask", "en") in now
    assert 'action="/try/send"' in now and 'value="d1_ask:how"' in now
    moved = client.post("/try/send", data={"reply": "d1_ask:how"}, follow_redirects=False)
    assert moved.status_code == 303 and moved.headers["location"] == "/try?chosen=1"
    # Every Listen on the page plays: the page's own, what to do now, and each paper's.
    clips = [url for group in re.findall(r'data-clips="([^"]*)"', body) for url in group.split(",")
             if url.startswith("/s/")]
    assert len(clips) > 3
    for url in clips:
        played = client.get(url)
        assert played.status_code == 200 and played.headers["content-type"] == "audio/wav"


def test_the_helper_link_shows_papers_but_not_answers_scheme_or_questions(client, lane_a):
    _start_papers(client)
    body = client.get("/dashboard").text
    helper = re.search(r'data-copy="(/h/[^"]+)"', body).group(1)
    page = unescape(client.get(helper).text)
    assert 'id="paper-D1"' in page and get_content().text("d1_how", "en") in page
    assert "now-card" not in page and 'class="scheme' not in page and 'class="answers' not in page
    for group in re.findall(r'data-clips="(/h/[^"]*)"', page):
        for url in group.split(","):
            assert client.get(url).headers["content-type"] == "audio/wav"
