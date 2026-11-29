"""Settings read from .env. The names are exactly the ones in .env.example.

Environment variables override .env. Read settings through get_settings(), never at import time,
so tests can replace them.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from functools import lru_cache
from typing import TypeVar

from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger("app.config")
T = TypeVar("T")

# The .env file, relative to the folder the server starts in. Tests set this to None so they
# never read a developer's .env or its keys.
ENV_FILE: str | None = ".env"


class Settings(BaseSettings):
    """One field per name in .env.example."""

    model_config = SettingsConfigDict(env_file_encoding="utf-8", extra="ignore")

    # WhatsApp Cloud API
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_business_account_id: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_verify_token: str = ""
    graph_api_version: str = "v27.0"

    # Channels: meta, sandbox, web
    channels: str = "meta,web"
    sandbox_account_id: str = ""
    sandbox_auth_token: str = ""
    sandbox_from_number: str = ""

    # Languages
    languages: str = "hi,en,gu,mr,ta,te"
    default_language: str = "hi"

    # Speech, translation and understanding (the mocks work without keys)
    stt_provider: str = "mock"
    stt_api_key: str = ""
    tts_provider: str = "mock"
    tts_api_key: str = ""
    translate_provider: str = "mock"
    translate_api_key: str = ""
    nlu_provider: str = "rules"
    nlu_api_key: str = ""
    nlu_model: str = ""

    # Speech providers per language: "hi=xai,en=xai,gu=sarvam". A language not named uses
    # STT_PROVIDER / TTS_PROVIDER. A provider that does not speak the language is skipped.
    stt_provider_by_language: str = ""
    tts_provider_by_language: str = ""
    # Text-to-speech speed for each talking mode (04, "Outgoing WhatsApp messages").
    tts_rate_quick: float = 1.0
    tts_rate_normal: float = 0.95
    tts_rate_slow: float = 0.85
    speech_timeout_seconds: float = 30.0
    # Sarvam (hi, en, gu, mr, ta, te). An empty speaker uses the model's default voice.
    sarvam_api_key: str = ""
    sarvam_stt_model: str = "saaras:v4"
    sarvam_stt_mode: str = "transcribe"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_speaker: str = ""
    sarvam_tts_preprocess: bool = True
    # xAI (hi, en only). An empty voice uses xAI's default voice.
    xai_api_key: str = ""
    xai_stt_model: str = "grok-voice-transcribe-2.0"
    xai_tts_voice: str = ""

    # App
    public_base_url: str = ""
    admin_password: str = ""
    data_encryption_key: str = ""
    database_url: str = "sqlite:///./app.db"
    borrower_case_contracts: bool = False
    files_dir: str = "./files"
    tz: str = "Asia/Kolkata"
    default_mode: str = "normal"
    trust_line: str = "start_of_conversation"
    demo_mode: bool = True

    # Deletion
    delete_after_loan_approved_days: int = 7
    delete_after_silence_days: int = 90
    web_demo_session_hours: int = 24

    @property
    def channel_list(self) -> list[str]:
        """CHANNELS as a list, for example ["meta", "web"]."""
        return _split(self.channels)

    @property
    def language_list(self) -> list[str]:
        """LANGUAGES as a list, for example ["hi", "en", "gu", "mr", "ta", "te"]."""
        return _split(self.languages)


def _split(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


@lru_cache
def get_settings() -> Settings:
    """The settings of this process. After changing them, call get_settings.cache_clear()."""
    return Settings(_env_file=ENV_FILE)


def choose_provider(
    kind: str,
    name: str,
    registry: Mapping[str, Callable[[Settings], T | None]],
    mock: Callable[[], T],
    settings: Settings,
) -> T:
    """The provider called `name` in `registry`, or the mock.

    A registry entry makes its provider from the settings, or returns None when it cannot run
    (for example, no key). The mock is used for "mock", for a name not in the registry, and for
    a provider that cannot run; the last two are logged.
    """
    name = (name or "mock").strip().lower()
    if name != "mock":
        factory = registry.get(name)
        if factory is None:
            log.warning("%s provider %r is not available; using the mock", kind, name)
        else:
            provider = factory(settings)
            if provider is not None:
                return provider
            log.warning("%s provider %r cannot run (no key?); using the mock", kind, name)
    return mock()
