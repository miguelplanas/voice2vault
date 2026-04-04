"""
Routes: browse transcription history, view individual lecture notes.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.db.repository import Repository
from app.models import ClassType, JobStatus

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def get_repo(request: Request) -> Repository:
    return request.app.state.repo


@router.get("/history", response_class=HTMLResponse)
async def history_page(
    request: Request,
    subject_id: Optional[int] = None,
    topic_id: Optional[int] = None,
    class_type: Optional[ClassType] = None,
    status: Optional[JobStatus] = None,
    page: int = 1,
    repo: Repository = Depends(get_repo),
):
    limit = 20
    offset = (page - 1) * limit

    jobs = await repo.list_jobs(
        subject_id=subject_id,
        topic_id=topic_id,
        class_type=class_type,
        status=status,
        limit=limit,
        offset=offset,
    )
    subjects = await repo.get_subjects()

    return templates.TemplateResponse(request, "history.html", {
        "jobs": jobs,
        "subjects": subjects,
        "class_types": list(ClassType),
        "job_statuses": list(JobStatus),
        "filters": {
            "subject_id": subject_id,
            "topic_id": topic_id,
            "class_type": class_type,
            "status": status,
        },
        "page": page,
        "has_more": len(jobs) == limit,
    })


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

    if job.notes_path:
        from pathlib import Path
        notes_file = Path(job.notes_path)
        if notes_file.exists():
            notes_content = notes_file.read_text(encoding="utf-8")

    if job.verbatim_path:
        from pathlib import Path
        verbatim_file = Path(job.verbatim_path)
        if verbatim_file.exists():
            verbatim_content = verbatim_file.read_text(encoding="utf-8")

    return templates.TemplateResponse(request, "lecture.html", {
        "job": job,
        "notes_content": notes_content,
        "verbatim_content": verbatim_content,
        "active_tab": tab,
    })
