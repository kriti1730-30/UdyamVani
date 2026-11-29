"""HTTP calls for the real speech providers.

Nothing here logs audio, transcripts, text or keys. A failed call raises SpeechProviderError
with the provider name, the HTTP status and the provider's request id only, so the router can
try the next provider.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import httpx2 as httpx

# The HTTP client logs every request at INFO. Keep it quiet so nothing about a call is logged.
for _name in ("httpx", "httpx2", "httpcore"):
    logging.getLogger(_name).setLevel(logging.WARNING)


class SpeechProviderError(RuntimeError):
    """A speech provider could not answer: network error, timeout, refusal or a bad reply."""

    def __init__(self, provider: str, reason: str, status: int | None = None) -> None:
        super().__init__(f"{provider}: {reason}" + (f" (HTTP {status})" if status else ""))
        self.provider = provider
        self.status = status


def post(
    provider: str,
    url: str,
    *,
    headers: Mapping[str, str],
    timeout: float,
    transport: httpx.BaseTransport | None = None,
    json: Any = None,
    data: Mapping[str, str] | None = None,
    files: Mapping[str, tuple[str, bytes, str]] | None = None,
) -> httpx.Response:
    """POST and return the response, or raise SpeechProviderError."""
    try:
        with httpx.Client(timeout=timeout, transport=transport) as client:
            response = client.post(url, headers=dict(headers), json=json, data=data, files=files)
    except httpx.TimeoutException:
        raise SpeechProviderError(provider, "timed out") from None
    except httpx.HTTPError as error:
        raise SpeechProviderError(provider, f"network error {type(error).__name__}") from None
    if response.status_code >= 400:
        raise SpeechProviderError(provider, f"refused, request id {_request_id(response)}", response.status_code)
    return response


def json_body(provider: str, response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        raise SpeechProviderError(provider, "reply is not JSON", response.status_code) from None
    if not isinstance(body, dict):
        raise SpeechProviderError(provider, "reply is not a JSON object", response.status_code)
    return body


def _request_id(response: httpx.Response) -> str:
    """The provider's request id, if the error reply has one; never the error text."""
    try:
        body = response.json()
    except ValueError:
        return "-"
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and error.get("request_id"):
            return str(error["request_id"])
        if body.get("request_id"):
            return str(body["request_id"])
    return "-"
