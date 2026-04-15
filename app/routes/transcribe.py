"""
Routes: audio upload, job status, taxonomy management.
"""

import uuid
from typing import Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from pathlib import Path

from app.config import CLASS_TYPES, Settings
from app.db.repository import Repository
from app.ingest.file_handler import FileHandler
from app.ingest.pdf_handler import extract_pdf_text
from app.models import ClassType, JobResponse, JobStatus, get_class_type_label
from app.tasks.control_registry import ControlRegistry
from app.tasks.transcription_job import run_transcription

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def get_repo(request: Request) -> Repository:
    return request.app.state.repo


def get_runtime_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_file_handler(
    settings: Settings = Depends(get_runtime_settings),
) -> FileHandler:
    return FileHandler(max_size_mb=settings.max_upload_size_mb)


@router.get("/", response_class=HTMLResponse)
async def index(request: Request, repo: Repository = Depends(get_repo)):
    subjects = await repo.get_subjects()
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "subjects": subjects,
            "class_types": CLASS_TYPES,
        },
    )


@router.get("/status/{job_id}", response_class=HTMLResponse)
async def status_page(
    request: Request, job_id: str, repo: Repository = Depends(get_repo)
):
    job = await repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return templates.TemplateResponse(
        request,
        "status.html",
        {
            "job": job,
            "class_types": CLASS_TYPES,
            "get_class_type_label": get_class_type_label,
        },
    )


@router.post("/api/transcribe")
async def submit_transcription(
    background_tasks: BackgroundTasks,
    request: Request,
    audio: UploadFile = File(...),
    subject_id: int = Form(...),
    topic_id: int = Form(...),
    class_type: ClassType = Form(...),
    class_number: int = Form(...),
    slides: Optional[UploadFile] = File(None),
    repo: Repository = Depends(get_repo),
    settings: Settings = Depends(get_runtime_settings),
    file_handler: FileHandler = Depends(get_file_handler),
):
    """Accept an audio upload (+ optional PDF slides) and queue a transcription job."""
    subject = await repo.get_subject(subject_id)
    if subject is None:
        raise HTTPException(status_code=400, detail="Subject not found.")
    topic = await repo.get_topic(topic_id)
    if topic is None or topic.subject_id != subject_id:
        raise HTTPException(status_code=400, detail="Topic not found for subject.")

    try:
        audio_path = await file_handler.save_upload(audio)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    pdf_text: Optional[str] = None
    if slides and slides.filename:
        import tempfile
        from pathlib import Path as _Path

        suffix = _Path(slides.filename).suffix.lower()
        if suffix != ".pdf":
            raise HTTPException(status_code=400, detail="Slides must be a PDF file.")
        tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        try:
            content = await slides.read()
            tmp.write(content)
            tmp.flush()
            pdf_text = extract_pdf_text(tmp.name)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not read PDF: {exc}")
        finally:
            tmp.close()
            _Path(tmp.name).unlink(missing_ok=True)

    job_id = str(uuid.uuid4())
    job_settings = settings.copy_for_job()
    await repo.create_job(
        job_id=job_id,
        subject_id=subject_id,
        topic_id=topic_id,
        class_type=class_type,
        class_number=class_number,
        audio_filename=audio.filename or audio_path.name,
        asr_provider=job_settings.asr_provider,
        asr_model=job_settings.selected_asr_model(),
        llm_model=job_settings.llm_model,
    )

    background_tasks.add_task(
        run_transcription,
        job_id=job_id,
        audio_path=audio_path,
        original_filename=audio.filename or audio_path.name,
        subject_id=subject_id,
        subject_name=subject.name,
        subject_slug=subject.slug,
        topic_id=topic_id,
        topic_number=topic.number,
        topic_name=topic.name,
        class_type=class_type,
        class_number=class_number,
        repo=repo,
        job_settings=job_settings,
        pdf_text=pdf_text,
    )

    return {"job_id": job_id, "status": "queued"}


@router.get("/api/status/{job_id}", response_model=JobResponse)
async def get_job_status(job_id: str, repo: Repository = Depends(get_repo)):
    job = await repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/api/events/{job_id}")
async def job_events(job_id: str, repo: Repository = Depends(get_repo)):
    """Server-Sent Events stream — sends job status updates until terminal state."""
    import asyncio
    import json

    from fastapi.responses import StreamingResponse

    terminal = {"completed", "failed"}

    async def event_stream():
        seen_status = (None, None)
        for _ in range(600):
            job = await repo.get_job(job_id)
            if job is None:
                yield 'data: {"error": "job not found"}\n\n'
                return
            current_sig = (job.status.value, job.progress_detail)
            if current_sig != seen_status:
                seen_status = current_sig
                payload = json.dumps(
                    {
                        "status": job.status.value,
                        "error": job.error_message,
                        "progress_detail": job.progress_detail,
                    }
                )
                yield f"data: {payload}\n\n"
            if job.status.value in terminal:
                return
            await asyncio.sleep(1)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


_ACTIVE_STATUSES = {"queued", "ingesting", "transcribing", "generating", "saving"}


@router.post("/api/jobs/{job_id}/cancel")
async def cancel_job(job_id: str, repo: Repository = Depends(get_repo)):
    """Signal the running background task to stop after the current chunk."""
    job = await repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status.value not in _ACTIVE_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel a job in status '{job.status.value}'.",
        )
    ControlRegistry.get(job_id).cancel()
    return {"job_id": job_id, "signal": "cancel"}


@router.post("/api/jobs/{job_id}/pause")
async def pause_job(job_id: str, repo: Repository = Depends(get_repo)):
    """Signal the running background task to pause after the current chunk."""
    job = await repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status.value not in _ACTIVE_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot pause a job in status '{job.status.value}'.",
        )
    ControlRegistry.get(job_id).pause()
    return {"job_id": job_id, "signal": "pause"}


@router.post("/api/jobs/{job_id}/unpause")
async def unpause_job(job_id: str, repo: Repository = Depends(get_repo)):
    """Clear the pause flag (no-op if the job already stopped)."""
    ControlRegistry.get(job_id).unpause()
    return {"job_id": job_id, "signal": "unpause"}


@router.get("/api/jobs/{job_id}/chunks", response_class=HTMLResponse)
async def job_chunks_partial(
    request: Request,
    job_id: str,
    repo: Repository = Depends(get_repo),
):
    """HTMX partial: timeline of per-chunk progress + rolling verbatim."""
    job = await repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    chunks = await repo.list_chunks(job_id)
    total_duration = sum(c.duration for c in chunks) if chunks else (
        job.audio_duration_seconds or 0
    )
    done = sum(1 for c in chunks if c.status.value == "completed")
    all_text = " ".join(c.text or "" for c in chunks if c.text)
    word_count = len(all_text.split()) if all_text.strip() else 0
    return templates.TemplateResponse(
        request,
        "partials/chunk_timeline.html",
        {
            "job": job,
            "chunks": chunks,
            "total_duration": total_duration,
            "done_count": done,
            "total_count": len(chunks),
            "word_count": word_count,
        },
    )


@router.post("/api/jobs/{job_id}/resume")
async def resume_job(
    background_tasks: BackgroundTasks,
    job_id: str,
    repo: Repository = Depends(get_repo),
    settings: Settings = Depends(get_runtime_settings),
):
    """Resume a FAILED job by re-queuing the background task.

    The audio file is re-read from the upload path stored in the DB; any
    chunk already marked COMPLETED is skipped — only the ones that failed
    or never ran are re-transcribed.
    """
    job = await repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status not in {JobStatus.FAILED, JobStatus.PAUSED}:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot resume job in status {job.status.value}",
        )
    if not job.upload_path:
        raise HTTPException(
            status_code=400,
            detail="Original audio path is unknown — please re-upload from scratch.",
        )
    audio_path = Path(job.upload_path)
    if not audio_path.exists():
        raise HTTPException(
            status_code=400,
            detail="Original audio file was cleaned up — please re-upload.",
        )

    subject = await repo.get_subject(job.__dict__.get("subject_id") or 0) if False else None
    # get_job doesn't expose subject_id/topic_id directly — re-query the row.
    async with repo.db.conn.execute(
        "SELECT subject_id, topic_id FROM jobs WHERE id = ?", (job_id,)
    ) as cur:
        row = await cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Job row missing")
    subject_id = row["subject_id"]
    topic_id = row["topic_id"]
    subject = await repo.get_subject(subject_id)
    topic = await repo.get_topic(topic_id)
    if subject is None or topic is None:
        raise HTTPException(status_code=400, detail="Subject/topic missing for this job.")

    # Flip failed/processing chunks back to pending, then re-enter the pipeline.
    await repo.reset_failed_chunks(job_id)
    await repo.update_job_status(job_id, JobStatus.INGESTING)

    job_settings = settings.copy_for_job()
    background_tasks.add_task(
        run_transcription,
        job_id=job_id,
        audio_path=audio_path,
        original_filename=job.audio_filename or audio_path.name,
        subject_id=subject_id,
        subject_name=subject.name,
        subject_slug=subject.slug,
        topic_id=topic_id,
        topic_number=topic.number,
        topic_name=topic.name,
        class_type=job.class_type,
        class_number=job.class_number,
        repo=repo,
        job_settings=job_settings,
        pdf_text=None,
    )
    return {"job_id": job_id, "status": "resumed"}


@router.get("/api/taxonomy/subjects")
async def list_subjects(repo: Repository = Depends(get_repo)):
    return await repo.get_subjects()


@router.post("/api/taxonomy/subjects")
async def create_subject(
    name: str = Form(...), slug: str = Form(...), repo: Repository = Depends(get_repo)
):
    import re

    clean_slug = re.sub(r"[^\w-]", "", slug.lower().replace(" ", "-"))
    try:
        return await repo.create_subject(name=name, slug=clean_slug)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/api/taxonomy/subjects/{subject_id}")
async def delete_subject(subject_id: int, repo: Repository = Depends(get_repo)):
    await repo.delete_subject(subject_id)
    return {"deleted": subject_id}


@router.get("/api/taxonomy/subjects/{subject_id}/topics")
async def list_topics(subject_id: int, repo: Repository = Depends(get_repo)):
    return await repo.get_topics(subject_id)


@router.post("/api/taxonomy/subjects/{subject_id}/topics")
async def create_topic(
    subject_id: int,
    number: int = Form(...),
    name: Optional[str] = Form(None),
    repo: Repository = Depends(get_repo),
):
    return await repo.create_topic(subject_id=subject_id, number=number, name=name)
