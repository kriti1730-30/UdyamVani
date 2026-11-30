"""Chunked upload for /try. The assembled file is one turn of the same engine.

A client message_id is remembered. A retry of a finished upload returns the
stored reply and does not run the engine again. `saved` is true only then.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from app.channels.base import InboundMessage
from app.channels.web import SESSION
from app.config import get_settings
from app.content import get_content
from app.db import session_scope
from app.models import MessageLog, User
from sqlmodel import select

_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()
MESSAGE_ID = __import__("re").compile(r"^[A-Za-z0-9_-]{8,80}$")
MAX_CHUNKS = 512


def _lock(key: str) -> threading.Lock:
    with _LOCKS_GUARD:
        if key not in _LOCKS:
            _LOCKS[key] = threading.Lock()
        return _LOCKS[key]


def _max_bytes() -> int:
    return int(get_content().rules["whatsapp_limits"]["audio_max_mb"]) * 1024 * 1024


def _folder(session: str, message_id: str) -> Path:
    path = Path(get_settings().files_dir) / "try-uploads" / session / message_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def _check_ids(session: str, message_id: str) -> None:
    if not SESSION.match(session) or not MESSAGE_ID.match(message_id):
        raise HTTPException(status_code=400, detail="session or message_id is not valid")


def _media_type(mime: str) -> str:
    mime = mime.lower()
    if mime.startswith("audio/"):
        return "audio"
    if mime.startswith("image/"):
        return "image"
    return "document"


def status(session: str, message_id: str) -> dict[str, object]:
    _check_ids(session, message_id)
    folder = Path(get_settings().files_dir) / "try-uploads" / session / message_id
    if not folder.is_dir():
        return {"received_indexes": [], "received": 0, "total": None, "complete": False, "saved": False}
    done = folder / "done.json"
    if done.is_file():
        return json.loads(done.read_text(encoding="utf-8"))
    meta = _read_meta(folder)
    indexes = sorted(int(path.stem) for path in folder.glob("*.part") if path.stem.isdigit())
    return {
        "received_indexes": indexes,
        "received": len(indexes),
        "total": None if meta is None else meta["total"],
        "complete": False,
        "saved": False,
    }


def accept(
    session: str,
    message_id: str,
    index: int,
    total: int,
    mime: str,
    filename: str,
    chunk: bytes,
    caption: str,
) -> dict[str, object]:
    _check_ids(session, message_id)
    if total < 1 or total > MAX_CHUNKS or index < 0 or index >= total:
        raise HTTPException(status_code=400, detail="chunk index is outside the upload")
    if not mime or len(mime) > 120 or any(char in mime for char in "\r\n"):
        raise HTTPException(status_code=400, detail="mime type is not valid")
    if len(chunk) > _max_bytes():
        raise HTTPException(status_code=413, detail="chunk is too large")

    with _lock(f"{session}/{message_id}"):
        folder = _folder(session, message_id)
        done = folder / "done.json"
        if done.is_file():
            return json.loads(done.read_text(encoding="utf-8"))
        _store_meta(folder, total, mime, filename, caption)
        part = folder / f"{index}.part"
        if part.is_file() and part.read_bytes() != chunk:
            raise HTTPException(status_code=409, detail="this chunk does not match the one already stored")
        part.write_bytes(chunk)
        present = [folder / f"{number}.part" for number in range(total)]
        if not all(path.is_file() for path in present):
            received = sum(1 for path in present if path.is_file())
            return {"received": received, "total": total, "complete": False, "saved": False}
        size = sum(path.stat().st_size for path in present)
        if size > _max_bytes():
            raise HTTPException(status_code=413, detail="upload is too large")
        payload = b"".join(path.read_bytes() for path in present)
        result = _finish(session, message_id, mime, filename, caption, payload, total)
        done.write_text(json.dumps(result), encoding="utf-8")
        return result


def _read_meta(folder: Path) -> dict[str, object] | None:
    path = folder / "meta.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _store_meta(folder: Path, total: int, mime: str, filename: str, caption: str) -> None:
    path = folder / "meta.json"
    name = Path(filename).name or "upload.bin"
    if name in {".", ".."}:
        name = "upload.bin"
    fresh = {"total": total, "mime": mime, "filename": name, "caption": caption}
    if not path.is_file():
        path.write_text(json.dumps(fresh), encoding="utf-8")
        return
    stored = json.loads(path.read_text(encoding="utf-8"))
    if stored.get("total") != total or stored.get("mime") != mime:
        raise HTTPException(status_code=409, detail="this upload was started with different details")


def _finish(
    session: str,
    message_id: str,
    mime: str,
    filename: str,
    caption: str,
    payload: bytes,
    total: int,
) -> dict[str, object]:
    from app import engine

    kind = _media_type(mime)
    inbound = InboundMessage(
        channel="web",
        user_key=session,
        type=kind,
        message_id=message_id,
        media=payload,
        mime_type=mime,
        filename=Path(filename).name or "upload.bin",
        caption=caption or None,
        voice=kind == "audio",
    )
    replies = engine.handle(inbound)
    messages = reply_payload(session, replies)
    return {
        "received": total,
        "total": total,
        "complete": True,
        "saved": True,
        "session": session,
        "heard": _heard_text(session, message_id),
        "messages": messages,
    }


def _heard_text(session: str, message_id: str) -> str:
    from app.pages import records

    found = records.heard(session, message_id)
    return "" if found is None else found["text"]


def reply_payload(session: str, replies: list) -> list[dict[str, object]]:
    """The replies of one turn, each with its replay URL and the choices he can tap."""
    from app.pages.data import options_of

    messages = []
    for reply, url in zip(replies, _replay_urls(session, len(replies))):
        body = reply.to_dict()
        body["replay"] = url
        body["options"] = options_of(body)
        messages.append(body)
    return messages


def _replay_urls(session: str, count: int) -> list[str]:
    if count <= 0:
        return []
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == session)).first()
        if user is None:
            return []
        rows = db.exec(
            select(MessageLog)
            .where(MessageLog.user_id == user.id, MessageLog.direction == "out")
            .order_by(MessageLog.id.desc())
            .limit(count)
        ).all()
    return [f"/try/replay/{row.id}" for row in reversed(rows)]


async def accept_async(
    session: str,
    message_id: str,
    index: int,
    total: int,
    mime: str,
    filename: str,
    chunk: bytes,
    caption: str,
) -> dict[str, object]:
    return await run_in_threadpool(accept, session, message_id, index, total, mime, filename, chunk, caption)


# What he sent, read back for his own browser (My progress, "View")

INLINE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp", "image/gif", "application/pdf"})


def sent_file(message_id: str) -> tuple[bytes, str, str] | None:
    """(bytes, MIME type, file name) of a finished browser upload, or None. The caller checks it
    is his: the id must be on his own record of what he sent."""
    if not MESSAGE_ID.match(message_id or ""):
        return None
    root = Path(get_settings().files_dir) / "try-uploads"
    for folder in root.glob(f"*/{message_id}"):
        meta = _read_meta(folder)
        if meta is None or not (folder / "done.json").is_file():
            continue
        parts = [folder / f"{number}.part" for number in range(int(meta["total"]))]
        if not all(part.is_file() for part in parts):
            continue
        return b"".join(part.read_bytes() for part in parts), str(meta["mime"]), str(meta["filename"])
    return None
