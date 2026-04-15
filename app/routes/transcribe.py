"""
Routes: audio upload, job status, taxonomy management.
"""

import uuid
from typing import Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Form,
    HTTPException,
    Request,
    UploadFile,
    File,
)
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.config import CLASS_TYPES, settings
from app.db.repository import Repository
from app.ingest.file_handler import FileHandler
from app.ingest.pdf_handler import extract_pdf_text
from app.models import ClassType, JobResponse, get_class_type_label
from app.tasks.transcription_job import run_transcription

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def get_repo(request: Request) -> Repository:
    return request.app.state.repo


def get_file_handler() -> FileHandler:
    return FileHandler(max_size_mb=settings.max_upload_size_mb)


# ── Pages ──────────────────────────────────────────────────────────────────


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


# ── API ────────────────────────────────────────────────────────────────────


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
    file_handler: FileHandler = Depends(get_file_handler),
):
    """Accept an audio upload (+ optional PDF slides) and queue a transcription job."""
    # Validate taxonomy
    subject = await repo.get_subject(subject_id)
    if subject is None:
        raise HTTPException(status_code=400, detail="Subject not found.")
    topic = await repo.get_topic(topic_id)
    if topic is None:
        raise HTTPException(status_code=400, detail="Topic not found.")

    # Save audio upload
    try:
        audio_path = await file_handler.save_upload(audio)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Extract PDF text if slides provided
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
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Could not read PDF: {e}")
        finally:
            tmp.close()
            _Path(tmp.name).unlink(missing_ok=True)

    # Create job record
    job_id = str(uuid.uuid4())
    await repo.create_job(
        job_id=job_id,
        subject_id=subject_id,
        topic_id=topic_id,
        class_type=class_type,
        class_number=class_number,
        audio_filename=audio.filename,
        asr_provider=settings.asr_provider,
        llm_model=settings.llm_model,
    )

    # Queue background task
    background_tasks.add_task(
        run_transcription,
        job_id=job_id,
        audio_path=audio_path,
        original_filename=audio.filename,
        subject_id=subject_id,
        subject_name=subject.name,
        subject_slug=subject.slug,
        topic_id=topic_id,
        topic_number=topic.number,
        topic_name=topic.name,
        class_type=class_type,
        class_number=class_number,
        repo=repo,
        pdf_text=pdf_text,
    )

    return {"job_id": job_id, "status": "queued"}


@router.get("/api/status/{job_id}", response_model=JobResponse)
async def get_job_status(job_id: str, repo: Repository = Depends(get_repo)):
    job = await repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


# ── SSE progress stream ────────────────────────────────────────────────────


@router.get("/api/events/{job_id}")
async def job_events(job_id: str, repo: Repository = Depends(get_repo)):
    """Server-Sent Events stream — sends job status updates until terminal state."""
    import asyncio
    from fastapi.responses import StreamingResponse

    TERMINAL = {"completed", "failed"}

    async def event_stream():
        seen_status = (None, None)
        for _ in range(600):  # max ~10 minutes of polling
            job = await repo.get_job(job_id)
            if job is None:
                yield 'data: {"error": "job not found"}\n\n'
                return
            current_sig = (job.status.value, job.progress_detail)
            if current_sig != seen_status:
                seen_status = current_sig
                import json

                payload = json.dumps(
                    {
                        "status": job.status.value,
                        "error": job.error_message,
                        "progress_detail": job.progress_detail,
                    }
                )
                yield f"data: {payload}\n\n"
            if job.status.value in TERMINAL:
                return
            await asyncio.sleep(1)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


# ── Taxonomy API ───────────────────────────────────────────────────────────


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
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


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
