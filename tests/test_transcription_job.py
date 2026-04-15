import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PYDANTIC_AVAILABLE = importlib.util.find_spec("pydantic") is not None


class FakeRepo:
    def __init__(self):
        self.statuses = []
        self.progress = []
        self.results = None

    async def update_job_status(
        self, job_id, status, error_message=None, progress_detail=None
    ):
        self.statuses.append((status, error_message, progress_detail))

    async def update_job_progress(self, job_id, detail):
        self.progress.append(detail)

    async def update_job_result(self, **kwargs):
        self.results = kwargs


class FakeProcessor:
    def get_duration(self, audio_path):
        return 90

    def chunked(self, audio_path, chunk_duration, overlap):
        class _Segments:
            def __enter__(self_inner):
                return [type("Seg", (), {"path": audio_path, "duration": 90})()]

            def __exit__(self_inner, exc_type, exc, tb):
                return False

        return _Segments()


class FakeASR:
    def transcribe(self, audio_path, language):
        return "hola mundo"


class FakeLLM:
    def generate(self, transcript, prompt_name="notes_es", context_vars=None):
        return "# Notes"


@unittest.skipUnless(PYDANTIC_AVAILABLE, "pydantic is not installed.")
class TranscriptionJobTests(unittest.IsolatedAsyncioTestCase):
    async def test_failed_asr_marks_job_failed(self):
        from app.config import settings_from_env
        from app.models import ClassType, JobStatus
        from app.tasks import transcription_job

        repo = FakeRepo()
        settings = settings_from_env(
            {
                "V2V_OBSIDIAN_VAULT_PATH": tempfile.gettempdir(),
                "V2V_ASR_PROVIDER": "whisper",
                "V2V_WHISPER_MODEL_SIZE": "base",
                "V2V_LLM_MODEL": "google:gemini-2.5-flash",
                "V2V_LANGUAGE": "es",
            }
        )
        audio_path = Path(tempfile.gettempdir()) / "voice2vault-fake-audio.mp3"
        audio_path.write_text("x", encoding="utf-8")

        class BrokenProcessor(FakeProcessor):
            def get_duration(self, audio_path):
                raise RuntimeError("probe failed")

        with patch.object(transcription_job, "AudioProcessor", BrokenProcessor), patch.object(
            transcription_job, "_build_asr_provider", return_value=FakeASR()
        ), patch.object(transcription_job, "_build_llm_provider", return_value=FakeLLM()):
            await transcription_job.run_transcription(
                job_id="job-1",
                audio_path=audio_path,
                original_filename="lecture.mp3",
                subject_id=1,
                subject_name="Algorithms",
                subject_slug="algorithms",
                topic_id=1,
                topic_number=1,
                topic_name="Intro",
                class_type=ClassType("Clase"),
                class_number=1,
                repo=repo,
                job_settings=settings,
            )

        self.assertEqual(repo.statuses[-1][0], JobStatus.FAILED)
        self.assertIn("ASR failed", repo.statuses[-1][1])

    async def test_successful_run_persists_result(self):
        from app.config import settings_from_env
        from app.models import ClassType, JobStatus
        from app.tasks import transcription_job

        repo = FakeRepo()
        with tempfile.TemporaryDirectory() as vault_dir:
            settings = settings_from_env(
                {
                    "V2V_OBSIDIAN_VAULT_PATH": vault_dir,
                    "V2V_ASR_PROVIDER": "whisper",
                    "V2V_WHISPER_MODEL_SIZE": "base",
                    "V2V_LLM_MODEL": "google:gemini-2.5-flash",
                    "V2V_LANGUAGE": "es",
                }
            )
            audio_path = Path(vault_dir) / "lecture.mp3"
            audio_path.write_text("x", encoding="utf-8")

            with patch.object(transcription_job, "AudioProcessor", FakeProcessor), patch.object(
                transcription_job, "_build_asr_provider", return_value=FakeASR()
            ), patch.object(transcription_job, "_build_llm_provider", return_value=FakeLLM()):
                await transcription_job.run_transcription(
                    job_id="job-2",
                    audio_path=audio_path,
                    original_filename="lecture.mp3",
                    subject_id=1,
                    subject_name="Algorithms",
                    subject_slug="algorithms",
                    topic_id=1,
                    topic_number=1,
                    topic_name="Intro",
                    class_type=ClassType("Clase"),
                    class_number=1,
                    repo=repo,
                    job_settings=settings,
                )

            self.assertEqual(repo.statuses[-1][0], JobStatus.COMPLETED)
            self.assertIsNotNone(repo.results)
            self.assertTrue(Path(repo.results["verbatim_path"]).exists())
            self.assertTrue(Path(repo.results["notes_path"]).exists())
