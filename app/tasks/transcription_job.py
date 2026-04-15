"""
Async transcription orchestrator.
Runs as a FastAPI BackgroundTask — updates job status in the DB at each step.
Pipeline: ingest → ASR → LLM (verbatim cleanup) → LLM (notes) → save → index
"""

import asyncio
import logging
import traceback
from pathlib import Path
from typing import Optional

from app.config import settings
from app.db.repository import Repository
from app.ingest.audio_processor import AudioProcessor
from app.ingest.file_handler import FileHandler
from app.models import ClassType, JobStatus
from app.output.index_manager import IndexEntry, IndexManager
from app.output.markdown_formatter import MarkdownFormatter
from app.output.router import VaultRouter

logger = logging.getLogger(__name__)


async def run_transcription(
    job_id: str,
    audio_path: Path,
    original_filename: str,
    subject_id: int,
    subject_name: str,
    subject_slug: str,
    topic_id: int,
    topic_number: int,
    topic_name: Optional[str],
    class_type: ClassType,
    class_number: int,
    repo: Repository,
    pdf_text: Optional[str] = None,
) -> None:
    """
    Full transcription pipeline. Called as a background task.
    Errors are caught, logged, and written to the DB — never raised to the caller.
    """

    async def fail(msg: str) -> None:
        logger.error("Job %s failed: %s", job_id, msg)
        await repo.update_job_status(job_id, JobStatus.FAILED, error_message=msg)

    try:
        # ── 1. Ingest ────────────────────────────────────────────────────
        await repo.update_job_status(job_id, JobStatus.INGESTING)

        processor = AudioProcessor()
        try:
            duration = processor.get_duration(str(audio_path))
        except Exception as e:
            await fail(f"Audio probe failed: {e}")
            return

        # ── 2. Build provider instances ──────────────────────────────────
        asr_provider_name = settings.asr_provider
        if asr_provider_name == "whisper":
            from app.asr.whisper_provider import WhisperProvider

            asr = WhisperProvider(
                model_size=settings.whisper_model_size,
                device=settings.whisper_device,
                compute_type=settings.whisper_compute_type,
            )
        elif asr_provider_name == "gemini":
            from app.asr.gemini_provider import GeminiProvider
            from app.google_genai import make_client

            try:
                google_client = make_client(
                    backend="aistudio",
                    api_key=settings.google_api_key,
                    project=settings.google_project,
                    location=settings.google_location,
                    service_account_json=settings.google_service_account_json,
                )
            except ValueError as e:
                await fail(str(e))
                return
            asr = GeminiProvider(client=google_client, model=settings.gemini_asr_model)
            logger.info("Gemini ASR (AI Studio): %s", settings.gemini_asr_model)
        elif asr_provider_name == "cloud_stt":
            from app.asr.cloud_stt_provider import CloudSTTProvider

            if not settings.google_project:
                await fail("V2V_GOOGLE_PROJECT is required for Cloud STT.")
                return
            asr = CloudSTTProvider(
                project=settings.google_project,
                location=settings.google_location,
                model=settings.cloud_stt_model,
                service_account_json=settings.google_service_account_json,
            )
            logger.info("Cloud STT model: %s", settings.cloud_stt_model)
        else:
            await fail(f"Unknown ASR provider: {asr_provider_name}")
            return

        from app.llm.provider import LLMProvider

        llm = LLMProvider(
            model=settings.llm_model,
            provider_keys=settings.get_llm_provider_keys(),
            max_tokens=settings.llm_max_tokens,
            temperature=settings.llm_temperature,
        )

        # ── 3. Transcribe (ASR) ──────────────────────────────────────────
        await repo.update_job_status(job_id, JobStatus.TRANSCRIBING)

        # Speed heuristic for ETA: Gemini is ~0.3× real-time (fast cloud API),
        # Whisper on CPU is ~1× real-time.
        speed_factor = 0.3 if asr_provider_name == "gemini" else 1.0

        raw_segments: list[str] = []
        try:
            with processor.chunked(
                str(audio_path),
                chunk_duration=settings.chunk_duration,
                overlap=settings.chunk_overlap,
            ) as segments:
                total_chunks = len(segments)
                for i, seg in enumerate(segments, 1):
                    remaining_secs = sum(s.duration for s in segments[i - 1 :])
                    est_min = round((remaining_secs * speed_factor) / 60)
                    detail = f"ASR chunk {i}/{total_chunks}"
                    if est_min > 0:
                        detail += f" · ~{est_min} min remaining"
                    await repo.update_job_progress(job_id, detail)
                    logger.info("Job %s — %s", job_id, detail)
                    loop = asyncio.get_event_loop()
                    text = await loop.run_in_executor(
                        None, asr.transcribe, seg.path, settings.language
                    )
                    raw_segments.append(text)
        except Exception as e:
            await fail(f"ASR failed: {e}")
            return

        raw_transcript = "\n\n".join(raw_segments)

        # ── 4. LLM — notes generation ────────────────────────────────────
        await repo.update_job_status(job_id, JobStatus.GENERATING)
        await repo.update_job_progress(
            job_id, f"Generating notes with {settings.llm_model}…"
        )

        lang = settings.language if settings.language in ("es", "en") else "en"
        if pdf_text:
            prompt_name = f"notes_{lang}_with_slides"
            context = {"subject_name": subject_name, "pdf_context": pdf_text}
            logger.info(
                "Using slides-enhanced prompt for job %s (%d chars of PDF)",
                job_id,
                len(pdf_text),
            )
        else:
            prompt_name = f"notes_{lang}"
            context = {"subject_name": subject_name}

        try:
            notes_text = llm.generate(
                raw_transcript,
                prompt_name=prompt_name,
                context_vars=context,
            )
        except Exception as e:
            await fail(f"LLM note generation failed: {e}")
            return

        verbatim_text = raw_transcript

        # ── 5. Save to vault ─────────────────────────────────────────────
        await repo.update_job_status(job_id, JobStatus.SAVING)

        try:
            vault_path = settings.validate_vault_path()
        except ValueError as e:
            await fail(str(e))
            return

        router = VaultRouter(vault_path)
        route = router.resolve(subject_slug, topic_number, class_type, class_number)

        formatter = MarkdownFormatter()
        verbatim_content = formatter.format_verbatim(
            transcript=verbatim_text,
            subject_name=subject_name,
            subject_slug=subject_slug,
            topic_number=topic_number,
            topic_name=topic_name,
            class_type=class_type,
            class_number=class_number,
            duration_seconds=duration,
            asr_provider=asr_provider_name,
            notes_rel_path=route.vault_relative + "/notes",
        )
        notes_content = formatter.format_notes(
            notes_text=notes_text,
            subject_name=subject_name,
            subject_slug=subject_slug,
            topic_number=topic_number,
            topic_name=topic_name,
            class_type=class_type,
            class_number=class_number,
            duration_seconds=duration,
            llm_model=settings.llm_model,
            verbatim_rel_path=route.vault_relative + "/verbatim",
            index_rel_path=f"{subject_slug}/transcriptions/index",
        )

        route.verbatim_path.write_text(verbatim_content, encoding="utf-8")
        route.notes_path.write_text(notes_content, encoding="utf-8")

        # Update index
        index_mgr = IndexManager()
        index_mgr.update(
            index_path=route.index_path,
            subject_name=subject_name,
            subject_slug=subject_slug,
            new_entry=IndexEntry(
                topic_number=topic_number,
                topic_name=topic_name,
                class_type=class_type,
                class_number=class_number,
                vault_relative=route.vault_relative,
            ),
        )

        # ── 6. Persist results ────────────────────────────────────────────
        await repo.update_job_result(
            job_id=job_id,
            duration_seconds=duration,
            verbatim_path=str(route.verbatim_path),
            notes_path=str(route.notes_path),
        )
        await repo.update_job_status(job_id, JobStatus.COMPLETED)
        logger.info("Job %s completed successfully.", job_id)

    except Exception as e:
        logger.error("Job %s unexpected error:\n%s", job_id, traceback.format_exc())
        await fail(f"Unexpected error: {e}")
    finally:
        FileHandler.cleanup(audio_path)
