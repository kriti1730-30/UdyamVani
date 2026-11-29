"""Lane 0 test helpers: a fake Graph API and the app with the live webhook mounted."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from pathlib import Path

import httpx2 as httpx
import pytest

from app.channels import webhook
from app.channels.meta import MetaChannel
from app.channels.send_queue import SendQueue
from app.channels.settings import get_lane_settings
from app.config import get_settings

SAMPLES = json.loads((Path(__file__).resolve().parents[2] / "fixtures" / "webhook_samples.json").read_text("utf-8"))
APP_SECRET = "test-app-secret"
VERIFY_TOKEN = "test-verify-token"
PHONE_ID = "1111"


class FakeGraph:
    """Answers like graph.facebook.com and records every call."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, bytes]] = []
        self.media = b"OggS fake voice note bytes"
        self.fail_sends: list[int] = []  # error codes for the next sends, one per send

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = request.content
        self.calls.append((request.method, request.url.path, body))
        path = request.url.path
        if request.url.host == "lookaside.example":
            return httpx.Response(200, content=self.media)
        if path.endswith(f"/{PHONE_ID}/messages"):
            if b'"status": "read"' in body or b'"status":"read"' in body:
                return httpx.Response(200, json={"success": True})
            if self.fail_sends:
                code = self.fail_sends.pop(0)
                return httpx.Response(400, json={"error": {"code": code, "type": "OAuthException"}})
            return httpx.Response(200, json={"messages": [{"id": f"wamid.OUT_{len(self.sends())}"}]})
        if path.endswith(f"/{PHONE_ID}/media"):
            return httpx.Response(200, json={"id": "uploaded-media-1"})
        if request.method == "GET" and re.search(r"/v[\d.]+/[^/]+$", path):
            return httpx.Response(200, json={"url": "https://lookaside.example/media/1", "mime_type": "audio/ogg"})
        return httpx.Response(404, json={"error": {"code": 100, "type": "GraphMethodException"}})

    def sends(self) -> list[dict]:
        found = []
        for method, path, body in self.calls:
            if method == "POST" and path.endswith("/messages"):
                data = json.loads(body)
                if data.get("status") != "read":
                    found.append(data)
        return found


@pytest.fixture
def lane0_env(monkeypatch):
    monkeypatch.setenv("ENABLE_LANE_0", "true")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", APP_SECRET)
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", VERIFY_TOKEN)
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "test-token")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", PHONE_ID)
    monkeypatch.setenv("WHATSAPP_BUSINESS_ACCOUNT_ID", "2222")
    get_settings.cache_clear()
    get_lane_settings.cache_clear()
    yield
    get_lane_settings.cache_clear()


@pytest.fixture
def graph():
    return FakeGraph()


@pytest.fixture
def queue():
    return SendQueue(threaded=False, spacing_seconds=0, sleep=lambda _: None)


@pytest.fixture
def meta(lane0_env, graph, queue):
    return MetaChannel(get_settings(), transport=httpx.MockTransport(graph.handler), queue=queue)


@pytest.fixture
def live_client(lane0_env, meta, monkeypatch):
    """The app with /webhook and /flows/endpoint mounted, replying through the fake Graph API."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    monkeypatch.setattr(webhook, "meta_channel", lambda: meta)
    with TestClient(create_app()) as client:
        yield client


def signed(body: bytes) -> dict[str, str]:
    digest = hmac.new(APP_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return {"x-hub-signature-256": f"sha256={digest}", "content-type": "application/json"}


def post_sample(client, sample: dict):
    body = json.dumps(sample).encode()
    return client.post("/webhook", content=body, headers=signed(body))
