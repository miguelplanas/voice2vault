"""
Routes: browse transcription history, view individual lecture notes.
"""

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.config import CLASS_TYPES, normalize_path
from app.db.repository import Repository
from app.models import ClassType, JobStatus, get_class_type_label, parse_class_type

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def get_repo(request: Request) -> Repository:
    return request.app.state.repo


@router.get("/history", response_class=HTMLResponse)
async def history_page(
    request: Request,
    subject_id: Optional[int] = None,
    topic_id: Optional[int] = None,
    class_type: Optional[str] = None,
    status: Optional[JobStatus] = None,
    page: int = 1,
    repo: Repository = Depends(get_repo),
):
    class_type_filter: Optional[ClassType] = parse_class_type(class_type) if class_type else None
    limit = 20
    offset = (page - 1) * limit

    jobs = await repo.list_jobs(
        subject_id=subject_id,
        topic_id=topic_id,
        class_type=class_type_filter,
        status=status,
        limit=limit,
        offset=offset,
    )
    subjects = await repo.get_subjects()

    return templates.TemplateResponse(
        request,
        "history.html",
        {
            "jobs": jobs,
            "subjects": subjects,
            "class_types": CLASS_TYPES,
            "get_class_type_label": get_class_type_label,
            "job_statuses": list(JobStatus),
            "filters": {
                "subject_id": subject_id,
                "topic_id": topic_id,
                "class_type": class_type,
                "status": status,
            },
            "page": page,
            "has_more": len(jobs) == limit,
        },
    )


@router.get("/lecture/{job_id}", response_class=HTMLResponse)
async def lecture_detail(
    request: Request,
    job_id: str,
    tab: str = "notes",
    repo: Repository = Depends(get_repo),
):
    job = await repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Lecture not found")

    notes_content = None
    verbatim_content = None

    def _read_stored_path(stored: str) -> str | None:
        """Resolve a DB-stored path (may be a legacy Windows/relative path)."""
        p = normalize_path(stored)
        if not p.exists() and not p.is_absolute():
            # Legacy relative path: try resolving from the server CWD
            candidate = Path.cwd() / p
            if candidate.exists():
                p = candidate
        if p.exists():
            return p.read_text(encoding="utf-8")
        return None

    if job.notes_path:
        notes_content = _read_stored_path(job.notes_path)

    if job.verbatim_path:
        verbatim_content = _read_stored_path(job.verbatim_path)

    return templates.TemplateResponse(
        request,
        "lecture.html",
        {
            "job": job,
            "notes_content": notes_content,
            "verbatim_content": verbatim_content,
            "active_tab": tab,
            "class_types": CLASS_TYPES,
            "get_class_type_label": get_class_type_label,
        },
    )
