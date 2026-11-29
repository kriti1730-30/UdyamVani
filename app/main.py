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
from app.pages import router as pages_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Show the app's own logs (such as language fallbacks) next to uvicorn's.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s: %(message)s")
    init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="UdyamVani", lifespan=lifespan)
    app.include_router(web.router)
    app.include_router(pages_router)
    return app


app = create_app()
