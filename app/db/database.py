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
    id                     TEXT PRIMARY KEY,
    subject_id             INTEGER REFERENCES subjects(id),
    topic_id               INTEGER REFERENCES topics(id),
    class_type             TEXT    NOT NULL,
    class_number           INTEGER NOT NULL,
    status                 TEXT    NOT NULL DEFAULT 'queued',
    error_message          TEXT,
    audio_filename         TEXT    NOT NULL,
    audio_duration_seconds INTEGER,
    verbatim_path          TEXT,
    notes_path             TEXT,
    asr_provider           TEXT,
    asr_model              TEXT,
    llm_model              TEXT,
    progress_detail        TEXT,
    created_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at           TIMESTAMP
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version    INTEGER PRIMARY KEY,
    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

MIGRATIONS: list[tuple[int, tuple[str, ...]]] = [
    (
        1,
        (
            "ALTER TABLE jobs ADD COLUMN progress_detail TEXT",
            "ALTER TABLE jobs ADD COLUMN asr_model TEXT",
        ),
    ),
    (
        2,
        (
            "ALTER TABLE jobs ADD COLUMN upload_path TEXT",
            """CREATE TABLE IF NOT EXISTS job_chunks (
                job_id      TEXT    NOT NULL,
                idx         INTEGER NOT NULL,
                start_time  INTEGER NOT NULL,
                duration    INTEGER NOT NULL,
                status      TEXT    NOT NULL DEFAULT 'pending',
                text        TEXT,
                attempts    INTEGER NOT NULL DEFAULT 0,
                error       TEXT,
                updated_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (job_id, idx),
                FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
            )""",
            "CREATE INDEX IF NOT EXISTS idx_job_chunks_job ON job_chunks(job_id)",
        ),
    ),
]


class Database:
    """Manages the aiosqlite connection and schema initialization."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        """Open the connection and create tables if needed."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.db_path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode=WAL;")
        await self._conn.execute("PRAGMA foreign_keys=ON;")
        await self._conn.executescript(SCHEMA)
        await self._run_migrations()
        await self._conn.commit()
        logger.info("Database connected: %s", self.db_path)

    async def _run_migrations(self) -> None:
        async with self.conn.execute(
            "SELECT version FROM schema_migrations ORDER BY version"
        ) as cur:
            applied_rows = await cur.fetchall()
        applied = {row["version"] for row in applied_rows}

        for version, statements in MIGRATIONS:
            if version in applied:
                continue
            logger.info("Applying DB migration %s", version)
            for statement in statements:
                try:
                    await self.conn.execute(statement)
                except aiosqlite.OperationalError as exc:
                    if "duplicate column name" in str(exc).lower():
                        continue
                    raise
            await self.conn.execute(
                "INSERT INTO schema_migrations (version) VALUES (?)", (version,)
            )

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database not connected. Call connect() first.")
        return self._conn
