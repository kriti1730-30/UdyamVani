"""HTTP routes for the cheap-phone pages. Templates only show catalogue text."""

from __future__ import annotations

import hmac
import hashlib
import json
import re
import secrets
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from jinja2 import Environment, FileSystemLoader, select_autoescape
from starlette.concurrency import run_in_threadpool

from app.channels.base import InboundMessage
from app.channels.web import SESSION
from app.config import get_settings
from app.engine.common import DEMO_MIME
from app.pages import badges, case, data, links, loan, records, uploads
from app.pages.data import control_label
from app.speech import get_tts

router = APIRouter()
TEMPLATES = Path(__file__).with_name("templates")
STATIC = Path(__file__).with_name("static")
LANG_COOKIE = "uv_lang"
SESSION_COOKIE = "uv_session"
ADMIN_COOKIE = "uv_admin"
CASE_COOKIE = "uv_case"  # the status token of the case opened from his WhatsApp link
CSRF_COOKIE = "uv_csrf"  # double-submit token for "continue this case here"
NOTICE_LINES = ("trust_line", "scam_guard_notice", "never_password")
RETURN_PAGES = ("/try", "/dashboard", "/loan", "/sim/filing", "/privacy")
PAPER_CODE = re.compile(r"^[A-Z][A-Z0-9_]{1,15}$")  # where the language popup may go back to

_env = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=select_autoescape(["html"]),
)


def _partial(name: str, **context: object) -> str:
    """A piece of a page as HTML, for the live chat to insert (the scheme card)."""
    return _env.get_template(name).render(**context)


def _render(name: str, **context: object) -> HTMLResponse:
    lang = str(context.get("lang") or get_settings().default_language)
    context.setdefault("lang", lang)
    context.setdefault("ui", data.ui())
    context.setdefault("product", data.product_name())
    context.setdefault("integrations", badges.integration_status())
    context.setdefault("suno", data.text("suno_button_label", lang))
    context.setdefault("brand", data.display_name(lang))
    context.setdefault("choices", data.language_choices())
    context.setdefault("current_language", data.native_name(lang))
    context.setdefault("language_button", data.list_button("language_ask", lang))
    context.setdefault("nav", {key: control_label(key, lang) for key in ("talk", "progress", "loan", "close", "continue")})
    context.setdefault("progress_href", "/dashboard")
    context.setdefault("language_href", None)
    context.setdefault("return_to", "/try")
    context.setdefault("hero_image", data.hero_image())
    context.setdefault("section", "")
    context.setdefault("shell", False)
    context.setdefault("open_notice", False)
    context.setdefault("must_choose", False)
    html = _env.get_template(name).render(**context)
    return HTMLResponse(html)


def _notices(plain: bool = False) -> list[dict[str, object]]:
    """The first-open notice in every language, so the popup can switch language in place.
    plain: only the language choice (the filing simulation names no scheme or department)."""
    notices = []
    for choice in data.language_choices():
        code = choice["id"]
        notices.append(
            {
                "code": code,
                "title": choice["title"],
                "heading": data.list_button("language_ask", code) if plain else data.text("greeting", code),
                "ask": data.text("language_ask", code),
                "lines": [] if plain else [data.text(message_id, code) for message_id in NOTICE_LINES],
                "suno": data.text("suno_button_label", code),
                "continue": control_label("continue", code),
                "close": control_label("close", code),
                "clips": "" if plain else ",".join(
                    f"/try/notice/speak/{code}/{index}" for index in range(len(NOTICE_LINES))
                ),
            }
        )
    return notices


def _case_token(request: Request) -> str | None:
    """The case this browser opened from his WhatsApp status link, if it still exists."""
    token = request.cookies.get(CASE_COOKIE, "")
    if not token or not SESSION.match(token):
        return None
    user = records.user_by_token(token)
    if user is None or user.deleted_at is not None:
        return None
    return token


def _session_user(request: Request):
    """The case this browser chats in: its own, or the WhatsApp case it continued."""
    session = request.cookies.get(SESSION_COOKIE, "")
    if not SESSION.match(session):
        return None
    user = records.web_user(session)
    if user is None or user.deleted_at is not None:
        return None
    return user


def _wants_json(request: Request) -> bool:
    return request.headers.get("accept", "").startswith("application/json")


def _tapped_title(reply_id: str, lang: str) -> str:
    """The button title he tapped, for his own bubble, instead of the reply id."""
    changed = data.change_title(reply_id, lang)
    if changed:
        return changed
    message_id, _, _option = reply_id.partition(":")
    for option in data.buttons_for(message_id, lang):
        if option["id"] == reply_id:
            return option["title"]
    return reply_id


def _cookies(response: RedirectResponse, request: Request, lang: str, session: str) -> None:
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


def _wav(text: str, lang: str) -> Response:
    audio = get_tts().speak(text, lang)
    return Response(content=audio, media_type="audio/wav")


def _static(name: str) -> FileResponse:
    if "/" in name or "\\" in name or name.startswith("."):
        raise HTTPException(status_code=404)
    path = (STATIC / name).resolve()
    if path.parent != STATIC.resolve() or not path.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(path)


@router.get("/pages-static/{name}")
def page_asset(name: str) -> FileResponse:
    return _static(name)


@router.get("/sw.js")
def service_worker() -> FileResponse:
    response = _static("sw.js")
    response.headers["Service-Worker-Allowed"] = "/"
    return response


# --- /try -----------------------------------------------------------------


@router.get("/")
def home() -> RedirectResponse:
    return RedirectResponse("/try", status_code=307)


def _thread(user_id: int, lang: str) -> list[dict[str, object]]:
    """The chat as the page shows it: his taps by their titles, every reply's options (only the
    last reply's are live; the one he chose is marked), and the answers card where the plan begins."""
    messages = records.thread_messages(user_id)
    last_in = max((index for index, message in enumerate(messages) if message["direction"] == "in"), default=-1)
    last_out = max((index for index, message in enumerate(messages) if message["direction"] == "out"), default=-1)
    for index, message in enumerate(messages):
        message["options"] = []
        message["live"] = False
        message["chosen"] = ""
        if message["direction"] == "in" and message["type"] == "interactive":
            message["text"] = _tapped_title(message["text"], lang)
    for index, message in enumerate(messages):
        if message["direction"] != "out":
            continue
        message["options"] = data.buttons_for(message["message_id"], lang)
        message["live"] = index == last_out and last_out > last_in
        following = messages[index + 1] if index + 1 < len(messages) else None
        if following and following["direction"] == "in" and following["type"] == "interactive":
            message["chosen"] = following["text"]
    card = data.answers_card(records.answers_of(user_id), lang)
    if card["complete"]:
        for index, message in enumerate(messages):
            if message["direction"] == "out" and message["message_id"] in data.PLAN_MESSAGES:
                messages.insert(index, {"direction": "card", "card": card})
                scheme = _scheme(user_id, lang)
                if scheme is not None:  # his loan on JanSamarth, right under his answers
                    messages.insert(index + 1, {"direction": "scheme", "scheme": scheme})
                break
    return messages


def _scheme(user_id: int, lang: str) -> dict[str, object] | None:
    user = records.user_by_id(user_id)
    return None if user is None else case.scheme_card(user, lang)


def _paper_step(user_id: int) -> bool:
    return data.is_paper_message(records.current_step(user_id))


@router.get("/try")
def try_page(request: Request, chosen: str = "") -> HTMLResponse:
    chat = _chat(request)
    default = get_settings().default_language
    if chat is None:
        return _render(
            "try_picker.html",
            title=data.product_name(),
            lang=default,
            notices=_notices(),
            greeting=data.text("greeting", default),
            welcome=data.text("welcome", default),
            features=data.features(default),
            record_label=control_label("record", default),
            open_notice=True,
            must_choose=True,
            shell=True,
            section="talk",
        )
    session, lang = chat
    user = records.web_user(session)
    assert user is not None
    help_text = data.text("try_mic_help_chrome_safari", lang)
    step1, step2 = data.two_steps(help_text)
    controls = {key: control_label(key, lang) for key in ("record", "stop", "cancel", "photo", "send", "type")}
    config = {
        "ui": data.ui(),
        "chunkBytes": 64 * 1024,
        "micHelp": help_text,
        "lang": lang,
    }
    return _render(
        "try_chat.html",
        title=data.product_name(),
        lang=lang,
        messages=_thread(user.id, lang),
        banner=data.text("web_demo_banner", lang),
        trust=data.text("trust_line", lang),
        greeting=data.text("greeting", lang),
        welcome=data.text("welcome", lang),
        features=data.features(lang),
        demo_label=data.text("web_demo_paper_button", lang),
        paper_step=_paper_step(user.id),
        silent=data.text("silent_audio_try", lang),
        mic_step1=step1,
        mic_step2=step2,
        notices=_notices(),
        open_notice=chosen != "1",
        shell=True,
        controls=controls,
        section="talk",
        config_json=json.dumps(config).replace("<", "\\u003c"),
    )


@router.get("/try/notice/speak/{lang}/{index}")
def notice_speak(lang: str, index: int) -> Response:
    if lang not in data.languages() or index < 0 or index >= len(NOTICE_LINES):
        raise HTTPException(status_code=404)
    return _wav(data.text(NOTICE_LINES[index], lang), lang)


def _inbound(session: str, **fields: object) -> InboundMessage:
    return InboundMessage(channel="web", user_key=session, message_id=f"web.{secrets.token_hex(8)}", **fields)


@router.post("/try/language")
def choose_language(request: Request, lang: str = Form(), next: str = Form("/try")) -> RedirectResponse:
    from app import engine
    from app.engine.common import enabled

    if lang not in data.languages():
        raise HTTPException(status_code=400, detail="unknown language")
    session = request.cookies.get(SESSION_COOKIE) or secrets.token_urlsafe(16)
    if not SESSION.match(session):
        session = secrets.token_urlsafe(16)
    existing = records.web_user(session)
    if existing is not None and records.has_outbound(existing.id):
        if existing.language != lang:
            if enabled():
                # The engine's own language change: it says language_changed and asks the waiting
                # step again in the new language, so his buttons come back in that language.
                engine.handle(_inbound(session, type="interactive", reply_id=f"language_ask:{lang}"))
            else:
                user_id = records.set_web_language(session, lang)
                changed = data.text("language_changed", lang, language_name=data.native_name(lang))
                records.log_outbound(user_id, "language_changed", changed, lang)
    else:
        records.set_web_language(session, lang)
        engine.handle(_inbound(session, type="text", text=""))
    target = next if next in RETURN_PAGES else "/try"
    response = RedirectResponse(f"{target}?chosen=1", status_code=303)
    _cookies(response, request, lang, session)
    return response


def _extras(user_id: int, lang: str, before: dict[str, object]) -> dict[str, object]:
    """What the live chat adds to a turn's replies: the answers card once the five answers are
    complete (or one of them changed), and whether the demo-paper chip applies now."""
    extras: dict[str, object] = {"paper_step": _paper_step(user_id)}
    after = records.answers_of(user_id)
    card = data.answers_card(after, lang)
    answered = ("sector", "agri_purpose", "loan_type", "amount", "category", "loan_history", "business_type")
    changed = any(after.get(key) != before.get(key) for key in answered)
    if card["complete"] and (not data.answers_card(before, lang)["complete"] or changed):
        extras["summary"] = card
        scheme = _scheme(user_id, lang)
        if scheme is not None:
            extras["scheme_html"] = _partial("_scheme.html", scheme=scheme, scheme_class="in-thread",
                                             scheme_open=False, lang=lang)
    return extras


def _turn(session: str, inbound: InboundMessage, shown: str) -> dict[str, object]:
    from app import engine

    user = records.web_user(session)
    before = records.answers_of(user.id) if user else {}
    replies = engine.handle(inbound)
    result: dict[str, object] = {"heard": shown, "messages": uploads.reply_payload(session, replies)}
    user = records.web_user(session)
    if user is not None:
        result.update(_extras(user.id, user.language or get_settings().default_language, before))
    return result


@router.post("/try/send", response_model=None)
def send_chat(request: Request, text: str = Form(""), reply: str = Form("")) -> Response:
    chat = _chat(request)
    if chat is None:
        if _wants_json(request):
            raise HTTPException(status_code=400, detail="choose a language first")
        return RedirectResponse("/try", status_code=303)
    session, lang = chat
    if not reply and not text.strip():  # an empty box sends nothing
        if _wants_json(request):
            return JSONResponse({"heard": "", "messages": []})
        return RedirectResponse("/try?chosen=1", status_code=303)
    inbound = _inbound(
        session,
        type="interactive" if reply else "text",
        text=None if reply else text,
        reply_id=reply or None,
    )
    shown = _tapped_title(reply, lang) if reply else text
    result = _turn(session, inbound, shown)
    if _wants_json(request):
        return JSONResponse(result)
    return RedirectResponse("/try?chosen=1", status_code=303)


@router.post("/try/demo-paper", response_model=None)
def demo_paper(request: Request) -> Response:
    """The labelled demo paper: a demo file for the paper he is asked for, kept as "demo"."""
    chat = _chat(request)
    if chat is None:
        if _wants_json(request):
            raise HTTPException(status_code=400, detail="choose a language first")
        return RedirectResponse("/try", status_code=303)
    session, lang = chat
    label = data.text("web_demo_paper_button", lang)
    inbound = _inbound(
        session,
        type="document",
        media=label.encode("utf-8"),
        mime_type=DEMO_MIME,
        filename="demo-paper.txt",
        caption=label,
    )
    result = _turn(session, inbound, label)
    if _wants_json(request):
        return JSONResponse(result)
    return RedirectResponse("/try?chosen=1", status_code=303)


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
    session, lang = chat
    payload = await chunk.read()
    user = records.web_user(session)
    before = records.answers_of(user.id) if user else {}
    result = await uploads.accept_async(session, message_id, index, total, mime, filename, payload, caption)
    user = records.web_user(session)
    if result.get("saved") and result.get("messages") and user is not None:
        result = {**result, **_extras(user.id, user.language or lang, before)}
    return result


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


# --- /dashboard, /s/{token}, /h/{helper} and lender handoff -----------------


def _borrower(token: str):
    user = records.user_by_token(token)
    if user is None or user.deleted_at is not None:
        raise HTTPException(status_code=404)
    lang = user.language or get_settings().default_language
    return user, lang


def _itr_line(user_id: int) -> tuple[str, str, str | None]:
    """(state, message id, acknowledgement) for the ITR card."""
    itr = records.itr_progress(user_id)
    if itr["verified"]:
        return "done", "progress_itr_verified", itr["ack_no"]
    if itr["filed"]:
        return "current", "progress_itr_filed", itr["ack_no"]
    if itr["requested"]:
        return "current", "progress_itr_requested", None
    if itr["filed_before"] is True:
        return "skipped", "progress_itr_not_needed", None
    return "todo", "progress_itr_not_started", None


def _case_page(
    request: Request,
    user,
    shown: str,
    *,
    view_kind: str,
    speak_base: str,
    language_href: str | None,
    linked: bool,
    csrf: str = "",
) -> HTMLResponse:
    """The progress page for one case. view_kind: "own" (this browser's case), "owner" (his
    WhatsApp status link) or "helper" (read only: no name, no answers, no continuing here)."""
    helper = view_kind == "helper"
    view = records.status_view(user, shown, helper=helper)
    for warning in view["warnings"]:
        warning["where_name"] = data.document_name(warning["where"], shown) or warning["where"]
        entry = data.warning_entry(warning["code"]) or {}
        warning["bucket"] = entry.get("bucket", "")
        warning["bucket_label"] = data.bucket_label(warning["bucket"], shown) if warning["bucket"] else ""
    counted = view["papers"]
    done = view["done"]
    card = data.answers_card(records.answers_of(user.id), shown)
    itr_state, itr_key, itr_ack = _itr_line(user.id)
    # His first name only, and only to the browser that chats in this case; never on a shared link.
    name = (user.first_name or "").split()[0] if linked and user.first_name else ""
    hello = data.text("progress_hello", shown, name=name) if name else data.text("progress_hello_plain", shown)
    own_lang = user.language or get_settings().default_language
    response = _render(
        "dashboard.html",
        title=data.product_name(),
        lang=shown,
        view=view,
        view_kind=view_kind,
        helper=helper,
        linked=linked,
        csrf=csrf,
        token=user.status_token,
        hello=hello,
        stages=data.stages(user.stage, shown),
        stage_heading=data.text("progress_stage_heading", shown),
        card=None if helper or not card["any"] else card,
        now=view["now"],
        scheme=None if helper else case.scheme_card(user, shown, view["papers"]),
        scheme_open=True,
        main_clips=view["main_clips"],
        can_change=linked and not helper,
        done=done,
        total=len(counted),
        percent=round(100 * done / len(counted)) if counted else 0,
        papers_heading=data.text("progress_papers_heading", shown),
        warnings_heading=data.text("progress_warnings_heading", shown),
        labels={key: data.text(f"progress_{key}", shown) for key in (
            "warning_why", "warning_where", "warning_fix", "itr_heading", "loan_ready", "loan_not_yet",
            "loan_open", "continue_chat", "continue_whatsapp", "helper_copy", "helper_copied",
            "paper_choose", "paper_send_file", "paper_sent_heading", "paper_view")},
        loan_heading=data.text("progress_stage_S6", shown),
        itr_state=itr_state,
        itr_text=data.text(itr_key, shown),
        itr_ack=itr_ack,
        ack_label=data.simulated_ack_label(),
        whatsapp=None if helper else data.whatsapp_href(),
        continue_label=data.text("try_case_continue", shown),
        continue_note=data.text("try_case_continue_note", shown),
        helper_text=data.text("helper_share", shown),
        helper_href=None if helper else links.helper_path(user.id, user.status_token),
        demo_label=data.text("web_demo_paper_button", shown),
        speak_base=speak_base,
        speak_query="" if shown == own_lang else f"?lang={shown}",
        cache_key=f"uv-status-{view_kind}-{user.id}-{shown}",
        section="progress",
        language_href=language_href,
        return_to="/dashboard",
        notices=_notices(),
        open_notice=request.query_params.get("chosen") != "1",
        shell=True,
    )
    response.headers["Cache-Control"] = "private"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@router.get("/dashboard", response_model=None)
def dashboard(request: Request) -> Response:
    """My progress: the case this browser chats in (its own, or the WhatsApp case it continued)."""
    user = _session_user(request)
    if user is None:
        token = _case_token(request)
        if token is not None:
            return RedirectResponse(f"/s/{token}", status_code=303)
        lang = request.cookies.get(LANG_COOKIE, "")
        lang = lang if lang in data.languages() else get_settings().default_language
        return _render(
            "dashboard_empty.html",
            title=data.product_name(),
            lang=lang,
            hello=data.text("progress_hello_plain", lang),
            empty=data.text("progress_empty", lang),
            notices=_notices(),
            open_notice=request.query_params.get("chosen") != "1",
            must_choose=request.cookies.get(LANG_COOKIE, "") not in data.languages(),
            return_to="/dashboard",
            section="progress",
            shell=True,
        )
    shown = user.language or get_settings().default_language
    return _case_page(request, user, shown, view_kind="own", speak_base=f"/s/{user.status_token}",
                      language_href=None, linked=True)


@router.post("/dashboard/paper", response_model=None)
async def dashboard_paper(request: Request, code: str = Form(""), demo: str = Form(""),
                          file: UploadFile | None = None) -> RedirectResponse:
    """Send the paper the chat is asking for from its row on My progress: the same turn as in the
    chat, with a photo or PDF, or the labelled demo paper. Only the paper asked for now (the order
    is locked), and only from the browser that chats in his case."""
    user = _session_user(request)
    back = f"/dashboard?chosen=1#paper-{code}" if PAPER_CODE.match(code) else "/dashboard?chosen=1"
    if user is None:
        return RedirectResponse("/dashboard", status_code=303)
    _step, state = records.engine_state(user.id)
    if user.stage != "S3" or state.get("item") != code:
        return RedirectResponse(back, status_code=303)
    session = request.cookies.get(SESSION_COOKIE, "")
    lang = user.language or get_settings().default_language
    if demo:
        label = data.text("web_demo_paper_button", lang)
        inbound = _inbound(session, type="document", media=label.encode("utf-8"), mime_type=DEMO_MIME,
                           filename="demo-paper.txt", caption=label)
        await run_in_threadpool(_turn, session, inbound, label)
    elif file is not None and file.filename:
        payload = await file.read()
        mime = (file.content_type or "").lower()
        if payload and (mime.startswith("image/") or mime == "application/pdf"):
            await uploads.accept_async(session, f"dash-{secrets.token_hex(8)}", 0, 1, mime, file.filename, payload, "")
    return RedirectResponse(back, status_code=303)


@router.get("/dashboard/sent/{message_id}")
def sent_paper(message_id: str, request: Request) -> Response:
    """A file he sent from the browser, shown again only to the browser that chats in his case."""
    user = _session_user(request)
    if user is None:
        raise HTTPException(status_code=404)
    _step, state = records.engine_state(user.id)
    his = {item.get("message_id") for files in (state.get("sent") or {}).values() for item in files}
    found = uploads.sent_file(message_id) if message_id in his else None
    if found is None:
        raise HTTPException(status_code=404)
    content, mime, name = found
    inline = mime in uploads.INLINE_TYPES
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)[:80] or "paper"
    headers = {
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Content-Disposition": f'{"inline" if inline else "attachment"}; filename="{safe}"',
    }
    return Response(content=content, media_type=mime if inline else "application/octet-stream", headers=headers)


@router.get("/loan", response_model=None)
def loan_page(request: Request) -> Response:
    """My loan: his loan at a glance. Only for the browser that chats in his case; a status link
    or a helper link never shows it."""
    user = _session_user(request)
    if user is None:
        lang = request.cookies.get(LANG_COOKIE, "")
        lang = lang if lang in data.languages() else get_settings().default_language
        token = _case_token(request)
        return _render(
            "dashboard_empty.html",
            title=data.product_name(),
            lang=lang,
            hello=data.text("loan_title", lang),
            empty=data.text("try_case_continue_note" if token else "progress_empty", lang),
            case_href=f"/s/{token}?chosen=1" if token else None,
            case_label=data.text("try_case_continue", lang),
            notices=_notices(),
            open_notice=request.query_params.get("chosen") != "1",
            must_choose=request.cookies.get(LANG_COOKIE, "") not in data.languages(),
            return_to="/loan",
            section="loan",
            shell=True,
        )
    shown = user.language or get_settings().default_language
    response = _render(
        "loan.html",
        title=data.product_name(),
        lang=shown,
        view=loan.view(user, shown),
        can_change=True,
        ui_demo_label=data.text("web_demo_paper_button", shown),
        notices=_notices(),
        open_notice=request.query_params.get("chosen") != "1",
        return_to="/loan",
        section="loan",
        shell=True,
    )
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@router.get("/s/{token}")
def status_page(token: str, request: Request, lang: str = "") -> HTMLResponse:
    user, own_lang = _borrower(token)
    shown = lang if lang in data.languages() else own_lang
    mine = _session_user(request)
    linked = mine is not None and mine.id == user.id
    csrf = request.cookies.get(CSRF_COOKIE, "")
    if not SESSION.match(csrf):
        csrf = secrets.token_urlsafe(16)
    response = _case_page(request, user, shown, view_kind="owner", speak_base=f"/s/{token}",
                          language_href=f"/s/{token}", linked=linked, csrf=csrf)
    if _admin_open(request):
        return response  # an admin looking at a case does not make it this browser's own
    secure = request.url.scheme == "https"
    response.set_cookie(CASE_COOKIE, token, max_age=180 * 24 * 3600, httponly=True, samesite="lax",
                        secure=secure, path="/")
    response.set_cookie(CSRF_COOKIE, csrf, httponly=True, samesite="strict", secure=secure, path="/")
    return response


@router.post("/s/{token}/continue")
def continue_case(token: str, request: Request, csrf: str = Form("")) -> RedirectResponse:
    """Continue this case here: the browser chat becomes his WhatsApp case (the same user)."""
    _user, lang = _borrower(token)
    expected = request.cookies.get(CSRF_COOKIE, "")
    if not expected or not hmac.compare_digest(expected, csrf):
        raise HTTPException(status_code=403)
    session = records.link_case(token)
    if session is None:
        raise HTTPException(status_code=404)
    response = RedirectResponse("/try?chosen=1", status_code=303)
    _cookies(response, request, lang, session)
    return response


@router.get("/s/{token}/speak/{index}")
def status_speak(token: str, index: int, lang: str = "") -> Response:
    user, own_lang = _borrower(token)
    lang = lang if lang in data.languages() else own_lang
    spoken = records.status_view(user, lang)["spoken"]
    if index < 0 or index >= len(spoken):
        raise HTTPException(status_code=404)
    return _wav(spoken[index], lang)


@router.get("/h/{key}")
def helper_page(key: str, request: Request, lang: str = "") -> HTMLResponse:
    """The helper's own link: progress only, read only."""
    user = links.helper_user(key)
    if user is None:
        raise HTTPException(status_code=404)
    own = user.language or get_settings().default_language
    shown = lang if lang in data.languages() else own
    return _case_page(request, user, shown, view_kind="helper", speak_base=f"/h/{key}",
                      language_href=f"/h/{key}", linked=False)


@router.get("/h/{key}/speak/{index}")
def helper_speak(key: str, index: int, lang: str = "") -> Response:
    user = links.helper_user(key)
    if user is None:
        raise HTTPException(status_code=404)
    lang = lang if lang in data.languages() else (user.language or get_settings().default_language)
    spoken = records.status_view(user, lang, helper=True)["spoken"]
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
    return _render("sim.html", title="Filing simulation", lang=lang, view=view, page_title="Filing simulation",
                   shell=True, notices=_notices(plain=True), return_to="/sim/filing")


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
    return _render("privacy.html", title=data.product_name(), lang=lang, lines=lines, spoken=spoken,
                   shell=True, notices=_notices(), return_to="/privacy")


@router.get("/privacy/speak/{index}")
def privacy_speak(index: int, request: Request) -> Response:
    lang = request.cookies.get(LANG_COOKIE, "")
    if lang not in data.languages():
        lang = get_settings().default_language
    spoken = [data.text(message_id, lang) for message_id in ("trust_line", "trust_promise", "never_password")]
    if index < 0 or index >= len(spoken):
        raise HTTPException(status_code=404)
    return _wav(spoken[index], lang)
