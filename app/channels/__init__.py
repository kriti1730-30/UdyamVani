"""Channel adapters: meta (WhatsApp Cloud API), sandbox (fallback provider) and web (/web/message).

See "Incoming WhatsApp messages", "Outgoing WhatsApp messages" and "Browser chat" in
04_WHATSAPP_VOICE_TECH.md. get_channel("meta") or get_channel("sandbox") gives that adapter; it
registers a factory below that takes the settings and returns the adapter, or None when it
cannot run (for example, no token), in which case the mock channel is used.
"""

from __future__ import annotations

from collections.abc import Callable

from app.channels.base import Channel, InboundMessage, deliver
from app.channels.mock import MockChannel
from app.config import Settings, choose_provider, get_settings

CHANNEL_PROVIDERS: dict[str, Callable[[Settings], Channel | None]] = {}


def _meta(settings: Settings) -> Channel | None:
    """The live WhatsApp Cloud API adapter, when its token and phone number id are set."""
    if not (settings.whatsapp_access_token and settings.whatsapp_phone_number_id):
        return None
    from app.channels.meta import MetaChannel

    return MetaChannel(settings)


CHANNEL_PROVIDERS["meta"] = _meta


def get_channel(name: str, settings: Settings | None = None) -> Channel:
    settings = settings or get_settings()
    return choose_provider("channel", name, CHANNEL_PROVIDERS, lambda: MockChannel(name=name), settings)


__all__ = ["CHANNEL_PROVIDERS", "Channel", "InboundMessage", "MockChannel", "deliver", "get_channel"]
