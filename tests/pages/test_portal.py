"""The rebuilt portal without a browser: every control is a plain form, the dashboard, PII."""

import re
from html import unescape
from pathlib import Path

import pytest
from sqlmodel import select

from app import config
from app.content import get_content
from app.db import session_scope
from app.models import Document, Itr, LoanWarning, MessageLog, Profile, User

JSON = {"Accept": "application/json"}


@pytest.fixture
def lane_a(monkeypatch):
    monkeypatch.setenv("ENABLE_LANE_A", "true")
    config.get_settings.cache_clear()


def _composer(html):
    return html[html.index('<form class="composer"'):html.index("</form>", html.index('<form class="composer"'))]


def test_composer_sends_with_javascript_off_and_enter_means_send(client):
    client.post("/try/language", data={"lang": "en"})
    page = client.get("/try?chosen=1").text
    composer = _composer(page)
    # Enter in the text box submits the form through its default button: the first submit
    # button that belongs to it must be Send, and Send is never disabled in the markup.
    submits = re.findall(r"<button[^>]*type=\"submit\"[^>]*>", composer)
    own = [button for button in submits if "form=" not in button]
    assert own and 'id="send"' in own[0]
    assert "disabled" not in own[0]
    assert 'form="demo-form"' in composer  # the demo paper is its own form
    assert 'action="/try/demo-paper"' in page
    assert 'name="text"' in composer
    sent = client.post("/try/send", data={"text": "hello"}, follow_redirects=False)
    assert sent.status_code == 303 and sent.headers["location"] == "/try?chosen=1"
    tapped = client.post("/try/send", data={"reply": "consent_ask:start"}, follow_redirects=False)
    assert tapped.status_code == 303


def test_an_empty_text_box_sends_nothing(client):
    client.post("/try/language", data={"lang": "en"})
    with session_scope() as db:
        before = len(db.exec(select(MessageLog).where(MessageLog.direction == "in")).all())
    assert client.post("/try/send", data={"text": "   "}, headers=JSON).json() == {"heard": "", "messages": []}
    client.post("/try/send", data={"text": ""})
    with session_scope() as db:
        assert len(db.exec(select(MessageLog).where(MessageLog.direction == "in")).all()) == before


def test_old_options_fade_and_only_the_latest_are_live(client, lane_a):
    client.post("/try/language", data={"lang": "en"})
    client.post("/try/send", data={"reply": "consent_ask:start"})
    page = client.get("/try?chosen=1").text
    assert 'class="options is-spent"' in page
    assert 'class="option is-chosen" type="submit" name="reply" value="consent_ask:start" disabled' in page
    live = page[page.rindex('<form class="options'):]
    assert 'value="mode_ask:normal">' in live  # live: no disabled attribute


def test_demo_paper_chip_only_on_paper_steps_and_kept_as_demo(client, lane_a):
    client.post("/try/language", data={"lang": "en"})
    page = client.get("/try?chosen=1").text
    assert re.search(r'id="demo-paper"[^>]*hidden', page)
    for reply in ["consent_ask:start", "mode_ask:normal", "q1_sector:service", "q2_purpose:working_capital",
                  "q2_readback:yes", "q3_amount:shishu", "q4_history:never", "q5_business_type:sole_prop"]:
        payload = client.post("/try/send", data={"reply": reply}, headers=JSON).json()
        assert payload["paper_step"] is False
    started = client.post("/try/send", data={"reply": "plan_start_ask:start_itr"}, headers=JSON).json()
    assert started["paper_step"] is True
    assert not re.search(r'id="demo-paper"[^>]*hidden', client.get("/try?chosen=1").text)
    demo = client.post("/try/demo-paper", headers=JSON).json()
    assert demo["heard"] == get_content().text("web_demo_paper_button", "en")
    assert demo["messages"][-1]["id"] == "d2_ask"  # the paper step moved on
    assert "summary" not in demo  # the answers card shows once, and again only when an answer changes
    with session_scope() as db:
        paper = db.exec(select(Document).where(Document.code == "D1")).one()
    assert paper.status == "demo"
    progress = client.get("/dashboard").text
    assert '<span class="paper-tag">' + get_content().text("web_demo_paper_button", "en") in progress


def test_language_change_asks_the_waiting_question_again_in_the_new_language(client, lane_a):
    client.post("/try/language", data={"lang": "hi"})
    client.post("/try/send", data={"reply": "consent_ask:start"})
    client.post("/try/send", data={"reply": "mode_ask:normal"})
    client.post("/try/language", data={"lang": "en"})
    with session_scope() as db:
        last = db.exec(select(MessageLog).where(MessageLog.direction == "out").order_by(MessageLog.id.desc())).first()
    assert (last.message_id, last.language) == ("q1_sector", "en")
    page = unescape(client.get("/try?chosen=1").text)
    assert get_content().text("language_changed", "en", language_name="English") in page
    assert "Manufacturing" in page[page.rindex('<form class="options'):]


def test_popup_returns_to_the_page_it_was_opened_on(client):
    client.post("/try/language", data={"lang": "en"})
    moved = client.post("/try/language", data={"lang": "hi", "next": "/dashboard"}, follow_redirects=False)
    assert moved.headers["location"] == "/dashboard?chosen=1"
    elsewhere = client.post("/try/language", data={"lang": "hi", "next": "https://example.com"}, follow_redirects=False)
    assert elsewhere.headers["location"] == "/try?chosen=1"
    page = client.get("/dashboard?chosen=1").text
    assert 'class="notice is-open"' not in page
    assert 'class="notice is-open"' in client.get("/dashboard").text


def test_dashboard_without_a_case_points_to_the_chat(client):
    page = client.get("/dashboard")
    assert page.status_code == 200
    body = unescape(page.text)
    assert get_content().text("progress_empty", "hi") in body
    assert 'href="/try"' in body


def _case(stage="S3", language="en", name="Meena Kumari"):
    with session_scope() as db:
        user = User(channel="meta", wa_id="919800000077", language=language, first_name=name, stage=stage)
        db.add(user)
        db.flush()
        db.add(Profile(user_id=user.id, sector="trading", loan_type="working_capital", category="kishor",
                       amount=150000, loan_history="repaid", business_type="sole_prop", route="mudra",
                       business_pan="SECRET-PAN-VALUE"))
        db.add(Document(user_id=user.id, code="D1", status="demo", extracted_json={"aadhaar_last4": "9999"},
                        file_path="secret-file-path-value"))
        db.add(Document(user_id=user.id, code="D2", status="received", extracted_json={"pan": "SECRET-PAN-VALUE"}))
        db.add(LoanWarning(user_id=user.id, code="W_NO_ITR", bucket="fix", where="D3", status="open"))
        db.add(Itr(user_id=user.id, client_status="PENDING"))
        db.flush()
        return user.id, user.status_token


def test_status_link_shows_the_whole_case_without_pii(client):
    _user_id, token = _case()
    body = unescape(client.get(f"/s/{token}").text)
    for secret in ("Meena", "SECRET-PAN-VALUE", "secret-file-path-value", "9999"):
        assert secret not in body
    assert get_content().text("progress_hello_plain", "en") in body
    # Stage stepper: S0-S2 done, S3 the current one.
    assert body.count('class="step step-done"') == 3
    assert 'class="step step-current" aria-current="step"' in body
    assert get_content().text("progress_stage_S3", "en") in body
    # Answers with their option titles, the papers ring, the warning's why / where / fix, the ITR line.
    assert "Trading" in body and "Took one, repaid" in body and "₹1,50,000" in body
    assert "No ITR, and banks ask for ITRs" in body
    assert get_content().text("progress_warning_fix", "en") in body
    assert get_content().text("progress_itr_requested", "en") in body
    assert '<strong>2</strong> / ' in body
    # His loan on JanSamarth: the Mudra page, how to apply there, and to apply once ready.
    assert get_content().text("scheme_when", "en") in body
    assert get_content().intake["routes"]["mudra"]["page"] in body
    assert get_content().text("scheme_step_eligibility", "en") in body
    assert get_content().text("scheme_no_payment", "en") in body


def test_own_dashboard_greets_by_first_name_and_shows_loan_link_when_ready(client, lane_a):
    user_id, token = _case(stage="S6", name="Meena Kumari")
    with session_scope() as db:
        user = db.get(User, user_id)
        user.web_session = "linked-browser-session-1"
        db.add(user)
    client.cookies.set("uv_session", "linked-browser-session-1")
    client.cookies.set("uv_lang", "en")
    body = unescape(client.get("/dashboard").text)
    assert get_content().text("progress_hello", "en", name="Meena") in body
    assert "Kumari" not in body
    assert get_content().intake["routes"]["mudra"]["page"] in body
    assert get_content().text("progress_loan_open", "en") in body
    assert 'value="badlo_field_ask:q3_amount"' in body
    # The same case through its status link in this browser: linked, so the same view.
    assert get_content().text("progress_hello", "en", name="Meena") in unescape(client.get(f"/s/{token}").text)


def test_continue_on_whatsapp_shows_only_with_a_number(client, monkeypatch):
    _user_id, token = _case()
    assert "wa.me" not in client.get(f"/s/{token}").text
    monkeypatch.setenv("WHATSAPP_DISPLAY_NUMBER", "+91 98000 00000")
    config.get_settings.cache_clear()
    assert 'href="https://wa.me/919800000000"' in client.get(f"/s/{token}").text


def test_change_tap_shows_as_words_in_his_bubble(client, lane_a):
    client.post("/try/language", data={"lang": "en"})
    for reply in ["consent_ask:start", "mode_ask:normal", "q1_sector:service", "q2_purpose:term",
                  "q2_readback:yes", "q3_amount:kishor", "q4_history:never", "q5_business_type:sole_prop"]:
        client.post("/try/send", data={"reply": reply})
    sent = client.post("/try/send", data={"reply": "badlo_field_ask:q3_amount"}, headers=JSON).json()
    assert sent["heard"] == "Change: Loan amount"
    assert "badlo_field_ask:q3_amount</p>" not in client.get("/try?chosen=1").text


def test_hero_photo_is_made_small_and_shown_when_present(tmp_path, monkeypatch):
    from PIL import Image

    from app.pages import data, hero

    source = tmp_path / "hero.png"
    shade = Image.radial_gradient("L").resize((2400, 1600))
    Image.merge("RGB", (shade, shade.transpose(Image.Transpose.FLIP_LEFT_RIGHT), shade)).save(source)
    target = hero.make(source, tmp_path / "hero.webp")
    assert target is not None and target.stat().st_size < 200 * 1024
    monkeypatch.setattr(data, "STATIC_DIR", tmp_path)
    assert data.hero_image() == "/pages-static/hero.webp"
    monkeypatch.setattr(data, "STATIC_DIR", tmp_path / "missing")
    assert data.hero_image() is None
    dropped = tmp_path / "dropped"  # a hero.jpg dropped in later is made into hero.webp on first use
    dropped.mkdir()
    Image.open(source).save(dropped / "hero.jpg")
    monkeypatch.setattr(data, "STATIC_DIR", dropped)
    assert data.hero_image() == "/pages-static/hero.webp"
    assert (dropped / "hero.webp").stat().st_size < 200 * 1024


def test_no_orange_no_web_fonts_no_all_caps():
    css = Path("app/pages/static/pages.css").read_text(encoding="utf-8").lower()
    assert "@font-face" not in css
    assert "text-transform: uppercase" not in css
    for orange in ("#ff9", "#f90", "#ffa500", "orange", "#f1d9a8", "#e2b65a"):
        assert orange not in css
    assert "prefers-reduced-motion" in css
