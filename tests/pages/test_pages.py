"""Cheap-phone pages: /try, /s/{token}, /sim/filing, handoff, integrations, /admin, /privacy."""

from datetime import datetime, timezone
from html import unescape
from pathlib import Path

from sqlalchemy import text
from sqlmodel import select

from app import config
from app.content import get_content
from app.db import session_scope
from app.models import Document, Itr, LoanWarning, MessageLog, Profile, Reminder, User
from app.pages.badges import integration_status
from app.pages.data import control_label


def _choose(client, lang="en"):
    page = client.post("/try/language", data={"lang": lang}, follow_redirects=True)
    assert page.status_code == 200
    return page


def test_try_starts_on_the_language_picker(client):
    page = client.get("/try")
    assert page.status_code == 200
    body = page.text
    for title in ("हिन्दी", "English", "ગુજરાતી", "मराठी", "தமிழ்", "తెలుగు"):
        assert title in body
    trust = get_content().text("trust_line", "en")
    greeting = get_content().text("greeting", "ta")
    assert trust in body
    assert greeting in body
    assert 'id="record"' not in body
    ui = get_content().rules["ui"]
    assert f"--tap: {ui['min_tap_target_px']}px" in body
    assert f"--body-px: {ui['min_body_font_px']}" in body


def test_language_choice_opens_the_chat_in_that_language(client):
    page = _choose(client, "en")
    body = unescape(page.text)
    assert get_content().text("greeting", "en") in body
    assert get_content().text("trust_line", "en") in body
    assert get_content().text("web_demo_banner", "en") in body
    assert get_content().text("web_demo_paper_button", "en") in body
    assert get_content().text("try_mic_help_chrome_safari", "en") in body
    assert "Open this page in Chrome or Safari" in body
    assert control_label("record", "en") in body
    assert "65536" in body
    assert 'id="reply-audio"' in body
    assert "autoplay" not in body
    tamil = _choose(client, "ta")
    assert get_content().text("greeting", "en") in tamil.text
    assert get_content().text("language_changed", "ta", language_name="தமிழ்") in tamil.text


def test_unknown_language_is_refused(client):
    assert client.post("/try/language", data={"lang": "fr"}).status_code == 400


def test_recorder_script_follows_the_cheap_phone_rules(client):
    script = client.get("/pages-static/try.js").text
    assert script.index("audio/webm;codecs=opus") < script.index("audio/mp4")
    assert "isTypeSupported" in script
    assert "getUserMedia" in script
    assert "imageOrientation" in script
    assert "heic" in script
    assert "photo_max_long_side_px" in script
    assert "photo_jpeg_quality" in script
    assert "max_recording_seconds" in script
    assert "min_recording_seconds" in script
    assert "saved !== true" in script
    assert "pointerdown" not in script
    assert "mousedown" not in script
    show_help = script.split("function showMicHelp")[1].split("function ")[0]
    assert "userAgent" not in show_help
    assert "userAgent" in script
    css = Path("app/pages/static/pages.css").read_text(encoding="utf-8")
    assert "overflow-x: hidden" in css
    assert "0.0625rem" in css
    assert "[hidden]" in css
    assert "width: 320" not in css
    assert "@font-face" not in css


def test_chunked_upload_is_resumable_and_deduped(client):
    _choose(client, "en")
    message_id = "upload-msg-1"
    first = client.post(
        "/try/upload",
        data={"message_id": message_id, "index": 0, "total": 2, "mime": "audio/webm", "filename": "note.webm"},
        files={"chunk": ("note.webm", b"\xff\x00", "audio/webm")},
    )
    assert first.status_code == 200
    assert first.json()["saved"] is False
    status = client.get("/try/upload", params={"message_id": message_id}).json()
    assert status["received_indexes"] == [0]
    assert status["saved"] is False
    clash = client.post(
        "/try/upload",
        data={"message_id": message_id, "index": 0, "total": 2, "mime": "audio/webm", "filename": "note.webm"},
        files={"chunk": ("note.webm", b"\x01\x02", "audio/webm")},
    )
    assert clash.status_code == 409
    done = client.post(
        "/try/upload",
        data={"message_id": message_id, "index": 1, "total": 2, "mime": "audio/webm", "filename": "note.webm"},
        files={"chunk": ("note.webm", b"\xfe\x00", "audio/webm")},
    )
    assert done.status_code == 200
    body = done.json()
    assert body["saved"] is True
    assert body["messages"][0]["id"] == "greeting"
    assert body["messages"][0]["replay"].startswith("/try/replay/")
    again = client.post(
        "/try/upload",
        data={"message_id": message_id, "index": 0, "total": 1, "mime": "audio/webm", "filename": "note.webm"},
        files={"chunk": ("note.webm", b"\x00", "audio/webm")},
    )
    assert again.json()["saved"] is True
    with session_scope() as db:
        heard = db.exec(select(MessageLog).where(MessageLog.direction == "in", MessageLog.type == "audio")).all()
    assert len(heard) == 1
    assert client.post(
        "/try/upload",
        data={"message_id": "../secret", "index": 0, "total": 1, "mime": "audio/webm"},
        files={"chunk": ("n.webm", b"\x00", "audio/webm")},
    ).status_code == 400
    replay = client.get(body["messages"][0]["replay"])
    assert replay.status_code == 200
    assert replay.headers["content-type"].startswith("audio/wav")
    assert replay.content.startswith(b"RIFF")


def test_demo_paper_is_labelled(client):
    _choose(client, "en")
    page = client.post("/try/demo-paper", follow_redirects=True)
    assert get_content().text("web_demo_paper_button", "en") in page.text
    with session_scope() as db:
        sent = db.exec(select(MessageLog).where(MessageLog.direction == "in").order_by(MessageLog.id)).all()
    assert get_content().text("web_demo_paper_button", "en") in [row.text for row in sent]


def _borrower(name="SecretName"):
    with session_scope() as db:
        user = User(channel="web", web_session=f"web-{name}", language="en", first_name=name, stage="S0")
        db.add(user)
        db.flush()
        db.add(Profile(user_id=user.id, business_pan="SECRET-PAN-VALUE", route="mudra"))
        db.add(
            Document(
                user_id=user.id,
                code="D4",
                status="received",
                extracted_json={"pan": "SECRET-PAN-VALUE"},
                file_path="secret-file-path-value",
            )
        )
        db.add(LoanWarning(user_id=user.id, code="W_NO_ITR", bucket="fix", where="D3", status="open"))
        db.flush()
        user_id, token = user.id, user.status_token
    with session_scope() as db:
        db.execute(text("UPDATE documents SET provenance_level = 'L3' WHERE user_id = :id"), {"id": user_id})
    return user_id, token


def test_status_page_has_suno_and_no_pii(client):
    user_id, token = _borrower()
    with session_scope() as db:
        before = db.get(User, user_id).last_inbound_at
        logs = len(db.exec(select(MessageLog)).all())
    page = client.get(f"/s/{token}")
    assert page.status_code == 200
    body = page.text
    assert "SecretName" not in body
    assert "SECRET-PAN-VALUE" not in body
    assert "secret-file-path-value" not in body
    assert get_content().text("suno_button_label", "en") in body
    assert 'id="suno-audio"' in body
    assert "autoplay" not in body
    assert "No ITR, and banks ask for ITRs" in body
    # The provenance level is not shown (random tokens in attribute values may contain any letters).
    import re

    assert "L3" not in re.sub(r'(value|data-copy|data-clips|data-cache-key)="[^"]*"', "", body)
    assert "Things to look at" in body
    speak = client.get(f"/s/{token}/speak/0")
    assert speak.content.startswith(b"RIFF")
    with session_scope() as db:
        assert db.get(User, user_id).last_inbound_at == before
        assert len(db.exec(select(MessageLog)).all()) == logs
    assert client.get("/s/missing-token-value").status_code == 404


def test_handoff_shows_provenance_badges(client):
    _user_id, token = _borrower("HandoffPerson")
    page = client.get(f"/s/{token}/handoff")
    body = page.text
    assert "L3" in body
    assert "Reprint passing integrity checks, draft analysis only" in body
    assert "Exclude figures from filing" in body
    assert "SECRET-PAN-VALUE" not in body
    assert 'data-service="whatsapp"' in body
    with session_scope() as db:
        db.execute(text("UPDATE documents SET provenance_level = 'L1' WHERE code = 'D4'"))
    ready = client.get(f"/s/{token}/handoff")
    assert "AA-fetched bank-signed statement" in ready.text
    assert "Exclude figures from filing" not in ready.text


def test_filing_simulation_is_scoped_and_plain(client):
    _choose(client, "en")
    session = client.cookies.get("uv_session")
    with session_scope() as db:
        owner = db.exec(select(User).where(User.web_session == session)).one()
        other = User(channel="web", web_session="someone-else-session", language="en")
        db.add(other)
        db.flush()
        db.add(Itr(user_id=owner.id, client_status="PENDING", ack_no="ACK-OWNER"))
        db.add(Itr(user_id=other.id, client_status="PENDING", ack_no="ACK-OTHER-PERSON"))
    page = client.get("/sim/filing")
    assert page.status_code == 200
    assert "<h1>Filing simulation</h1>" in page.text
    assert "ACK-OWNER" in page.text
    assert "ACK-OTHER-PERSON" not in page.text
    assert "incometax" not in page.text.lower()
    assert "government" not in page.text.lower()
    assert "Approve" in page.text
    assert "autoplay" not in page.text
    approved = client.post("/sim/filing/approve", follow_redirects=True)
    assert "Approval received, thank you" in approved.text
    assert "SIMULATED" in approved.text
    client.cookies.clear()
    anonymous = client.get("/sim/filing")
    assert "ACK-OWNER" not in anonymous.text
    assert "<h1>Filing simulation</h1>" in anonymous.text


def test_integration_badges(client, monkeypatch):
    page = client.get("/integrations")
    assert 'data-service="whatsapp"' in page.text
    assert 'data-badge="Live"' in page.text
    assert 'data-service="eri"' in page.text and 'data-badge="Spec-mock"' in page.text
    assert 'data-service="aa"' in page.text
    assert 'data-contract="Sandbox"' in page.text
    monkeypatch.setenv("STT_PROVIDER", "vendor")
    monkeypatch.setenv("STT_API_KEY", "test-key")
    config.get_settings.cache_clear()
    badges = {item["service"]: item["badge"] for item in integration_status()}
    assert badges["stt"] == "Live"
    assert badges["tts"] == "Spec-mock"
    assert badges["whatsapp"] == "Live"
    assert badges["eri"] == "Spec-mock"
    assert badges["aa"] == "Spec-mock"


def test_admin_gates_fast_forward_and_reset(client, monkeypatch):
    assert client.get("/admin").status_code == 403
    monkeypatch.setenv("ADMIN_PASSWORD", "secret-admin")
    config.get_settings.cache_clear()
    form = client.get("/admin")
    assert form.status_code == 200
    assert "ADMIN_PASSWORD" in form.text
    assert client.post("/admin/login", data={"password": "nope"}).status_code == 403
    client.post("/admin/login", data={"password": "secret-admin"})
    user_id, token = _borrower("AdminVisible")
    with session_scope() as db:
        db.add(Reminder(user_id=user_id, kind="wait_countdown", due_at=datetime(2026, 6, 15, tzinfo=timezone.utc)))
        db.add(Itr(user_id=user_id, client_status="PENDING"))
    board = client.get("/admin")
    assert board.status_code == 200
    assert "AdminVisible" in board.text
    assert "fast-forward one month" in board.text
    assert "reset user" in board.text
    assert 'data-badge="Live"' in board.text
    client.post("/admin/fast-forward", data={"user_id": user_id}, follow_redirects=True)
    with session_scope() as db:
        reminder = db.exec(select(Reminder).where(Reminder.user_id == user_id)).one()
        assert reminder.due_at.month == 5
    client.post("/admin/approve", data={"user_id": user_id}, follow_redirects=True)
    with session_scope() as db:
        assert db.get(Itr, user_id).approved_at is not None
    client.post("/admin/reset", data={"user_id": user_id}, follow_redirects=True)
    with session_scope() as db:
        user = db.get(User, user_id)
        assert user.stage == "S0"
        assert user.first_name is None
        assert user.status_token != token
        assert db.exec(select(Document).where(Document.user_id == user_id)).first() is None
    audit = Path(config.get_settings().files_dir) / "admin-audit.jsonl"
    assert "reset user" in audit.read_text(encoding="utf-8")


def test_privacy_page_uses_only_catalogue_lines(client):
    page = client.get("/privacy")
    assert page.status_code == 200
    assert get_content().text("trust_line", "hi") in page.text
    assert get_content().text("trust_promise", "en") in page.text
    assert get_content().text("never_password", "en") in page.text
    assert "Privacy policy" not in page.text
    assert "autoplay" not in page.text
    assert client.get("/privacy/speak/0").content.startswith(b"RIFF")


def test_service_worker_and_dockerfile():
    worker = Path("app/pages/static/sw.js").read_text(encoding="utf-8")
    assert "caches" in worker
    docker = Path("Dockerfile").read_text(encoding="utf-8")
    assert "ffmpeg" in docker
    assert ".env" not in docker
    assert "python:3.11" in docker


# --- the redesigned portal -------------------------------------------------


def test_home_opens_the_portal(client):
    page = client.get("/", follow_redirects=False)
    assert page.status_code == 307
    assert page.headers["location"] == "/try"


def test_language_popup_opens_on_every_visit_but_not_right_after_choosing(client):
    first = client.get("/try")
    assert 'class="notice is-open"' in first.text
    assert 'data-must-choose="yes"' in first.text
    chosen = _choose(client, "en")
    assert 'class="notice is-open"' not in chosen.text
    refreshed = client.get("/try")
    assert 'class="notice is-open"' in refreshed.text
    assert 'data-must-choose="no"' in refreshed.text
    for code in ("hi", "en", "gu", "mr", "ta", "te"):
        assert get_content().text("scam_guard_notice", code) in unescape(refreshed.text)
    assert 'class="lang-btn"' in refreshed.text


def test_choosing_the_same_language_again_says_nothing_new(client):
    _choose(client, "en")
    _choose(client, "en")
    with session_scope() as db:
        changed = db.exec(select(MessageLog).where(MessageLog.message_id == "language_changed")).all()
    assert changed == []


def test_popup_notice_can_be_heard_in_each_language(client):
    for code in ("hi", "ta"):
        clip = client.get(f"/try/notice/speak/{code}/0")
        assert clip.status_code == 200
        assert clip.content.startswith(b"RIFF")
    assert client.get("/try/notice/speak/fr/0").status_code == 404
    assert client.get("/try/notice/speak/hi/9").status_code == 404


def test_live_chat_gets_replies_as_json(client):
    _choose(client, "en")
    sent = client.post("/try/send", data={"text": "hello"}, headers={"Accept": "application/json"})
    assert sent.status_code == 200
    body = sent.json()
    assert body["heard"] == "hello"
    assert body["messages"]
    assert body["messages"][0]["replay"].startswith("/try/replay/")
    assert "options" in body["messages"][0]
    demo = client.post("/try/demo-paper", headers={"Accept": "application/json"})
    assert demo.json()["heard"] == get_content().text("web_demo_paper_button", "en")


def test_live_chat_shows_a_tapped_button_by_its_title(client):
    _choose(client, "en")
    sent = client.post("/try/send", data={"reply": "consent_ask:start"}, headers={"Accept": "application/json"})
    title = next(b.title for b in get_content().message("consent_ask", "en").buttons if b.option == "start")
    assert sent.json()["heard"] == title
    page = client.get("/try")
    assert title in page.text
    assert "consent_ask:start</p>" not in page.text


def test_whatsapp_status_link_becomes_my_progress_in_this_browser(client):
    with session_scope() as db:
        user = User(channel="meta", wa_id="919800000001", language="hi", stage="S3")
        db.add(user)
        db.flush()
        db.add(Document(user_id=user.id, code="D1", status="received"))
        token = user.status_token
    status = client.get(f"/s/{token}")
    assert status.status_code == 200
    assert get_content().text("try_nav_progress", "hi") in status.text
    assert get_content().text("progress_status_done", "hi") in status.text
    assert client.cookies.get("uv_case") == token
    # My progress goes to /dashboard, which opens the WhatsApp case this browser opened.
    assert 'href="/dashboard"' in status.text
    progress = client.get("/dashboard", follow_redirects=False)
    assert progress.status_code == 303
    assert progress.headers["location"] == f"/s/{token}"


def test_web_chat_progress_tab_points_to_its_own_case(client):
    chat = _choose(client, "en")
    with session_scope() as db:
        user = db.exec(select(User).where(User.channel == "web")).first()
        token = user.status_token
    assert 'href="/dashboard"' in chat.text
    progress = client.get("/dashboard")
    assert progress.status_code == 200
    assert f"/s/{token}/speak/0" in progress.text  # the page reads out this browser's own case


def test_status_page_language_can_be_switched_without_writing(client):
    user_id, token = _borrower()
    english = client.get(f"/s/{token}")
    assert get_content().text("progress_papers_heading", "en") in english.text
    hindi = client.get(f"/s/{token}?lang=hi")
    assert get_content().text("progress_papers_heading", "hi") in hindi.text
    assert f"/s/{token}/speak/0?lang=hi" in hindi.text
    assert client.get(f"/s/{token}/speak/0?lang=hi").content.startswith(b"RIFF")
    with session_scope() as db:
        assert db.get(User, user_id).language == "en"
