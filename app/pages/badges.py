"""Live / Sandbox / Spec-mock for each integration.

The badge is the mode this process would actually answer in. Lane 0
(WhatsApp) and the browser channel are Live and are never replaced by a
fixture. Everything else is Spec-mock until a real provider can run.
The contract column is the mode named in the canonical spec.
"""

from __future__ import annotations

from typing import Any

from app.config import Settings, get_settings

Mode = str

# Order and contract targets follow the canonical integration table.
CONTRACTS: dict[str, Mode] = {
    "whatsapp": "Live",
    "web": "Live",
    "aa": "Sandbox",
    "whatsapp_flows": "Sandbox",
    "templates": "Spec-mock",
    "gst": "Live",
    "udyam": "Live",
    "udin": "Live",
    "mca": "Live",
    "eri": "Spec-mock",
    "uidai_qr": "Sandbox",
    "stt": "Live",
    "tts": "Live",
    "nlu": "Live",
    "translate": "Live",
    "jansamarth": "Live",
}

_SPEECH = ("stt", "tts", "nlu", "translate")
_LOCAL_PROVIDERS = {"", "mock", "rules"}


def integration_status(settings: Settings | None = None) -> list[dict[str, Any]]:
    settings = settings or get_settings()
    return [
        {"service": service, "badge": _actual(service, settings), "contract": contract}
        for service, contract in CONTRACTS.items()
    ]


def _actual(service: str, settings: Settings) -> Mode:
    if service in ("whatsapp", "web", "jansamarth"):
        return "Live"
    if service == "eri":
        return "Spec-mock"
    if service in _SPEECH:
        provider = getattr(settings, f"{service}_provider", "mock")
        key = getattr(settings, f"{service}_api_key", "")
        if provider not in _LOCAL_PROVIDERS and key:
            return "Live"
        return "Spec-mock"
    # AA, Flows, templates and the public lookups have no transport configured
    # here, so a call would be answered from the labelled fixture.
    return "Spec-mock"
