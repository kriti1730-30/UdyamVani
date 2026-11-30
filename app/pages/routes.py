"""HTTP routes for the cheap-phone pages. Templates only show catalogue text."""

from __future__ import annotations

import hmac
import hashlib
import json
import secrets
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.channels.base import InboundMessage
from app.channels.web import SESSION
from app.config import get_settings
from app.pages import badges, data, qr, records, uploads
from app.pages.data import control_label
from app.speech import get_tts

router = APIRouter()
TEMPLATES = Path(__file__).with_name("templates")
STATIC = Path(__file__).with_name("static")
LANG_COOKIE = "uv_lang"
SESSION_COOKIE = "uv_session"
ADMIN_COOKIE = "uv_admin"

_env = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=select_autoescape(["html"]),
)


def _render(name: str, **context: object) -> HTMLResponse:
    lang = str(context.get("lang") or get_settings().default_language)
    context.setdefault("lang", lang)
    context.setdefault("ui", data.ui())
    context["product"] = data.product_name(lang)
    context.setdefault("integrations", badges.integration_status())
    context.setdefault("suno", data.text("suno_button_label", lang))
    html = _env.get_template(name).render(**context)
    return HTMLResponse(html)


def _cookies(response: Response, request: Request, lang: str, session: str) -> None:
    from app.content import get_content

    max_age = int(get_content().rules["deletion"]["web_demo_sessions_hours"]) * 3600
    secure = request.url.scheme == "https"
    for key, value in ((LANG_COOKIE, lang), (SESSION_COOKIE, session)):
        response.set_cookie(
            key,
            value,
            max_age=max_age,
            httponly=True,
            samesite="lax",
            secure=secure,
            path="/",
        )


def _chat(request: Request) -> tuple[str, str] | None:
    lang = request.cookies.get(LANG_COOKIE, "")
    session = request.cookies.get(SESSION_COOKIE, "")
    if lang not in data.languages() or not SESSION.match(session):
        return None
    user = records.web_user(session)
    if user is None:
        return None
    return session, user.language or lang


def _page_lang(request: Request) -> str:
    chosen = request.cookies.get(LANG_COOKIE, "")
    if chosen in data.languages():
        return chosen
    return get_settings().default_language


def _wants_json(request: Request) -> bool:
    return request.headers.get("x-udyamvani") == "1"


def _shell(request: Request, lang: str, tab: str, application: str | None = None) -> dict[str, object]:
    """The tab bar, the orb, and the words those controls use."""
    if application is None:
        application = ""
        chat = _chat(request)
        if chat:
            user = records.web_user(chat[0])
            if user:
                application = f"/s/{user.status_token}"
    number = data.whatsapp_number()
    wa_url = f"https://wa.me/{number}" if number else ""
    help_text = data.text("try_mic_help_chrome_safari", lang)
    step1, step2 = data.two_steps(help_text)
    config = {
        "ui": data.ui(),
        "chunkBytes": 64 * 1024,
        "application": application or "",
        "micHelp": help_text,
    }
    return {
        "shell": True,
        "tab": tab,
        "labels": {
            key: data.site_label(key, lang)
            for key in (
                "home", "talk", "progress", "papers", "whatsapp", "talk_here",
                "done", "pending", "not_needed", "help", "next",
            )
        },
        "application_href": application or "/me",
        "wa_url": wa_url,
        "wa_qr": qr.svg(wa_url) if wa_url else "",
        "mic_step1": step1,
        "mic_step2": step2,
        "silent": data.text("silent_audio_try", lang),
        "controls": {
            key: control_label(key, lang)
            for key in ("record", "stop", "cancel", "photo", "send", "saved", "type")
        },
        "config_json": json.dumps(config).replace("<", "\\u003c"),
    }


def _wav(text: str, lang: str) -> Response:
    audio = get_tts().speak(text, lang)
    return Response(content=audio, media_type="audio/wav")


def _file(root: Path, name: str) -> FileResponse:
    if not name or "/" in name or "\\" in name or name.startswith("."):
        raise HTTPException(status_code=404)
    path = (root / name).resolve()
    if path.parent != root.resolve() or not path.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(path)


def _static(name: str) -> FileResponse:
    return _file(STATIC, name)


HERO_IMAGES = {"hero-480.webp", "hero-800.webp", "hero-1376.webp"}
HOME_SPEAK = {
    "hero": ("greeting", "welcome"),
    "trust": ("trust_line",),
    "how-1": ("site_how_1_title", "site_how_1_body"),
    "how-2": ("site_how_2_title", "site_how_2_body"),
    "how-3": ("site_how_3_title", "site_how_3_body"),
    "whatsapp": ("site_action_whatsapp",),
    "steps": ("site_how_1_body", "site_how_2_body", "site_how_3_body"),
}


@router.get("/pages-static/{name}")
def page_asset(name: str) -> FileResponse:
    return _static(name)


@router.get("/pages-static/img/{name}")
def page_image(name: str) -> FileResponse:
    if name not in HERO_IMAGES:
        raise HTTPException(status_code=404)
    return _file(STATIC / "img", name)


@router.get("/sw.js")
def service_worker() -> FileResponse:
    response = _static("sw.js")
    response.headers["Service-Worker-Allowed"] = "/"
    return response


# --- Home, Talk, My application ------------------------------------------


@router.get("/")
def home(request: Request) -> HTMLResponse:
    lang = _page_lang(request)
    steps = [
        {
            "n": str(number),
            "title": data.text(f"site_how_{number}_title", lang),
            "body": data.text(f"site_how_{number}_body", lang),
            "speak": f"/home/speak/how-{number}",
        }
        for number in (1, 2, 3)
    ]
    return _render(
        "home.html",
        title=data.product_name(lang),
        lang=lang,
        headline=data.text("greeting", lang),
        welcome=data.text("welcome", lang),
        trust=data.text("trust_line", lang),
        steps=steps,
        choices=data.language_choices(),
        language_button=data.list_button("language_ask", lang),
        **_shell(request, lang, "home"),
    )


@router.get("/papers")
def papers_page(request: Request) -> HTMLResponse:
    lang = _page_lang(request)
    cards = data.paper_cards(lang)
    return _render(
        "papers.html",
        title=data.product_name(lang),
        lang=lang,
        papers=cards,
        section_speak=",".join(card["speak"] for card in cards),
        **_shell(request, lang, "papers"),
    )


@router.get("/papers/speak/{code}")
def papers_speak(code: str, request: Request) -> Response:
    lang = _page_lang(request)
    for card in data.paper_cards(lang):
        if card["code"] == code:
            spoken = " ".join(part for part in (card["name"], card["who"], card["steps"]) if part)
            return _wav(spoken, lang)
    raise HTTPException(status_code=404)


@router.get("/home/speak/{key}")
def home_speak(key: str, request: Request) -> Response:
    message_ids = HOME_SPEAK.get(key)
    if message_ids is None:
        raise HTTPException(status_code=404)
    lang = _page_lang(request)
    return _wav(" ".join(data.text(message_id, lang) for message_id in message_ids), lang)


@router.post("/language")
def choose_page_language(request: Request, lang: str = Form(), next_path: str = Form("/")) -> Response:
    """Set the page language. Does not start a chat and does not search for a person."""
    if lang not in data.languages():
        raise HTTPException(status_code=400, detail="unknown language")
    if not next_path.startswith("/") or next_path.startswith("//") or "\\" in next_path:
        next_path = "/"
    chat = _chat(request)
    if chat:
        records.set_web_language(chat[0], lang)
    response = RedirectResponse(next_path, status_code=303)
    from app.content import get_content

    max_age = int(get_content().rules["deletion"]["web_demo_sessions_hours"]) * 3600
    response.set_cookie(
        LANG_COOKIE,
        lang,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )
    return response


@router.get("/me")
def my_application(request: Request) -> Response:
    """His application, from the browser session. No search by phone, PAN, or name."""
    chat = _chat(request)
    if chat:
        user = records.web_user(chat[0])
        if user:
            return RedirectResponse(f"/s/{user.status_token}", status_code=303)
    lang = _page_lang(request)
    return _render(
        "application_gate.html",
        title=data.product_name(),
        lang=lang,
        trust=data.text("trust_line", lang),
        **_shell(request, lang, "progress"),
    )


@router.get("/try")
def try_page(request: Request) -> HTMLResponse:
    chat = _chat(request)
    if chat is None:
        lang = get_settings().default_language
        return _render(
            "try_picker.html",
            title=data.product_name(lang),
            ask=data.text("language_ask", lang),
            choices=data.language_choices(),
            greetings={code: data.text("greeting", code) for code in data.languages()},
            trust={code: data.text("trust_line", code) for code in data.languages()},
            lang=lang,
            **_shell(request, lang, "talk"),
        )
    session, lang = chat
    user = records.web_user(session)
    assert user is not None
    messages = records.thread_messages(user.id, lang)
    for message in messages:
        message["buttons"] = data.buttons_for(message["message_id"], lang) if message["direction"] == "out" else []
    return _render(
        "try_chat.html",
        title=data.product_name(lang),
        lang=lang,
        messages=messages,
        banner=data.text("web_demo_banner", lang),
        trust=data.text("trust_line", lang),
        demo_label=data.text("web_demo_paper_button", lang),
        language_button=data.list_button("language_ask", lang),
        choices=data.language_choices(),
        **_shell(request, lang, "talk"),
    )


@router.post("/try/language")
def choose_language(request: Request, lang: str = Form()) -> Response:
    from app import engine

    if lang not in data.languages():
        raise HTTPException(status_code=400, detail="unknown language")
    session = request.cookies.get(SESSION_COOKIE) or secrets.token_urlsafe(16)
    if not SESSION.match(session):
        session = secrets.token_urlsafe(16)
    user_id = records.set_web_language(session, lang)
    replies: list = []
    if records.has_outbound(user_id):
        changed = data.text("language_changed", lang, language_name=data.native_name(lang))
        records.log_outbound(user_id, "language_changed", changed, lang)
    else:
        replies = engine.handle(
            InboundMessage(
                channel="web",
                user_key=session,
                type="text",
                message_id=f"web.{secrets.token_hex(8)}",
                text="",
            )
        )
    if _wants_json(request):
        response = JSONResponse(uploads.turn_payload(session, replies))
        _cookies(response, request, lang, session)
        return response
    response = RedirectResponse("/try", status_code=303)
    _cookies(response, request, lang, session)
    return response


@router.post("/try/send")
def send_chat(request: Request, text: str = Form(""), reply: str = Form("")) -> RedirectResponse:
    from app import engine

    chat = _chat(request)
    if chat is None:
        return RedirectResponse("/try", status_code=303)
    session, _lang = chat
    inbound = InboundMessage(
        channel="web",
        user_key=session,
        type="interactive" if reply else "text",
        message_id=f"web.{secrets.token_hex(8)}",
        text=None if reply else text,
        reply_id=reply or None,
    )
    replies = engine.handle(inbound)
    if _wants_json(request):
        return JSONResponse(uploads.turn_payload(session, replies))
    return RedirectResponse("/try", status_code=303)


@router.post("/try/demo-paper")
def demo_paper(request: Request) -> RedirectResponse:
    from app import engine

    chat = _chat(request)
    if chat is None:
        return RedirectResponse("/try", status_code=303)
    session, lang = chat
    replies = engine.handle(
        InboundMessage(
            channel="web",
            user_key=session,
            type="text",
            message_id=f"web.{secrets.token_hex(8)}",
            text=data.text("web_demo_paper_button", lang),
        )
    )
    if _wants_json(request):
        return JSONResponse(uploads.turn_payload(session, replies))
    return RedirectResponse("/try", status_code=303)


@router.post("/try/upload")
async def upload_chunk(
    request: Request,
    message_id: str = Form(),
    index: int = Form(),
    total: int = Form(),
    mime: str = Form(),
    filename: str = Form("upload.bin"),
    caption: str = Form(""),
    chunk: UploadFile | None = None,
) -> dict[str, object]:
    chat = _chat(request)
    if chat is None or chunk is None:
        raise HTTPException(status_code=400, detail="choose a language before uploading")
    session, _lang = chat
    payload = await chunk.read()
    return await uploads.accept_async(session, message_id, index, total, mime, filename, payload, caption)


@router.get("/try/upload")
def upload_status(request: Request, message_id: str) -> dict[str, object]:
    chat = _chat(request)
    if chat is None:
        raise HTTPException(status_code=400, detail="choose a language before uploading")
    session, _lang = chat
    return uploads.status(session, message_id)


@router.get("/try/replay/{log_id}")
def replay(log_id: int, request: Request) -> Response:
    chat = _chat(request)
    if chat is None:
        raise HTTPException(status_code=404)
    session, _lang = chat
    found = records.outbound_for_replay(session, log_id)
    if found is None:
        raise HTTPException(status_code=404)
    body, lang = found
    return _wav(body, lang)


# --- /s/{token} and lender handoff ----------------------------------------


def _borrower(token: str):
    user = records.user_by_token(token)
    if user is None or user.deleted_at is not None:
        raise HTTPException(status_code=404)
    lang = user.language or get_settings().default_language
    return user, lang


@router.get("/s/{token}")
def status_page(token: str, request: Request) -> HTMLResponse:
    user, lang = _borrower(token)
    view = records.status_view(user, lang)
    response = _render(
        "status.html",
        title=data.product_name(),
        lang=lang,
        token=token,
        view=view,
        cache_key=f"uv-status-{token}",
        **_shell(request, lang, "progress", application=f"/s/{token}"),
    )
    response.headers["Cache-Control"] = "private"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@router.get("/s/{token}/speak/{index}")
def status_speak(token: str, index: int) -> Response:
    user, lang = _borrower(token)
    spoken = records.status_view(user, lang)["spoken"]
    if index < 0 or index >= len(spoken):
        raise HTTPException(status_code=404)
    return _wav(spoken[index], lang)


@router.get("/s/{token}/handoff")
def handoff_page(token: str) -> HTMLResponse:
    user, lang = _borrower(token)
    view = records.handoff_view(user, lang)
    response = _render(
        "handoff.html",
        title=data.product_name(),
        lang=lang,
        token=token,
        view=view,
    )
    response.headers["Cache-Control"] = "private"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@router.get("/s/{token}/handoff/speak/{index}")
def handoff_speak(token: str, index: int) -> Response:
    user, lang = _borrower(token)
    spoken = records.handoff_view(user, lang)["spoken"]
    if index < 0 or index >= len(spoken):
        raise HTTPException(status_code=404)
    return _wav(spoken[index], lang)


# --- /sim/filing -----------------------------------------------------------


@router.get("/sim/filing")
def filing_page(request: Request) -> HTMLResponse:
    chat = _chat(request)
    user = None if chat is None else records.web_user(chat[0])
    lang = get_settings().default_language if chat is None else chat[1]
    view = records.filing_view(user, lang)
    return _render("sim.html", title="Filing simulation", lang=lang, view=view, page_title="Filing simulation")


@router.post("/sim/filing/approve")
def filing_approve(request: Request) -> RedirectResponse:
    chat = _chat(request)
    if chat is not None:
        user = records.web_user(chat[0])
        if user is not None:
            records.approve_itr(user.id)
    return RedirectResponse("/sim/filing", status_code=303)


@router.get("/sim/filing/speak/{index}")
def filing_speak(index: int, request: Request) -> Response:
    chat = _chat(request)
    user = None if chat is None else records.web_user(chat[0])
    lang = get_settings().default_language if chat is None else chat[1]
    spoken = records.filing_view(user, lang)["spoken"]
    if index < 0 or index >= len(spoken):
        raise HTTPException(status_code=404)
    return _wav(spoken[index], lang)


# --- integrations, admin, privacy ------------------------------------------


@router.get("/integrations")
def integrations_page() -> HTMLResponse:
    lang = get_settings().default_language
    return _render("integrations.html", title=data.product_name(), lang=lang)


def _admin_digest(password: str) -> str:
    return hmac.new(password.encode("utf-8"), b"udyamvani-admin", hashlib.sha256).hexdigest()


def _admin_open(request: Request) -> bool:
    password = get_settings().admin_password
    if not password:
        return False
    given = request.cookies.get(ADMIN_COOKIE, "")
    expected = _admin_digest(password)
    if len(given) != len(expected):
        return False
    return hmac.compare_digest(given, expected)


def _audit(action: str, user_id: int) -> None:
    from app.models import utcnow

    path = Path(get_settings().files_dir)
    path.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"at": utcnow().isoformat(), "action": action, "user_id": user_id})
    with (path / "admin-audit.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


@router.get("/admin")
def admin_page(request: Request) -> HTMLResponse:
    if not get_settings().admin_password:
        raise HTTPException(status_code=403)
    if not _admin_open(request):
        return _render("admin_login.html", title=data.product_name(), lang=get_settings().default_language)
    return _render(
        "admin.html",
        title=data.product_name(),
        lang=get_settings().default_language,
        users=records.admin_snapshot(),
    )


@router.post("/admin/login")
def admin_login(request: Request, password: str = Form("")) -> Response:
    expected = get_settings().admin_password
    if not expected:
        raise HTTPException(status_code=403)
    given_hash = hashlib.sha256(password.encode("utf-8")).digest()
    expected_hash = hashlib.sha256(expected.encode("utf-8")).digest()
    if not hmac.compare_digest(given_hash, expected_hash):
        raise HTTPException(status_code=403)
    response = RedirectResponse("/admin", status_code=303)
    response.set_cookie(
        ADMIN_COOKIE,
        _admin_digest(expected),
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )
    return response


@router.post("/admin/fast-forward")
def admin_fast_forward(request: Request, user_id: int = Form()) -> RedirectResponse:
    _require_admin(request)
    if records.user_by_id(user_id) is None:
        raise HTTPException(status_code=404)
    records.fast_forward(user_id)
    _audit("fast-forward", user_id)
    return RedirectResponse("/admin", status_code=303)


@router.post("/admin/approve")
def admin_approve(request: Request, user_id: int = Form()) -> RedirectResponse:
    _require_admin(request)
    if records.user_by_id(user_id) is None:
        raise HTTPException(status_code=404)
    records.approve_itr(user_id)
    _audit("approve consent", user_id)
    return RedirectResponse("/admin", status_code=303)


@router.post("/admin/reset")
def admin_reset(request: Request, user_id: int = Form()) -> RedirectResponse:
    _require_admin(request)
    if not records.reset_user(user_id):
        raise HTTPException(status_code=404)
    _audit("reset user", user_id)
    return RedirectResponse("/admin", status_code=303)


def _require_admin(request: Request) -> None:
    if not _admin_open(request):
        raise HTTPException(status_code=403)


@router.get("/privacy")
def privacy_page(request: Request) -> HTMLResponse:
    """Locked trust lines only. The full privacy-page text is not in the catalogue yet."""
    lang = request.cookies.get(LANG_COOKIE, "") 
    if lang not in data.languages():
        lang = get_settings().default_language
    lines = []
    spoken = []
    for message_id in ("trust_line", "trust_promise", "never_password"):
        for code in data.languages():
            line = data.text(message_id, code)
            if line not in lines:
                lines.append(line)
        spoken.append(data.text(message_id, lang))
    return _render("privacy.html", title=data.product_name(), lang=lang, lines=lines, spoken=spoken)


@router.get("/privacy/speak/{index}")
def privacy_speak(index: int, request: Request) -> Response:
    lang = request.cookies.get(LANG_COOKIE, "")
    if lang not in data.languages():
        lang = get_settings().default_language
    spoken = [data.text(message_id, lang) for message_id in ("trust_line", "trust_promise", "never_password")]
    if index < 0 or index >= len(spoken):
        raise HTTPException(status_code=404)
    return _wav(spoken[index], lang)
