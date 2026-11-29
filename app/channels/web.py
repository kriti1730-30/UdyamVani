"""The web channel: POST /web/message, the browser chat's way in (04, "Browser chat").

Send JSON {"session": "...", "text": "..."} or {"session": "...", "reply": "<step>:<option>"},
or multipart/form-data with the same fields and an optional "file" (a voice note, PDF or photo;
"text" then is its caption). Leave "session" out of the first message; the answer gives one to
send back each time. The answer is

    {"session": "...", "messages": [{"id", "lang", "text", "buttons", "list"}, ...]}

where "id" is the message id in data/messages.json.
"""

from __future__ import annotations

import json
import re
import secrets
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from app import engine
from app.channels.base import InboundMessage

router = APIRouter()

SESSION = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
FORM_TYPES = ("multipart/form-data", "application/x-www-form-urlencoded")


@router.post("/web/message")
async def web_message(request: Request) -> dict[str, Any]:
    fields, upload = await _read(request)
    session = fields.get("session") or secrets.token_urlsafe(16)
    if not SESSION.match(session):
        raise HTTPException(status_code=400, detail="session must be 8 to 64 letters, digits, '-' or '_'")

    inbound = InboundMessage(
        channel="web",
        user_key=session,
        type="text",
        message_id=f"web.{secrets.token_hex(8)}",
        text=fields.get("text"),
    )
    if fields.get("reply"):
        inbound.type = "interactive"
        inbound.reply_id = fields["reply"]
    if upload is not None:
        inbound.media, inbound.mime_type, inbound.filename = upload
        inbound.type = _media_type(inbound.mime_type)
        inbound.voice = inbound.type == "audio"
        inbound.caption, inbound.text = inbound.text, None

    replies = await run_in_threadpool(engine.handle, inbound)
    return {"session": session, "messages": [message.to_dict() for message in replies]}


async def _read(request: Request) -> tuple[dict[str, str], tuple[bytes, str | None, str | None] | None]:
    """The text fields, and the uploaded file as (bytes, MIME type, file name) if there is one."""
    if request.headers.get("content-type", "").startswith(FORM_TYPES):
        async with request.form() as form:
            fields = {key: value for key, value in form.items() if isinstance(value, str)}
            file = form.get("file")
            upload = (await file.read(), file.content_type, file.filename) if isinstance(file, UploadFile) else None
        return fields, upload

    body = await request.body()
    if not body.strip():
        return {}, None
    try:
        data = json.loads(body)
    except ValueError:
        raise HTTPException(status_code=400, detail="send JSON or a form") from None
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="send a JSON object")
    return {key: value for key, value in data.items() if isinstance(value, str)}, None


def _media_type(mime_type: str | None) -> str:
    mime_type = (mime_type or "").lower()
    if mime_type.startswith("audio/"):
        return "audio"
    if mime_type.startswith("image/"):
        return "image"
    return "document"
