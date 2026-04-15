import importlib.util
import tempfile
import unittest
from pathlib import Path

AIOSQLITE_AVAILABLE = importlib.util.find_spec("aiosqlite") is not None
PYDANTIC_AVAILABLE = importlib.util.find_spec("pydantic") is not None


@unittest.skipUnless(
    AIOSQLITE_AVAILABLE and PYDANTIC_AVAILABLE,
    "Database test dependencies are not installed.",
)
class RepositoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from app.db.database import Database
        from app.db.repository import Repository

        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "voice2vault.db"
        self.db = Database(self.db_path)
        await self.db.connect()
        self.repo = Repository(self.db)

        self.subject = await self.repo.create_subject("Algorithms", "algorithms")
        self.topic = await self.repo.create_topic(self.subject.id, 1, "Intro")

    async def asyncTearDown(self):
        await self.db.close()
        self.tmp_dir.cleanup()

    async def test_database_migrations_create_expected_columns(self):
        async with self.db.conn.execute("PRAGMA table_info(jobs)") as cur:
            columns = {row["name"] for row in await cur.fetchall()}
        self.assertIn("progress_detail", columns)
        self.assertIn("asr_model", columns)

    async def test_job_status_transitions_are_enforced(self):
        from app.models import ClassType, JobStatus

        await self.repo.create_job(
            job_id="job-1",
            subject_id=self.subject.id,
            topic_id=self.topic.id,
            class_type=ClassType("Clase"),
            class_number=1,
            audio_filename="lecture.mp3",
            asr_provider="whisper",
            asr_model="base",
            llm_model="google:gemini-2.5-flash",
        )

        await self.repo.update_job_status("job-1", JobStatus.INGESTING)
        with self.assertRaises(ValueError):
            await self.repo.update_job_status("job-1", JobStatus.COMPLETED)

    async def test_delete_topic_is_repo_owned(self):
        await self.repo.delete_topic(self.subject.id, self.topic.id)
        topic = await self.repo.get_topic(self.topic.id)
        self.assertIsNone(topic)
