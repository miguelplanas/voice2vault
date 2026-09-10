"""
Async transcription orchestrator.
Runs as a FastAPI BackgroundTask — updates job status in the DB at each step.
Pipeline: ingest → ASR → LLM (notes) → save → index
"""

import asyncio
import logging
import tempfile
import traceback
from pathlib import Path
from typing import Optional

from app.config import Settings
from app.db.repository import Repository
from app.ingest.audio_processor import AudioProcessor
from app.ingest.file_handler import FileHandler
from app.models import ClassType, JobStatus
from app.output.index_manager import IndexEntry, IndexManager
from app.tasks.control_registry import ControlRegistry, JobCancelled, JobPaused
from app.output.markdown_formatter import MarkdownFormatter
from app.output.router import VaultRouter

logger = logging.getLogger(__name__)


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        handle.write(content)
        tmp_path = Path(handle.name)
    tmp_path.replace(path)


def _cleanup_output_files(*paths: Path) -> None:
    for path in paths:
        try:
            path.unlink(missing_ok=True)
            if path.parent.exists():
                path.parent.rmdir()
        except OSError:
            continue


def _build_asr_provider(job_settings: Settings):
    provider_name = job_settings.asr_provider
    if provider_name == "whisper":
        from app.asr.whisper_provider import WhisperProvider

        return WhisperProvider(
            model_size=job_settings.whisper_model_size,
            device=job_settings.whisper_device,
            compute_type=job_settings.whisper_compute_type,
        )
    if provider_name == "gemini":
        from app.asr.gemini_provider import GeminiProvider
        from app.google_genai import make_client

        google_client = make_client(
            backend="aistudio",
            api_key=job_settings.google_api_key,
            project=job_settings.google_project,
            location=job_settings.google_location,
            service_account_json=job_settings.google_service_account_json,
        )
        logger.info("Gemini ASR (AI Studio): %s", job_settings.gemini_asr_model)
        return GeminiProvider(client=google_client, model=job_settings.gemini_asr_model)
    if provider_name == "cloud_stt":
        from app.asr.cloud_stt_provider import CloudSTTProvider

        if not job_settings.google_project:
            raise ValueError("V2V_GOOGLE_PROJECT is required for Cloud STT.")
        logger.info("Cloud STT model: %s", job_settings.cloud_stt_model)
        return CloudSTTProvider(
            project=job_settings.google_project,
            location=job_settings.google_location,
            model=job_settings.cloud_stt_model,
            service_account_json=job_settings.google_service_account_json,
        )
    raise ValueError(f"Unknown ASR provider: {provider_name}")


def _build_llm_provider(job_settings: Settings):
    from app.llm.provider import LLMProvider

    return LLMProvider(
        model=job_settings.llm_model,
        provider_keys=job_settings.get_llm_provider_keys(),
        max_tokens=job_settings.llm_max_tokens,
        temperature=job_settings.llm_temperature,
    )


async def _transcribe_audio(
    job_id: str,
    audio_path: Path,
    processor: AudioProcessor,
    asr,
    repo: Repository,
    job_settings: Settings,
) -> tuple[int, str]:
    def _normalize_chunk_text(value: object, chunk_number: int, total_chunks: int) -> str:
        if value is None:
            raise RuntimeError(
                f"ASR chunk {chunk_number}/{total_chunks} returned no text."
            )
        if not isinstance(value, str):
            raise RuntimeError(
                f"ASR chunk {chunk_number}/{total_chunks} returned {type(value).__name__}, expected text."
            )
        text = value.strip()
        if not text:
            raise RuntimeError(
                f"ASR chunk {chunk_number}/{total_chunks} returned empty text."
            )
        return text

    _TRANSIENT_MARKERS = ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED")
    _CHUNK_RETRY_WAITS = (30, 60, 120)  # seconds between per-chunk retry attempts
    _CHUNK_RETRY_WAITS_GEMINI = (10, 20, 40)  # faster schedule for Gemini transient errors

    duration = processor.get_duration(str(audio_path))
    await repo.update_job_status(job_id, JobStatus.TRANSCRIBING)

    speed_factor = 0.3 if job_settings.asr_provider == "gemini" else 1.0
    if job_settings.asr_provider == "gemini":
        # Gemini audio understanding degrades on long chunks (dropped audio,
        # decoding loops). Cap at 5 min to minimise hallucination loops.
        effective_chunk_duration = min(job_settings.chunk_duration, 300)
        effective_overlap = min(job_settings.chunk_overlap, 5)
    else:
        effective_chunk_duration = job_settings.chunk_duration
        effective_overlap = job_settings.chunk_overlap
    raw_segments: list[str] = []
    with processor.chunked(
        str(audio_path),
        chunk_duration=effective_chunk_duration,
        overlap=effective_overlap,
    ) as segments:
        total_chunks = len(segments)

        # Register every chunk up-front so the UI timeline is visible even
        # before the first ASR call returns. upsert_chunk is idempotent —
        # a resumed job reuses the rows it created on the first attempt.
        for i, seg in enumerate(segments):
            await repo.upsert_chunk(
                job_id=job_id, idx=i, start_time=seg.start_time, duration=seg.duration
            )

        ctrl = ControlRegistry.get(job_id)
        ctrl.reset()

        for i, seg in enumerate(segments):
            human_idx = i + 1

            # Check cancel / pause before starting each new chunk.
            # (A completed chunk is never re-done, so this is the safe point.)
            ctrl.check()

            # Skip chunks we already transcribed in a previous run (resume).
            existing = await repo.get_chunk(job_id, i)
            if existing and existing.status.value == "completed" and existing.text:
                raw_segments.append(existing.text)
                continue

            remaining_secs = sum(s.duration for s in segments[i:])
            est_min = round((remaining_secs * speed_factor) / 60)
            base_detail = f"ASR chunk {human_idx}/{total_chunks}"
            if est_min > 0:
                base_detail += f" · ~{est_min} min remaining"

            await repo.mark_chunk_processing(job_id, i)
            chunk_text: Optional[str] = None
            last_exc: Optional[Exception] = None

            chunk_retry_waits = _CHUNK_RETRY_WAITS_GEMINI if job_settings.asr_provider == "gemini" else _CHUNK_RETRY_WAITS
            for attempt, wait_after in enumerate(
                [None, *chunk_retry_waits], start=1
            ):
                if wait_after is not None:
                    retry_detail = f"{base_detail} · retry {attempt - 1}/{len(chunk_retry_waits)} in {wait_after}s"
                    await repo.update_job_progress(job_id, retry_detail)
                    logger.warning("Job %s — %s", job_id, retry_detail)
                    await asyncio.sleep(wait_after)

                await repo.update_job_progress(job_id, base_detail)
                logger.info("Job %s — %s (attempt %d)", job_id, base_detail, attempt)
                try:
                    kwargs = {"language": job_settings.language}
                    text = await asyncio.get_running_loop().run_in_executor(
                        None, lambda: asr.transcribe(seg.path, **kwargs)
                    )
                    chunk_text = _normalize_chunk_text(text, human_idx, total_chunks)
                    break
                except Exception as exc:
                    last_exc = exc
                    exc_str = str(exc)
                    # RECITATION is a Gemini false-positive — skip immediately, no retries.
                    if "recitation" in exc_str.lower():
                        break
                    is_transient = any(m in exc_str for m in _TRANSIENT_MARKERS)
                    is_last_attempt = wait_after == chunk_retry_waits[-1]
                    if not is_transient or is_last_attempt:
                        break

            if chunk_text is None:
                error_msg = str(last_exc) if last_exc else "unknown ASR failure"
                if "recitation" in error_msg.lower():
                    placeholder = "[Segment unavailable — flagged by ASR]"
                    logger.warning(
                        "Job %s — chunk %d/%d skipped (RECITATION).",
                        job_id, human_idx, total_chunks,
                    )
                    await repo.mark_chunk_completed(job_id, i, placeholder)
                    raw_segments.append(placeholder)
                    continue
                await repo.mark_chunk_failed(job_id, i, error_msg)
                raise last_exc or RuntimeError(error_msg)

            await repo.mark_chunk_completed(job_id, i, chunk_text)
            raw_segments.append(chunk_text)

    return duration, _join_segments(raw_segments)


def _join_segments(segments: list[str]) -> str:
    """Concatenate ASR chunks, stripping the overlap duplicated at each boundary.

    Chunks are extracted with an ffmpeg overlap of a few seconds so speech is
    not cut mid-word; that same overlap then appears in both the tail of chunk
    N and the head of chunk N+1. Here we detect the longest suffix of `prev`
    that matches a prefix of `next` (up to ~40 tokens) and drop it from `next`.
    """
    if not segments:
        return ""
    joined = [segments[0]]
    for nxt in segments[1:]:
        prev_tokens = joined[-1].split()
        next_tokens = nxt.split()
        max_k = min(40, len(prev_tokens), len(next_tokens))
        cut = 0
        for k in range(max_k, 3, -1):
            if [t.lower() for t in prev_tokens[-k:]] == [
                t.lower() for t in next_tokens[:k]
            ]:
                cut = k
                break
        joined.append(" ".join(next_tokens[cut:]))
    return "\n\n".join(s for s in joined if s)


def _generate_notes(
    transcript: str,
    subject_name: str,
    pdf_text: Optional[str],
    llm,
    job_settings: Settings,
    job_id: str,
) -> str:
    lang = job_settings.language if job_settings.language in {"es", "en"} else "en"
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
    return llm.generate(transcript, prompt_name=prompt_name, context_vars=context)


def _write_outputs(
    *,
    job_settings: Settings,
    raw_transcript: str,
    notes_text: str,
    subject_name: str,
    subject_slug: str,
    topic_number: int,
    topic_name: Optional[str],
    class_type: ClassType,
    class_number: int,
    duration: int,
) -> tuple[Path, Path]:
    vault_path = job_settings.validate_vault_path()
    route = VaultRouter(vault_path).resolve(
        subject_slug, topic_number, class_type, class_number
    )
    formatter = MarkdownFormatter()
    verbatim_content = formatter.format_verbatim(
        transcript=raw_transcript,
        subject_name=subject_name,
        subject_slug=subject_slug,
        topic_number=topic_number,
        topic_name=topic_name,
        class_type=class_type,
        class_number=class_number,
        duration_seconds=duration,
        asr_provider=job_settings.asr_provider,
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
        llm_model=job_settings.llm_model,
        verbatim_rel_path=route.vault_relative + "/verbatim",
        index_rel_path=f"{subject_slug}/transcriptions/index",
    )

    _atomic_write_text(route.verbatim_path, verbatim_content)
    _atomic_write_text(route.notes_path, notes_content)
    try:
        IndexManager().update(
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
    except Exception:
        _cleanup_output_files(route.verbatim_path, route.notes_path)
        raise
    return route.verbatim_path, route.notes_path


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
    job_settings: Settings,
    pdf_text: Optional[str] = None,
) -> None:
    """
    Full transcription pipeline. Called as a background task.
    Errors are caught, logged, and written to the DB — never raised to the caller.
    """

    async def fail(msg: str) -> None:
        logger.error("Job %s failed: %s", job_id, msg)
        await repo.update_job_status(job_id, JobStatus.FAILED, error_message=msg)

    job_completed = False
    try:
        logger.info(
            "Job %s started with ASR=%s (%s) and LLM=%s",
            job_id,
            job_settings.asr_provider,
            job_settings.selected_asr_model(),
            job_settings.llm_model,
        )

        # Persist the upload path so we can resume without re-uploading.
        await repo.set_job_upload_path(job_id, str(audio_path))
        await repo.clear_job_error(job_id)
        # Clear any stale cancel/pause flags from a previous run.
        ControlRegistry.get(job_id).reset()

        if not audio_path.exists():
            await fail(
                f"Audio file no longer exists at {audio_path}. "
                "Upload may have been cleaned up — please re-upload."
            )
            return

        await repo.update_job_status(job_id, JobStatus.INGESTING)
        processor = AudioProcessor()
        asr = _build_asr_provider(job_settings)
        llm = _build_llm_provider(job_settings)

        try:
            duration, raw_transcript = await _transcribe_audio(
                job_id, audio_path, processor, asr, repo, job_settings
            )
        except JobCancelled:
            logger.info("Job %s cancelled by user.", job_id)
            await repo.update_job_status(job_id, JobStatus.CANCELLED,
                                         error_message="Cancelled by user.")
            return
        except JobPaused:
            logger.info("Job %s paused by user after current chunk.", job_id)
            await repo.update_job_status(job_id, JobStatus.PAUSED,
                                         error_message="Paused by user.")
            return
        except Exception as exc:
            await fail(f"ASR failed: {exc}")
            return

        await repo.update_job_status(
            job_id,
            JobStatus.GENERATING,
            progress_detail=f"Generating notes with {job_settings.llm_model}…",
        )
        try:
            notes_text = _generate_notes(
                raw_transcript, subject_name, pdf_text, llm, job_settings, job_id
            )
        except Exception as exc:
            await fail(f"LLM note generation failed: {exc}")
            return

        await repo.update_job_status(job_id, JobStatus.SAVING)
        try:
            verbatim_path, notes_path = _write_outputs(
                job_settings=job_settings,
                raw_transcript=raw_transcript,
                notes_text=notes_text,
                subject_name=subject_name,
                subject_slug=subject_slug,
                topic_number=topic_number,
                topic_name=topic_name,
                class_type=class_type,
                class_number=class_number,
                duration=duration,
            )
        except Exception as exc:
            await fail(f"Vault save failed: {exc}")
            return

        await repo.update_job_result(
            job_id=job_id,
            duration_seconds=duration,
            verbatim_path=str(verbatim_path),
            notes_path=str(notes_path),
        )
        await repo.update_job_status(job_id, JobStatus.COMPLETED, progress_detail=None)
        job_completed = True
        logger.info(
            "Job %s completed successfully for subject=%s topic=%s file=%s",
            job_id,
            subject_id,
            topic_id,
            original_filename,
        )
    except Exception as exc:
        logger.error("Job %s unexpected error:\n%s", job_id, traceback.format_exc())
        await fail(f"Unexpected error: {exc}")
    finally:
        # Only wipe the upload once the job has fully succeeded — otherwise
        # keep it around so the user can resume / pause-then-resume.
        if job_completed:
            FileHandler.cleanup(audio_path)
            ControlRegistry.remove(job_id)
