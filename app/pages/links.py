"""The helper's own read-only link to a case (messages.helper_share, R3 Q1).

/h/{user id}.{signature}: an HMAC of the case's status token, so the owner's /s/{token} cannot be
worked out from it, and it changes when the case is reset. The helper page shows progress only:
no name, no answers, and it can never open the case in a browser chat.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets

from app.config import get_settings

HELPER = re.compile(r"^([0-9]{1,12})\.([A-Za-z0-9_-]{22})$")
_PROCESS_KEY = secrets.token_bytes(32)  # used only when DATA_ENCRYPTION_KEY is not set


def _key() -> bytes:
    secret = get_settings().data_encryption_key
    return hashlib.sha256(f"udyamvani-helper:{secret}".encode()).digest() if secret else _PROCESS_KEY


def _signature(user_id: int, status_token: str) -> str:
    digest = hmac.new(_key(), f"{user_id}:{status_token}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")[:22]


def helper_path(user_id: int, status_token: str) -> str:
    return f"/h/{user_id}.{_signature(user_id, status_token)}"


def helper_user(key: str):
    """The case a helper link points to, or None."""
    from app.pages import records

    found = HELPER.match(key or "")
    if not found:
        return None
    user = records.user_by_id(int(found.group(1)))
    if user is None or user.deleted_at is not None:
        return None
    if not hmac.compare_digest(found.group(2), _signature(user.id, user.status_token)):
        return None
    return user
