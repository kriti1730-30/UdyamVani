"""Settings read from .env. The names are exactly the ones in .env.example.

Environment variables override .env. Read settings through get_settings(), never at import time,
so tests can replace them.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from functools import lru_cache
from pathlib import Path
from typing import TypeVar
from urllib.parse import urlsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger("app.config")
T = TypeVar("T")

# The project folder: the one that holds app/.
PROJECT_DIR = Path(__file__).resolve().parents[1]

# The .env files: the project folder's, then the one in the folder the server starts in, which
# wins. So a server started from another folder still reads the project's .env. Tests set this
# to None so they never read a developer's .env or its keys.
ENV_FILE_DEFAULT = (str(PROJECT_DIR / ".env"), ".env")
ENV_FILE: tuple[str, ...] | str | None = ENV_FILE_DEFAULT

# Secret files, one per setting and named like it (SARVAM_API_KEY), as Render's Secret Files and
# Docker secrets provide them; read when the folder exists. Environment variables win over them.
# Tests set this to None.
SECRETS_DIR: str | None = "/etc/secrets"


class Settings(BaseSettings):
    """One field per name in .env.example."""

    model_config = SettingsConfigDict(env_file_encoding="utf-8", extra="ignore")

    # WhatsApp Cloud API
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_business_account_id: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_display_number: str = ""  # optional: the number people message, for the "continue on WhatsApp" link (wa.me)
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
    nlu_base_url: str = ""  # an OpenAI-compatible API root for NLU_PROVIDER=llm, e.g. https://api.x.ai/v1
    # One Sarvam key for speech-to-text, text-to-speech, translation and chat. Empty model and
    # speaker lines mean the defaults in app/speech/sarvam.py.
    sarvam_api_key: str = ""
    sarvam_stt_model: str = ""
    sarvam_tts_model: str = ""
    sarvam_translate_model: str = ""
    sarvam_tts_speaker_hi: str = ""
    sarvam_tts_speaker_en: str = ""
    sarvam_tts_speaker_gu: str = ""
    sarvam_tts_speaker_mr: str = ""
    sarvam_tts_speaker_ta: str = ""
    sarvam_tts_speaker_te: str = ""

    # Speech providers per language: "hi=xai,en=xai,gu=sarvam". A language not named uses
    # STT_PROVIDER / TTS_PROVIDER. A provider that does not speak the language is skipped.
    stt_provider_by_language: str = ""
    tts_provider_by_language: str = ""
    # Text-to-speech speed for each talking mode (04, "Outgoing WhatsApp messages").
    tts_rate_quick: float = 1.0
    tts_rate_normal: float = 0.95
    tts_rate_slow: float = 0.85
    speech_timeout_seconds: float = 30.0
    # Sarvam (hi, en, gu, mr, ta, te): one key for speech-to-text, text-to-speech, translation and
    # chat. Empty model and speaker lines use the defaults in app/speech/sarvam.py. A speaker must
    # belong to the text-to-speech model (bulbul:v4-flash personas, such as ritu_hi_customer);
    # SARVAM_TTS_SPEAKER_<LANG> picks one language's voice, SARVAM_TTS_SPEAKER the rest.
    sarvam_api_key: str = ""
    sarvam_stt_model: str = ""
    sarvam_stt_mode: str = "transcribe"
    sarvam_tts_model: str = ""
    sarvam_tts_speaker: str = ""
    sarvam_tts_speaker_hi: str = ""
    sarvam_tts_speaker_en: str = ""
    sarvam_tts_speaker_gu: str = ""
    sarvam_tts_speaker_mr: str = ""
    sarvam_tts_speaker_ta: str = ""
    sarvam_tts_speaker_te: str = ""
    sarvam_tts_preprocess: bool = True
    sarvam_translate_model: str = ""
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
    # Lane B (documents): D4 wiring in S3, and UIDAI Secure QR certificates (paths, comma-separated)
    enable_lane_b: bool = False
    uidai_qr_cert_paths: str = ""
    files_dir: str = "./files"
    tz: str = "Asia/Kolkata"
    default_mode: str = "normal"
    trust_line: str = "start_of_conversation"
    demo_mode: bool = True

    # Lanes (feature flags, build-waves.md "Safety rules")
    enable_lane_a: bool = False  # Lane A: the conversation engine and understanding

    # Deletion
    delete_after_loan_approved_days: int = 7
    delete_after_silence_days: int = 90
    web_demo_session_hours: int = 24

    @model_validator(mode="after")
    def _fill_sarvam_keys(self) -> Settings:
        """Copy SARVAM_API_KEY into an empty provider key when that provider is actually Sarvam.

        Badges read stt_api_key, tts_api_key, translate_api_key and nlu_api_key. An explicit key
        is left alone. The mock and the rules stay keyless. The understanding key is filled only
        when NLU_BASE_URL is Sarvam's own API, so the Sarvam key is never sent to another host.
        """
        key = self.sarvam_api_key
        if not key:
            return self
        if self.stt_provider.strip().lower() == "sarvam" and not self.stt_api_key:
            self.stt_api_key = key
        if self.tts_provider.strip().lower() == "sarvam" and not self.tts_api_key:
            self.tts_api_key = key
        if self.translate_provider.strip().lower() == "sarvam" and not self.translate_api_key:
            self.translate_api_key = key
        if self.nlu_provider.strip().lower() == "llm" and not self.nlu_api_key and is_sarvam_url(self.nlu_base_url):
            self.nlu_api_key = key
        return self

    @property
    def channel_list(self) -> list[str]:
        """CHANNELS as a list, for example ["meta", "web"]."""
        return _split(self.channels)

    @property
    def uidai_qr_cert_path_list(self) -> list[str]:
        """UIDAI_QR_CERT_PATHS as a list; the certificates stay outside the repository."""
        return _split(self.uidai_qr_cert_paths)

    @property
    def language_list(self) -> list[str]:
        """LANGUAGES as a list, for example ["hi", "en", "gu", "mr", "ta", "te"]."""
        return _split(self.languages)


def is_sarvam_url(url: str) -> bool:
    """True for an https URL on Sarvam's own domain (sarvam.ai or a subdomain of it)."""
    parts = urlsplit((url or "").strip())
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and (host == "sarvam.ai" or host.endswith(".sarvam.ai"))


def _split(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


@lru_cache
def get_settings() -> Settings:
    """The settings of this process. After changing them, call get_settings.cache_clear()."""
    return Settings(_env_file=ENV_FILE, _secrets_dir=secrets_dir())


def secrets_dir() -> str | None:
    """SECRETS_DIR when that folder exists (so a missing folder is not an error)."""
    return SECRETS_DIR if SECRETS_DIR and Path(SECRETS_DIR).is_dir() else None


def env_files() -> tuple[list[Path], list[Path]]:
    """(the .env files that exist and are read, every place looked), for the startup log."""
    names = [ENV_FILE] if isinstance(ENV_FILE, str) else list(ENV_FILE or ())
    looked = list(dict.fromkeys(Path(name).resolve() for name in names))
    return [path for path in looked if path.is_file()], looked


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
