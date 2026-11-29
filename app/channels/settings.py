"""Lane 0 settings that app/config.py does not hold yet, read from the same .env.

The WhatsApp token, phone number id, WABA id, app secret and verify token stay in app/config.py
(WHATSAPP_*). Only the Lane 0 feature flag and the WhatsApp Flow key live here, so the shared
settings file is untouched until the lane merges.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from app import config


class LaneZeroSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file_encoding="utf-8", extra="ignore")

    enable_lane_0: bool = False  # ENABLE_LANE_0: mounts /webhook and /flows/endpoint
    flow_private_key: str = ""  # FLOW_PRIVATE_KEY: PEM text, or the path of a PEM file outside the repo
    flow_private_key_passphrase: str = ""  # FLOW_PRIVATE_KEY_PASSPHRASE
    whatsapp_flow_id_pdf_password: str = ""  # WHATSAPP_FLOW_ID_PDF_PASSWORD: the draft Flow's id
    whatsapp_registration_pin: str = ""  # WHATSAPP_REGISTRATION_PIN: the number's 6-digit two-step PIN
    send_queue_max_retries: int = 5  # SEND_QUEUE_MAX_RETRIES: attempts after a 131056 rate limit
    send_queue_backoff_seconds: float = 4.0  # SEND_QUEUE_BACKOFF_SECONDS: first wait, doubled each retry

    def flow_private_key_pem(self) -> bytes:
        value = self.flow_private_key.strip()
        if not value:
            return b""
        if value.startswith("-----BEGIN"):
            return value.replace("\\n", "\n").encode("ascii")
        return Path(value).read_bytes()


@lru_cache
def get_lane_settings() -> LaneZeroSettings:
    """After changing them, call get_lane_settings.cache_clear()."""
    return LaneZeroSettings(_env_file=config.ENV_FILE)
