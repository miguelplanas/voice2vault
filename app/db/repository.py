"""
CRUD operations for subjects, topics, and jobs.
All methods are async and operate on the shared aiosqlite connection.
"""

import logging
from datetime import datetime, timezone
from typing import List, Optional

import aiosqlite

from app.db.database import Database
from app.models import (
    ChunkSchema,
    ChunkStatus,
    ClassType,
    JobResponse,
    JobStatus,
    SubjectSchema,
    TopicSchema,
    parse_class_type,
)

logger = logging.getLogger(__name__)

_ACTIVE = {JobStatus.QUEUED, JobStatus.INGESTING, JobStatus.TRANSCRIBING,
           JobStatus.GENERATING, JobStatus.SAVING}

_ALLOWED_JOB_TRANSITIONS: dict[JobStatus, set[JobStatus]] = {
    JobStatus.QUEUED:       {JobStatus.INGESTING, JobStatus.FAILED, JobStatus.CANCELLED},
    JobStatus.INGESTING:    {JobStatus.TRANSCRIBING, JobStatus.FAILED, JobStatus.PAUSED, JobStatus.CANCELLED},
    JobStatus.TRANSCRIBING: {JobStatus.GENERATING, JobStatus.FAILED, JobStatus.PAUSED, JobStatus.CANCELLED},
    JobStatus.GENERATING:   {JobStatus.SAVING, JobStatus.FAILED, JobStatus.PAUSED, JobStatus.CANCELLED},
    JobStatus.SAVING:       {JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED},
    JobStatus.COMPLETED:    set(),
    JobStatus.CANCELLED:    set(),
    # Resume: failed/paused → back into the pipeline
    JobStatus.FAILED:       {JobStatus.INGESTING, JobStatus.TRANSCRIBING},
    JobStatus.PAUSED:       {JobStatus.INGESTING, JobStatus.TRANSCRIBING},
}


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_job(row: aiosqlite.Row) -> JobResponse:
    d = dict(row)
    return JobResponse(
        id=d["id"],
        status=JobStatus(d["status"]),
        subject_name=d.get("subject_name"),
        topic_number=d.get("topic_number"),
        topic_name=d.get("topic_name"),
        class_type=parse_class_type(d.get("class_type")),
        class_number=d.get("class_number"),
        audio_filename=d.get("audio_filename"),
        audio_duration_seconds=d.get("audio_duration_seconds"),
        asr_provider=d.get("asr_provider"),
        asr_model=d.get("asr_model"),
        llm_model=d.get("llm_model"),
        error_message=d.get("error_message"),
        progress_detail=d.get("progress_detail"),
        verbatim_path=d.get("verbatim_path"),
        notes_path=d.get("notes_path"),
        upload_path=d.get("upload_path"),
        created_at=d.get("created_at"),
        completed_at=d.get("completed_at"),
    )


class Repository:
    """Data access layer — wraps raw SQL against the Database connection."""

    def __init__(self, db: Database):
        self.db = db

    async def get_subjects(self) -> List[SubjectSchema]:
        async with self.db.conn.execute(
            "SELECT id, name, slug FROM subjects ORDER BY name"
        ) as cur:
            rows = await cur.fetchall()
        return [SubjectSchema(id=r["id"], name=r["name"], slug=r["slug"]) for r in rows]

    async def get_subject(self, subject_id: int) -> Optional[SubjectSchema]:
        async with self.db.conn.execute(
            "SELECT id, name, slug FROM subjects WHERE id = ?", (subject_id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        return SubjectSchema(id=row["id"], name=row["name"], slug=row["slug"])

    async def create_subject(self, name: str, slug: str) -> SubjectSchema:
        async with self.db.conn.execute(
            "INSERT INTO subjects (name, slug) VALUES (?, ?)", (name, slug)
        ) as cur:
            subject_id = cur.lastrowid
        await self.db.conn.commit()
        return SubjectSchema(id=subject_id, name=name, slug=slug)

    async def delete_subject(self, subject_id: int) -> None:
        await self.db.conn.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
        await self.db.conn.commit()

    async def get_topics(self, subject_id: int) -> List[TopicSchema]:
        async with self.db.conn.execute(
            "SELECT id, subject_id, number, name FROM topics "
            "WHERE subject_id = ? ORDER BY number",
            (subject_id,),
        ) as cur:
            rows = await cur.fetchall()
        return [
            TopicSchema(
                id=r["id"],
                subject_id=r["subject_id"],
                number=r["number"],
                name=r["name"],
            )
            for r in rows
        ]

    async def get_topic(self, topic_id: int) -> Optional[TopicSchema]:
        async with self.db.conn.execute(
            "SELECT id, subject_id, number, name FROM topics WHERE id = ?", (topic_id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        return TopicSchema(
            id=row["id"],
            subject_id=row["subject_id"],
            number=row["number"],
            name=row["name"],
        )

    async def create_topic(
        self, subject_id: int, number: int, name: Optional[str] = None
    ) -> TopicSchema:
        async with self.db.conn.execute(
            "INSERT OR IGNORE INTO topics (subject_id, number, name) VALUES (?, ?, ?)",
            (subject_id, number, name),
        ) as cur:
            topic_id = cur.lastrowid
        if not topic_id:
            async with self.db.conn.execute(
                "SELECT id FROM topics WHERE subject_id = ? AND number = ?",
                (subject_id, number),
            ) as cur:
                row = await cur.fetchone()
                topic_id = row["id"]
        await self.db.conn.commit()
        topic = await self.get_topic(topic_id)
        if topic is None:
            raise RuntimeError(f"Topic {topic_id} was not found after creation.")
        return topic

    async def delete_topic(self, subject_id: int, topic_id: int) -> None:
        await self.db.conn.execute(
            "DELETE FROM topics WHERE id = ? AND subject_id = ?",
            (topic_id, subject_id),
        )
        await self.db.conn.commit()

    async def create_job(
        self,
        job_id: str,
        subject_id: int,
        topic_id: int,
        class_type: ClassType,
        class_number: int,
        audio_filename: str,
        asr_provider: str,
        asr_model: str,
        llm_model: str,
    ) -> None:
        await self.db.conn.execute(
            """INSERT INTO jobs
               (id, subject_id, topic_id, class_type, class_number,
                audio_filename, asr_provider, asr_model, llm_model)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                job_id,
                subject_id,
                topic_id,
                class_type.value,
                class_number,
                audio_filename,
                asr_provider,
                asr_model,
                llm_model,
            ),
        )
        await self.db.conn.commit()

    async def update_job_status(
        self,
        job_id: str,
        status: JobStatus,
        error_message: Optional[str] = None,
        progress_detail: Optional[str] = None,
    ) -> None:
        current = await self.get_job(job_id)
        if current is None:
            raise ValueError(f"Job not found: {job_id}")
        if current.status != status and status not in _ALLOWED_JOB_TRANSITIONS[current.status]:
            raise ValueError(
                f"Invalid job transition: {current.status.value} -> {status.value}"
            )
        completed_at = (
            _utcnow_iso()
            if status in {JobStatus.COMPLETED, JobStatus.FAILED,
                          JobStatus.PAUSED, JobStatus.CANCELLED}
            else None
        )
        terminal_progress = None if completed_at else progress_detail
        await self.db.conn.execute(
            """UPDATE jobs
               SET status = ?, error_message = ?, completed_at = ?, progress_detail = COALESCE(?, progress_detail)
               WHERE id = ?""",
            (status.value, error_message, completed_at, terminal_progress, job_id),
        )
        await self.db.conn.commit()

    async def update_job_progress(self, job_id: str, detail: str) -> None:
        job = await self.get_job(job_id)
        if job is None:
            raise ValueError(f"Job not found: {job_id}")
        if job.status in {JobStatus.COMPLETED, JobStatus.FAILED}:
            raise ValueError("Cannot update progress for a terminal job.")
        await self.db.conn.execute(
            "UPDATE jobs SET progress_detail = ? WHERE id = ?",
            (detail, job_id),
        )
        await self.db.conn.commit()

    async def update_job_result(
        self,
        job_id: str,
        duration_seconds: int,
        verbatim_path: str,
        notes_path: str,
    ) -> None:
        await self.db.conn.execute(
            """UPDATE jobs
               SET audio_duration_seconds = ?, verbatim_path = ?, notes_path = ?
               WHERE id = ?""",
            (duration_seconds, verbatim_path, notes_path, job_id),
        )
        await self.db.conn.commit()

    async def get_job(self, job_id: str) -> Optional[JobResponse]:
        async with self.db.conn.execute(
            """SELECT j.*, s.name AS subject_name, s.slug AS subject_slug,
                      t.number AS topic_number, t.name AS topic_name
               FROM jobs j
               LEFT JOIN subjects s ON j.subject_id = s.id
               LEFT JOIN topics   t ON j.topic_id   = t.id
               WHERE j.id = ?""",
            (job_id,),
        ) as cur:
            row = await cur.fetchone()
        return _row_to_job(row) if row else None

    async def list_jobs(
        self,
        subject_id: Optional[int] = None,
        topic_id: Optional[int] = None,
        class_type: Optional[ClassType] = None,
        status: Optional[JobStatus] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[JobResponse]:
        where = []
        params: list = []

        if subject_id is not None:
            where.append("j.subject_id = ?")
            params.append(subject_id)
        if topic_id is not None:
            where.append("j.topic_id = ?")
            params.append(topic_id)
        if class_type is not None:
            where.append("j.class_type = ?")
            params.append(class_type.value)
        if status is not None:
            where.append("j.status = ?")
            params.append(status.value)

        where_clause = f"WHERE {' AND '.join(where)}" if where else ""
        params += [limit, offset]

        async with self.db.conn.execute(
            f"""SELECT j.*, s.name AS subject_name, s.slug AS subject_slug,
                       t.number AS topic_number, t.name AS topic_name
                FROM jobs j
                LEFT JOIN subjects s ON j.subject_id = s.id
                LEFT JOIN topics   t ON j.topic_id   = t.id
                {where_clause}
                ORDER BY j.created_at DESC
                LIMIT ? OFFSET ?""",
            params,
        ) as cur:
            rows = await cur.fetchall()
        return [_row_to_job(r) for r in rows]

    # ── upload path (enables resume) ────────────────────────────────────────

    async def set_job_upload_path(self, job_id: str, path: str) -> None:
        await self.db.conn.execute(
            "UPDATE jobs SET upload_path = ? WHERE id = ?", (path, job_id)
        )
        await self.db.conn.commit()

    async def clear_job_error(self, job_id: str) -> None:
        await self.db.conn.execute(
            "UPDATE jobs SET error_message = NULL, completed_at = NULL WHERE id = ?",
            (job_id,),
        )
        await self.db.conn.commit()

    # ── chunks ──────────────────────────────────────────────────────────────

    async def upsert_chunk(
        self,
        job_id: str,
        idx: int,
        start_time: int,
        duration: int,
    ) -> None:
        """Create a chunk row in PENDING if it does not exist yet (idempotent)."""
        await self.db.conn.execute(
            """INSERT INTO job_chunks (job_id, idx, start_time, duration, status)
               VALUES (?, ?, ?, ?, 'pending')
               ON CONFLICT(job_id, idx) DO NOTHING""",
            (job_id, idx, start_time, duration),
        )
        await self.db.conn.commit()

    async def mark_chunk_processing(self, job_id: str, idx: int) -> None:
        await self.db.conn.execute(
            """UPDATE job_chunks
               SET status = 'processing',
                   attempts = attempts + 1,
                   error = NULL,
                   updated_at = CURRENT_TIMESTAMP
               WHERE job_id = ? AND idx = ?""",
            (job_id, idx),
        )
        await self.db.conn.commit()

    async def mark_chunk_completed(self, job_id: str, idx: int, text: str) -> None:
        await self.db.conn.execute(
            """UPDATE job_chunks
               SET status = 'completed', text = ?, error = NULL,
                   updated_at = CURRENT_TIMESTAMP
               WHERE job_id = ? AND idx = ?""",
            (text, job_id, idx),
        )
        await self.db.conn.commit()

    async def mark_chunk_failed(self, job_id: str, idx: int, error: str) -> None:
        await self.db.conn.execute(
            """UPDATE job_chunks
               SET status = 'failed', error = ?,
                   updated_at = CURRENT_TIMESTAMP
               WHERE job_id = ? AND idx = ?""",
            (error, job_id, idx),
        )
        await self.db.conn.commit()

    async def reset_failed_chunks(self, job_id: str) -> None:
        """Resume helper: flip every FAILED or PROCESSING chunk back to PENDING."""
        await self.db.conn.execute(
            """UPDATE job_chunks
               SET status = 'pending', error = NULL,
                   updated_at = CURRENT_TIMESTAMP
               WHERE job_id = ? AND status IN ('failed', 'processing')""",
            (job_id,),
        )
        await self.db.conn.commit()

    async def list_chunks(self, job_id: str) -> List[ChunkSchema]:
        async with self.db.conn.execute(
            """SELECT job_id, idx, start_time, duration, status, text,
                      attempts, error
               FROM job_chunks WHERE job_id = ? ORDER BY idx""",
            (job_id,),
        ) as cur:
            rows = await cur.fetchall()
        return [
            ChunkSchema(
                job_id=r["job_id"],
                idx=r["idx"],
                start_time=r["start_time"],
                duration=r["duration"],
                status=ChunkStatus(r["status"]),
                text=r["text"],
                attempts=r["attempts"],
                error=r["error"],
            )
            for r in rows
        ]

    async def get_chunk(self, job_id: str, idx: int) -> Optional[ChunkSchema]:
        async with self.db.conn.execute(
            """SELECT job_id, idx, start_time, duration, status, text, attempts, error
               FROM job_chunks WHERE job_id = ? AND idx = ?""",
            (job_id, idx),
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        return ChunkSchema(
            job_id=row["job_id"],
            idx=row["idx"],
            start_time=row["start_time"],
            duration=row["duration"],
            status=ChunkStatus(row["status"]),
            text=row["text"],
            attempts=row["attempts"],
            error=row["error"],
        )

    async def delete_chunks(self, job_id: str) -> None:
        await self.db.conn.execute(
            "DELETE FROM job_chunks WHERE job_id = ?", (job_id,)
        )
        await self.db.conn.commit()
