"""
SQLite database setup using aiosqlite.
Raw SQL — no ORM. Three tables: subjects, topics, jobs.
"""

import logging
from pathlib import Path

import aiosqlite

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS subjects (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT    NOT NULL UNIQUE,
    slug       TEXT    NOT NULL UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS topics (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    number     INTEGER NOT NULL,
    name       TEXT,
    UNIQUE(subject_id, number)
);

CREATE TABLE IF NOT EXISTS jobs (
    id                    TEXT PRIMARY KEY,
    subject_id            INTEGER REFERENCES subjects(id),
    topic_id              INTEGER REFERENCES topics(id),
    class_type            TEXT    NOT NULL,
    class_number          INTEGER NOT NULL,
    status                TEXT    NOT NULL DEFAULT 'queued',
    error_message         TEXT,
    audio_filename        TEXT    NOT NULL,
    audio_duration_seconds INTEGER,
    verbatim_path         TEXT,
    notes_path            TEXT,
    asr_provider          TEXT,
    llm_model             TEXT,
    created_at            TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at          TIMESTAMP
);
"""


class Database:
    """Manages the aiosqlite connection and schema initialization."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        """Open the connection and create tables if needed."""
        self._conn = await aiosqlite.connect(self.db_path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode=WAL;")
        await self._conn.execute("PRAGMA foreign_keys=ON;")
        await self._conn.executescript(SCHEMA)
        await self._conn.commit()
        await self._migrate()
        logger.info("Database connected: %s", self.db_path)

    async def _migrate(self) -> None:
        """Apply any schema additions that CREATE TABLE IF NOT EXISTS won't cover."""
        try:
            await self._conn.execute("ALTER TABLE jobs ADD COLUMN progress_detail TEXT")
            await self._conn.commit()
            logger.info("Migration: added progress_detail column to jobs.")
        except Exception:
            pass  # Column already exists

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database not connected. Call connect() first.")
        return self._conn
