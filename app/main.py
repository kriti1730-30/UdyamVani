"""The FastAPI app and its routes.

Start it from the repository folder, on a free port:

    .venv\\Scripts\\python -m uvicorn app.main:app --port 8001
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import config
from app.channels import web
from app.db import init_db
from app.pages import router as pages_router

log = logging.getLogger("app.main")


def _say_setup() -> None:
    """One look at the start log says which .env was read, and whether the engine and real speech are on."""
    read, looked = config.env_files()
    if read:
        log.info("settings from %s", ", ".join(str(path) for path in read))
    elif looked:
        log.warning("no .env file found (looked for %s); using the defaults", ", ".join(str(path) for path in looked))
    if config.secrets_dir():
        log.info("settings also from the secret files in %s", config.secrets_dir())
    settings = config.get_settings()
    if not settings.enable_lane_a:
        log.warning("ENABLE_LANE_A is off, so the chat only greets. Set ENABLE_LANE_A=true in .env and restart.")
    from app.speech import get_stt, get_tts  # after the settings: the providers read them

    for kind, provider, name in (("speech-to-text", get_stt(), "STT_PROVIDER"), ("text-to-speech", get_tts(), "TTS_PROVIDER")):
        chains = getattr(provider, "describe", None)
        if chains is None:
            log.warning("%s is the mock (%s=%s, or no provider key in .env): voice is not real",
                        kind, name, getattr(settings, name.lower()))
        else:
            log.info("%s: %s", kind, ", ".join(f"{lang}={'/'.join(names)}" for lang, names in chains().items()))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Show the app's own logs (such as language fallbacks) next to uvicorn's.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s: %(message)s")
    _say_setup()
    init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="UdyamVani", lifespan=lifespan)
    app.include_router(web.router)
    app.include_router(pages_router)
    return app


app = create_app()
