"""
FastAPI application factory.
Handles startup (DB init, vault validation) and mounts all routers.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db.database import Database
from app.db.repository import Repository
from app.routes import transcribe, history, config_routes

logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Connect to DB on startup, close on shutdown."""
    db = Database(settings.db_path)
    await db.connect()
    app.state.db = db
    app.state.repo = Repository(db)
    logger.info("Voice2Vault started. DB: %s", settings.db_path)

    yield

    await db.close()
    logger.info("Voice2Vault shut down.")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Voice2Vault",
        description="Transcribe university lectures into Obsidian study notes.",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.mount("/static", StaticFiles(directory="app/static"), name="static")

    app.include_router(transcribe.router)
    app.include_router(history.router)
    app.include_router(config_routes.router)

    return app


app = create_app()
