"""
FastAPI application factory.
Handles startup (DB init, vault validation) and mounts all routers.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import ConfigStore, Settings, load_settings, settings as default_settings
from app.db.database import Database
from app.db.repository import Repository
from app.routes import config_routes, history, transcribe

logging.basicConfig(
    level=logging.DEBUG if default_settings.debug else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Connect to DB on startup, close on shutdown."""
    runtime_settings: Settings = app.state.settings
    db = Database(runtime_settings.db_path)
    await db.connect()
    app.state.db = db
    app.state.repo = Repository(db)

    try:
        runtime_settings.validate_vault_path()
    except ValueError as exc:
        logger.warning("Vault path validation failed at startup: %s", exc)

    if not runtime_settings.is_loopback_host():
        logger.warning(
            "Voice2Vault is configured to bind to %s. This app is intended for trusted localhost use.",
            runtime_settings.host,
        )

    # Reset any jobs that were in-flight when the server last died.
    # They can never complete without their background task, so mark them failed.
    async with db.conn.execute(
        "UPDATE jobs SET status = 'failed', error_message = 'Server restarted — please resubmit.'"
        " WHERE status IN ('queued', 'ingesting', 'transcribing', 'generating', 'saving')"
    ) as cur:
        if cur.rowcount:
            logger.warning("Reset %d orphaned job(s) to 'failed' on startup.", cur.rowcount)
    await db.conn.commit()

    logger.info("Voice2Vault started. DB: %s", runtime_settings.db_path)
    yield
    await db.close()
    logger.info("Voice2Vault shut down.")


def create_app(
    runtime_settings: Settings | None = None,
    config_store: ConfigStore | None = None,
) -> FastAPI:
    resolved_store = config_store or ConfigStore()
    resolved_settings = runtime_settings or resolved_store.load_settings()

    app = FastAPI(
        title="Voice2Vault",
        description="Transcribe university lectures into Obsidian study notes.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.config_store = resolved_store
    app.state.settings = resolved_settings

    app.mount("/static", StaticFiles(directory="app/static"), name="static")
    app.include_router(transcribe.router)
    app.include_router(history.router)
    app.include_router(config_routes.router)
    return app


app = create_app()
