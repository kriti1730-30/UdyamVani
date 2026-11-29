"""The FastAPI app and its routes.

Start it from the repository folder, on a free port:

    .venv\\Scripts\\python -m uvicorn app.main:app --port 8001
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.channels import web
from app.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Show the app's own logs (such as language fallbacks) next to uvicorn's.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s: %(message)s")
    init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="UdyamVani", lifespan=lifespan)
    app.include_router(web.router)
    _include_lane_0(app)
    return app


def _include_lane_0(app: FastAPI) -> None:
    """Lane 0 (ENABLE_LANE_0): the live WhatsApp webhook and the WhatsApp Flow endpoint."""
    from app.channels.settings import get_lane_settings

    if get_lane_settings().enable_lane_0:
        from app.channels import flows, webhook

        app.include_router(webhook.router)
        app.include_router(flows.router)


app = create_app()
