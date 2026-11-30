"""Every button on every borrower page, clicked in real Chrome (Playwright), with JavaScript on and
off, plus the layout rules: 320 px wide, 200% text, 48 px tap targets, no console errors.

Needs `pip install playwright` and Google Chrome; skipped otherwise (the server-side tests in
test_portal.py and tests/e2e cover the same flows without a browser). The microphone is Chrome's
fake device (--use-fake-device-for-media-stream).
"""

from __future__ import annotations

import re
import socket
import threading
import time

import pytest
from sqlmodel import select

from app import config
from app.content import get_content
from app.db import session_scope
from app.models import MessageLog, User

sync_api = pytest.importorskip("playwright.sync_api")

CHROME_ARGS = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
               "--autoplay-policy=no-user-gesture-required"]
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360f8cfc0000003010100c9fe92ef0000000049454e44ae426082"
)


@pytest.fixture(scope="module")
def chrome():
    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(channel="chrome", headless=True, args=CHROME_ARGS)
        except Exception as error:  # no Chrome on this machine
            pytest.skip(f"Chrome is not available: {error}")
        yield browser
        browser.close()


@pytest.fixture
def server(monkeypatch):
    """The app on a free port, on this test's database, with the engine on."""
    import uvicorn

    from app.main import create_app

    monkeypatch.setenv("ENABLE_LANE_A", "true")
    config.get_settings.cache_clear()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    instance = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=instance.run, daemon=True)
    thread.start()
    for _ in range(200):
        if instance.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    instance.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def page(chrome, server):
    context = chrome.new_context(viewport={"width": 1280, "height": 860}, base_url=server,
                                 permissions=["microphone", "clipboard-read", "clipboard-write"])
    tab = context.new_page()
    problems: list[str] = []
    tab.on("console", lambda message: problems.append(message.text) if message.type == "error" else None)
    tab.on("pageerror", lambda error: problems.append(str(error)))
    tab.problems = problems
    yield tab
    context.close()
    assert problems == [], f"console errors: {problems}"


def _inbound():
    with session_scope() as db:
        return [(row.type, row.text) for row in db.exec(select(MessageLog).where(MessageLog.direction == "in")
                                                        .order_by(MessageLog.id))]


def _settle(page):
    page.wait_for_selector("#typing", state="hidden")
    page.wait_for_timeout(120)


def _choose(page, lang="en"):
    page.goto("/try")
    page.select_option("#notice-lang", lang)
    page.click(f'.notice-body[data-lang="{lang}"] .pill-primary')
    page.wait_for_url("**/try")
    page.wait_for_selector("#composer")


def _tap(page, reply):
    page.click(f'.options:not(.is-spent) .option[value="{reply}"]')
    _settle(page)


def _to_q1(page):
    _tap(page, "consent_ask:start")
    _tap(page, "mode_ask:normal")


def _to_paper_step(page):
    _to_q1(page)
    for reply in ["q1_sector:service", "q2_purpose:term", "q2_readback:yes", "q3_amount:kishor",
                  "q4_history:never", "q5_business_type:sole_prop", "plan_start_ask:start_itr"]:
        _tap(page, reply)


# The language popup


def test_popup_dropdown_listen_and_first_close_sets_the_language(page):
    page.goto("/try")
    assert page.is_visible("#notice .notice-card")
    page.select_option("#notice-lang", "ta")  # the whole popup switches at once
    assert page.is_visible('.notice-body[data-lang="ta"] .notice-heading')
    assert page.is_hidden('.notice-body[data-lang="hi"]')
    assert page.inner_text('.notice-body[data-lang="ta"] .notice-heading') == get_content().text("greeting", "ta")
    page.click('.notice-body[data-lang="ta"] .notice-listen')
    page.wait_for_function("document.getElementById('notice-audio').src.indexOf('/try/notice/speak/ta/') > 0")
    page.keyboard.press("Escape")  # first visit: closing chooses the language shown
    page.wait_for_function("document.documentElement.lang === 'ta'")
    page.wait_for_selector("#composer")
    assert page.is_hidden("#notice")


def test_popup_close_backdrop_escape_and_continue(page):
    _choose(page, "en")
    assert page.is_hidden("#notice")  # not right after choosing
    for close in ("button", "backdrop", "escape"):
        page.click(".lang-btn")
        assert page.is_visible("#notice .notice-card")
        assert page.evaluate("document.activeElement.id") == "notice-lang"
        if close == "button":
            page.click(".notice-close")
        elif close == "backdrop":
            page.mouse.click(10, 10)
        else:
            page.keyboard.press("Escape")
        assert page.is_hidden("#notice")
        assert page.url.endswith("/try")
    page.click(".lang-btn")
    page.select_option("#notice-lang", "hi")
    page.click('.notice-body[data-lang="hi"] .pill-primary')
    page.wait_for_function("document.documentElement.lang === 'hi'")
    assert get_content().text("try_nav_talk", "hi") in page.inner_text(".tabs")


def test_refresh_opens_the_popup_again(page):
    _choose(page, "en")
    page.reload()
    assert page.is_visible("#notice .notice-card")


# The chat


def test_reply_options_tap_without_reload_and_old_ones_fade(page):
    _choose(page, "en")
    page.evaluate("window.__same = true")
    _tap(page, "consent_ask:start")
    assert page.evaluate("window.__same") is True  # no reload
    assert page.inner_text(".msg-me >> nth=-1") == "Yes, start"
    assert page.is_disabled('.option[value="consent_ask:later"]')
    assert page.locator(".options:not(.is-spent) .option").count() == 3  # mode_ask is live
    assert ("interactive", "consent_ask:start") in _inbound()


def test_enter_sends_the_text_and_nothing_else(page):
    _choose(page, "en")
    _to_paper_step(page)  # the demo-paper button is on screen too
    before = _inbound()
    page.fill("#text", "hello there")
    page.press("#text", "Enter")
    _settle(page)
    after = _inbound()
    assert after[len(before):] == [("text", "hello there")]
    assert page.input_value("#text") == ""
    page.fill("#text", "how")
    page.click("#send")
    _settle(page)
    assert _inbound()[-1] == ("text", "how")
    assert page.is_disabled("#send")  # empty box


def test_listen_plays_a_reply(page):
    _choose(page, "en")
    page.click(".msg-bot .replay >> nth=-1")
    page.wait_for_function("document.getElementById('reply-audio').src.indexOf('/try/replay/') > 0")


SPEAKING = """button => {
  const mark = button.closest('.msg-bot').querySelector('.msg-mark');
  return [getComputedStyle(mark).visibility, getComputedStyle(mark, '::after').opacity,
          getComputedStyle(mark, '::before').animationName];
}"""


def test_the_speaking_reply_shows_its_orb_with_a_ring(page):
    _choose(page, "en")
    _to_q1(page)
    for reply in ["q1_sector:service", "q2_purpose:term", "q2_readback:yes", "q3_amount:kishor",
                  "q4_history:never", "q5_business_type:sole_prop"]:
        _tap(page, reply)
    # The plan comes as a run of replies: one in the middle of the run has no orb until it speaks.
    middle = page.locator(".msg-bot:not(.msg-lead) .replay")
    assert middle.count() > 0
    replay = middle.last
    page.wait_for_function("!document.querySelector('.replay.is-playing')")  # the replies played aloud
    page.wait_for_timeout(450)
    assert replay.evaluate(SPEAKING)[:2] == ["hidden", "0"]
    replay.evaluate("button => button.classList.add('is-playing')")
    page.wait_for_timeout(400)
    visibility, ring, wave = replay.evaluate(SPEAKING)
    assert (visibility, ring, wave) == ("visible", "1", "speak")
    replay.evaluate("button => button.classList.remove('is-playing')")
    page.wait_for_timeout(450)
    assert replay.evaluate(SPEAKING)[:2] == ["hidden", "0"]
    # Reduced motion: the ring still shows, nothing moves.
    page.emulate_media(reduced_motion="reduce")
    replay.evaluate("button => button.classList.add('is-playing')")
    page.wait_for_timeout(400)
    assert replay.evaluate(SPEAKING) == ["visible", "1", "none"]


def test_mic_records_stops_and_cancels(page):
    _choose(page, "en")
    page.click("#record")
    page.wait_for_selector("body.is-recording")
    assert page.is_visible("#rec")
    page.wait_for_timeout(1300)
    assert page.inner_text("#timer") != "0:00"
    page.click("#record")  # stop: the voice note goes up
    page.wait_for_selector("body:not(.is-recording)")
    _settle(page)
    assert ("audio", None) in _inbound()
    count = len(_inbound())
    page.click(".orb")  # the hero orb records too
    page.wait_for_selector("body.is-recording")
    page.wait_for_timeout(400)
    page.click("#cancel")
    page.wait_for_selector("body:not(.is-recording)")
    page.wait_for_timeout(300)
    assert len(_inbound()) == count


def test_photo_upload(page):
    _choose(page, "en")
    page.set_input_files("#photo", files=[{"name": "bill.png", "mimeType": "image/png", "buffer": PNG}])
    page.wait_for_selector(".msg-me .ic-inline")
    _settle(page)
    assert _inbound()[-1][0] == "image"


def test_demo_paper_and_the_answers_card(page):
    _choose(page, "en")
    assert page.is_hidden("#demo-paper")
    _to_q1(page)
    for reply in ["q1_sector:service", "q2_purpose:term", "q2_readback:yes", "q3_amount:kishor",
                  "q4_history:never", "q5_business_type:sole_prop"]:
        _tap(page, reply)
    assert page.is_visible(".answers.in-thread")
    assert "Service" in page.inner_text(".answers.in-thread")
    _tap(page, "plan_start_ask:start_itr")
    assert page.is_visible("#demo-paper")
    page.click("#demo-paper")
    _settle(page)
    assert _inbound()[-1] == ("document", get_content().text("web_demo_paper_button", "en"))
    page.click('.answers.in-thread .answer-change[value="badlo_field_ask:q4_history"]')
    _settle(page)
    assert page.locator('.options:not(.is-spent) .option[value="q4_history:repaid"]').count() == 1
    _tap(page, "q4_history:repaid")
    assert page.locator(".answers.in-thread").count() == 2  # the updated card
    assert "Took one, repaid" in page.inner_text(".answers.in-thread >> nth=-1")


# Tabs and the progress page


def test_tabs_and_progress_actions(page, server):
    _choose(page, "en")
    _to_q1(page)
    page.click('.tab[href="/dashboard"]')
    page.wait_for_url("**/dashboard")
    page.keyboard.press("Escape")
    page.click("#suno")
    page.wait_for_function("document.getElementById('suno-audio').src.indexOf('/speak/0') > 0")
    page.click("#suno")  # a second tap stops
    page.click(".copy-link")
    page.wait_for_selector(".copy-link.is-done")
    assert "/h/" in page.evaluate("navigator.clipboard.readText()")
    page.click(".dash-actions .pill-primary")
    page.wait_for_url("**/try*")
    page.click('.tab[href="/try"]')
    page.wait_for_url("**/try")


def test_scheme_card_papers_open_on_my_progress_and_now_answers_continue_the_chat(page):
    _choose(page, "en")
    _to_q1(page)
    for reply in ["q1_sector:service", "q2_purpose:term", "q2_readback:yes", "q3_amount:kishor",
                  "q4_history:never", "q5_business_type:sole_prop"]:
        _tap(page, reply)
    card = page.locator(".scheme.in-thread")
    assert card.count() == 1
    assert card.locator(".scheme-open").get_attribute("href") == get_content().intake["routes"]["mudra"]["page"]
    assert card.locator(".scheme-open").get_attribute("target") == "_blank"
    card.locator(".scheme-steps > summary").click()
    assert get_content().text("scheme_step_eligibility", "en") in card.inner_text()
    _tap(page, "plan_start_ask:start_itr")
    page.click('.scheme.in-thread a[href="/dashboard?chosen=1#paper-D3"]')
    page.wait_for_url(re.compile(r".*/dashboard[^#]*#paper-D3$"))  # ?chosen=1 is tidied away on load
    assert page.locator("#notice.is-open").count() == 0
    assert page.evaluate("document.getElementById('paper-D3').open")
    # The paper the chat asks for now is open; a tap closes it.
    assert page.evaluate("document.getElementById('paper-D1').open")
    page.click("#paper-D1 > summary")
    assert not page.evaluate("document.getElementById('paper-D1').open")
    # Answering what to do now continues the chat.
    page.click('.now-card .option[value="d1_ask:how"]')
    page.wait_for_url("**/try?chosen=1")
    assert get_content().text("d1_how", "en")[:40] in page.inner_text("#thread")


def test_whatsapp_status_link_continue_here(page):
    with session_scope() as db:
        db.add(User(channel="meta", wa_id="919800000055", language="en", stage="S1", first_name="Ravi"))
    with session_scope() as db:
        token = db.exec(select(User)).one().status_token
    page.goto(f"/s/{token}?chosen=1")
    assert "Ravi" not in page.content()
    page.click(".continue-form button")
    page.wait_for_url("**/try")
    page.goto("/dashboard?chosen=1")
    assert "Namaste, Ravi" in page.inner_text(".dash-title")


# JavaScript off: every form still submits


def test_forms_work_without_javascript(chrome, server):
    context = chrome.new_context(java_script_enabled=False, base_url=server, viewport={"width": 1024, "height": 800})
    page = context.new_page()
    page.goto("/try")
    page.click('.notice-body:not([hidden]) .pill-primary')  # Hindi by default
    page.wait_for_url("**/try?chosen=1")
    with page.expect_navigation():
        page.click('.options .option[value="consent_ask:start"]')
    assert ("interactive", "consent_ask:start") in _inbound()
    page.fill("#text", "namaste")
    with page.expect_navigation():
        page.press("#text", "Enter")
    assert _inbound()[-1] == ("text", "namaste")
    page.click(".lang-btn")  # #notice opens through :target
    assert page.is_visible("#notice .notice-card")
    page.select_option("#notice-lang", "en")
    with page.expect_navigation():
        page.click('.notice-body[data-lang="hi"] .pill-primary')
    assert page.get_attribute("html", "lang") == "en"
    page.click('.tab[href="/dashboard"]')
    page.wait_for_url("**/dashboard")
    context.close()


# Layout rules on every page


@pytest.mark.parametrize("width,scale", [(320, "100%"), (390, "200%"), (1440, "100%")])
def test_no_sideways_scroll_and_big_tap_targets(page, width, scale):
    _choose(page, "en")
    _to_paper_step(page)
    with session_scope() as db:
        token = db.exec(select(User)).one().status_token
    page.set_viewport_size({"width": width, "height": 800})
    for path in ("/try?chosen=1", "/dashboard?chosen=1", "/loan?chosen=1", f"/s/{token}?chosen=1", "/sim/filing", "/privacy",
                 "/integrations"):
        page.goto(path)
        page.evaluate(f"document.documentElement.style.fontSize = '{scale}'")
        page.wait_for_timeout(60)
        overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert overflow <= 0, f"{path} at {width}px / {scale}: {overflow}px sideways"
        small = page.evaluate("""() => Array.from(document.querySelectorAll(
              '.option, .mic, .send, .tab, .lang-btn, .answer-change, .pill-primary, .pill-quiet, .icon-btn'))
            .filter(el => el.offsetParent !== null && !el.closest('#notice'))
            .map(el => [el.className, el.getBoundingClientRect().height])
            .filter(([, h]) => h < 47.5)""")
        assert small == [], f"{path}: tap targets under 48px: {small}"
        if path.startswith("/try"):  # send and mic stay side by side, inside the composer
            send, mic, box = (page.locator(selector).bounding_box() for selector in ("#send", "#record", "#composer"))
            assert abs(send["y"] - mic["y"]) < 1 and mic["x"] > send["x"]
            assert mic["x"] + mic["width"] <= box["x"] + box["width"] + 0.5
