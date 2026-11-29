"""The meta channel: the real WhatsApp Cloud API (04, "Incoming/Outgoing WhatsApp messages").

Never mocked in live runs. Tests give it an httpx2 MockTransport instead of the network.

Outbound sends go through the per-user send queue (app/channels/send_queue.py), so one user never
gets a burst and a 131056 rate limit is retried with backoff. Logs carry message ids and error
codes only, never message text, media or phone numbers.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import httpx2 as httpx

from app.channels.base import Channel, InboundMessage
from app.channels.cloud_api import parse_webhook
from app.channels.send_queue import SendQueue, get_send_queue
from app.config import Settings, get_settings
from app.content import Message
from app.speech.audio import to_voice_notes

log = logging.getLogger("app.channels.meta")
# The HTTP client logs every URL at INFO; Meta's media download URLs carry access parameters.
for _name in ("httpx", "httpx2", "httpcore"):
    logging.getLogger(_name).setLevel(logging.WARNING)

GRAPH = "https://graph.facebook.com"


class MetaApiError(RuntimeError):
    """The Graph API refused a call. code is Meta's error code, for example 131056."""

    def __init__(self, status: int, code: int | None, title: str = "", detail: str = "") -> None:
        super().__init__(f"Graph API error {code} (HTTP {status}) {title}".strip())
        self.status = status
        self.code = code
        self.detail = detail  # Meta's explanation, for the setup tool; not logged by the app


class GraphClient:
    """Thin calls to graph.facebook.com for one phone number."""

    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        self.version = settings.graph_api_version
        self.phone_number_id = settings.whatsapp_phone_number_id
        self.waba_id = settings.whatsapp_business_account_id
        self.http = httpx.Client(
            base_url=f"{GRAPH}/{self.version}",
            headers={"Authorization": f"Bearer {settings.whatsapp_access_token}"},
            timeout=httpx.Timeout(30.0),
            transport=transport,
        )

    def request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        response = self.http.request(method, path, **kwargs)
        return _checked(response)

    def send(self, payload: Mapping[str, Any]) -> str:
        """POST /{phone-number-id}/messages; returns the wamid."""
        body = {"messaging_product": "whatsapp", "recipient_type": "individual", **payload}
        data = self.request("POST", f"/{self.phone_number_id}/messages", json=body)
        messages = data.get("messages") or [{}]
        return str(messages[0].get("id") or "")

    def upload_media(self, data: bytes, mime_type: str, filename: str) -> str:
        """POST /{phone-number-id}/media; returns the media id."""
        result = self.request(
            "POST",
            f"/{self.phone_number_id}/media",
            data={"messaging_product": "whatsapp", "type": mime_type},
            files={"file": (filename, data, mime_type)},
        )
        return str(result["id"])

    def download_media(self, media_id: str) -> bytes:
        """GET /{media-id} gives a short-lived URL; GET that URL with the same token.

        If the second call fails the URL may have expired, so a fresh one is fetched once.
        """
        for attempt in (1, 2):
            info = self.request("GET", f"/{media_id}")
            response = self.http.get(info["url"])
            if response.status_code == 200:
                return response.content
            log.warning("media %s download failed (HTTP %s), attempt %s", media_id, response.status_code, attempt)
        raise MetaApiError(response.status_code, None, "media download failed")

    def mark_read(self, message_id: str) -> None:
        self.request(
            "POST",
            f"/{self.phone_number_id}/messages",
            json={"messaging_product": "whatsapp", "status": "read", "message_id": message_id},
        )


def _checked(response: httpx.Response) -> dict[str, Any]:
    try:
        data = response.json()
    except ValueError:
        data = {}
    if response.status_code >= 400 or (isinstance(data, dict) and "error" in data):
        error = (data or {}).get("error") or {}
        code = error.get("code")
        detail = " ".join(str(error.get(k)) for k in ("message", "error_user_msg", "error_data") if error.get(k))
        raise MetaApiError(
            response.status_code, int(code) if str(code).isdigit() else None, str(error.get("type", "")), detail
        )
    return data if isinstance(data, dict) else {}


# Payload builders: one dict per outgoing message, so tests can check them without sending.


def recipient(to: str) -> dict[str, str]:
    """A phone-number wa_id goes in "to"; a BSUID (not all digits) in "recipient"."""
    return {"to": to} if to.isdigit() else {"recipient": to}


def text_payload(to: str, text: str) -> dict[str, Any]:
    return {**recipient(to), "type": "text", "text": {"body": text, "preview_url": False}}


def message_payload(to: str, message: Message) -> dict[str, Any]:
    """Text, reply buttons or a list message, from a rendered data/messages.json message."""
    if message.buttons:
        return {
            **recipient(to),
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": message.text},
                "action": {
                    "buttons": [{"type": "reply", "reply": {"id": b.id, "title": b.title}} for b in message.buttons]
                },
            },
        }
    if message.list_menu is not None:
        rows = []
        for row in message.list_menu.rows:
            item = {"id": row.id, "title": row.title}
            if row.description:
                item["description"] = row.description
            rows.append(item)
        return {
            **recipient(to),
            "type": "interactive",
            "interactive": {
                "type": "list",
                "body": {"text": message.text},
                "action": {"button": message.list_menu.button, "sections": [{"rows": rows}]},
            },
        }
    return text_payload(to, message.text)


def voice_payload(to: str, media_id: str) -> dict[str, Any]:
    return {**recipient(to), "type": "audio", "audio": {"id": media_id, "voice": True}}


def document_payload(to: str, media_id: str, filename: str, caption: str | None = None) -> dict[str, Any]:
    document: dict[str, Any] = {"id": media_id, "filename": filename}
    if caption:
        document["caption"] = caption
    return {**recipient(to), "type": "document", "document": document}


def template_payload(to: str, name: str, lang: str, parameters: list[str] | None = None) -> dict[str, Any]:
    template: dict[str, Any] = {"name": name, "language": {"code": lang}}
    if parameters:
        template["components"] = [
            {"type": "body", "parameters": [{"type": "text", "text": value} for value in parameters]}
        ]
    return {**recipient(to), "type": "template", "template": template}


def check_template(name: str, lang: str, parameters: list[str]) -> None:
    """The template must be in data/whatsapp_templates.json, in this language, with its placeholders."""
    import re

    from app.content import get_content

    found = {t["name"]: t for t in get_content().templates.get("templates", [])}
    template = found.get(name)
    if template is None:
        raise KeyError(f"template {name!r} is not in data/whatsapp_templates.json")
    body = (template.get("body") or {}).get(lang)
    if not body:
        raise KeyError(f"template {name!r} has no {lang!r} text")
    wanted = len(set(re.findall(r"\{\{(\d+)\}\}", body)))
    if wanted != len(parameters):
        raise ValueError(f"template {name!r} takes {wanted} values, got {len(parameters)}")


def flow_payload(
    to: str, *, flow_id: str, flow_token: str, body: str, cta: str, screen: str, draft: bool
) -> dict[str, Any]:
    parameters: dict[str, Any] = {
        "flow_message_version": "3",
        "flow_id": flow_id,
        "flow_token": flow_token,
        "flow_cta": cta,
        "flow_action": "data_exchange",
    }
    if draft:
        parameters["mode"] = "draft"
    return {
        **recipient(to),
        "type": "interactive",
        "interactive": {
            "type": "flow",
            "body": {"text": body},
            "action": {"name": "flow", "parameters": parameters},
        },
    }


class MetaChannel(Channel):
    """WhatsApp Cloud API adapter. Sends are queued per user; each send returns once queued."""

    name = "meta"
    skip_mock_voice = True  # never send the mock TTS's silent clip to a real phone

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        queue: SendQueue | None = None,
    ) -> None:
        self.graph = GraphClient(settings or get_settings(), transport)
        self.queue = queue or get_send_queue()

    def parse(self, payload: Mapping[str, Any]) -> list[InboundMessage]:
        return parse_webhook(payload, self.name)

    def download_media(self, media_id: str) -> bytes:
        return self.graph.download_media(media_id)

    def mark_read(self, message_id: str) -> None:
        """Blue ticks on his message. Best effort: a failure here never stops the reply."""
        try:
            self.graph.mark_read(message_id)
        except Exception as exc:  # noqa: BLE001
            log.warning("mark read %s failed: %s", message_id, getattr(exc, "code", None) or type(exc).__name__)

    def send_payload(self, to: str, payload: Mapping[str, Any]) -> str:
        """Queue one message for this user; returns the queue's ticket id."""
        return self.queue.submit(to, lambda: self.graph.send(payload), kind=str(payload.get("type")))

    def send_message(self, to: str, message: Message) -> str:
        return self.send_payload(to, message_payload(to, message))

    def send_text(self, to: str, text: str) -> str:
        return self.send_payload(to, text_payload(to, text))

    def send_voice(self, to: str, audio: bytes) -> str:
        """WAV in; one or more Ogg/Opus voice notes out, each within the play-icon limit."""
        ticket = ""
        for note in to_voice_notes(audio):
            ticket = self.queue.submit(to, _upload_then_send(self.graph, to, note), kind="audio")
        return ticket

    def send_document(self, to: str, data: bytes, filename: str, mime_type: str = "application/pdf",
                      caption: str | None = None) -> str:
        def job() -> str:
            media_id = self.graph.upload_media(data, mime_type, filename)
            return self.graph.send(document_payload(to, media_id, filename, caption))

        return self.queue.submit(to, job, kind="document")

    def send_password_flow(self, to: str, lang: str, purpose: str, *, flow_id: str, draft: bool = True) -> str:
        """Open the bank PDF password Flow; returns the flow token to pass to take_password()."""
        from app.channels.flows import FLOW_MESSAGE_KEYS, PASSWORD_SCREEN, issue_flow_token
        from app.content import get_content

        content = get_content()
        token = issue_flow_token(to, purpose, lang)
        self.send_payload(
            to,
            flow_payload(
                to,
                flow_id=flow_id,
                flow_token=token,
                body=content.text(FLOW_MESSAGE_KEYS["body"], lang),
                cta=content.text(FLOW_MESSAGE_KEYS["cta"], lang),
                screen=PASSWORD_SCREEN,
                draft=draft,
            ),
        )
        return token

    def send_template(self, to: str, name: str, lang: str, parameters: list[str] | None = None) -> str:
        """An approved utility template (data/whatsapp_templates.json) for sends after 24 hours."""
        check_template(name, lang, parameters or [])
        return self.send_payload(to, template_payload(to, name, lang, parameters))


def _upload_then_send(graph: GraphClient, to: str, note: bytes):
    def job() -> str:
        media_id = graph.upload_media(note, "audio/ogg", "voice.ogg")
        return graph.send(voice_payload(to, media_id))

    return job
