"""
Routes: settings page — read/write .env configuration.
"""

from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.db.repository import Repository

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def get_repo(request: Request) -> Repository:
    return request.app.state.repo


ENV_FILE = Path(".env")


def _read_env() -> dict:
    """Read .env into a dict (skip comments and blanks)."""
    env: dict = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                env[k.strip()] = v.strip()
    return env


def _write_env(env: dict) -> None:
    """Write dict back to .env."""
    lines = [f"{k}={v}" for k, v in env.items()]
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    from app.config import (
        ASR_ENGINES,
        LLM_MODELS,
        WHISPER_DEVICES,
        WHISPER_COMPUTE_TYPES,
    )

    env = _read_env()
    return templates.TemplateResponse(
        request,
        "settings.html",
        {
            "env": env,
            "settings": settings,
            "asr_engines": ASR_ENGINES,
            "llm_models": LLM_MODELS,
            "whisper_devices": WHISPER_DEVICES,
            "whisper_compute_types": WHISPER_COMPUTE_TYPES,
        },
    )


@router.post("/api/settings")
async def update_settings(request: Request):
    from app.config import ASR_ENGINES

    form = await request.form()
    env = _read_env()

    # Scalar settings
    for env_key, form_key in [
        ("V2V_OBSIDIAN_VAULT_PATH", "obsidian_vault_path"),
        ("V2V_ASR_PROVIDER", "asr_provider"),
        ("V2V_LLM_MODEL", "llm_model"),
        ("V2V_LANGUAGE", "language"),
        ("V2V_WHISPER_DEVICE", "whisper_device"),
        ("V2V_WHISPER_COMPUTE_TYPE", "whisper_compute_type"),
        ("V2V_GOOGLE_BACKEND", "google_backend"),
        ("V2V_GOOGLE_PROJECT", "google_project"),
        ("V2V_GOOGLE_LOCATION", "google_location"),
        ("V2V_GOOGLE_SERVICE_ACCOUNT_JSON", "google_service_account_json"),
    ]:
        val = str(form.get(form_key, "") or "").strip()
        if val:
            env[env_key] = val

    # ASR model fields — driven entirely by the registry, no hardcoding here
    for spec in ASR_ENGINES.values():
        val = str(form.get(spec.form_field, "") or "").strip()
        if val:
            env[spec.env_var] = val

    # API keys — only write if provided (never overwrite with blank)
    for env_key, form_key in [
        ("V2V_GOOGLE_API_KEY", "google_api_key"),
        ("V2V_GROQ_API_KEY", "groq_api_key"),
    ]:
        val = str(form.get(form_key, "") or "").strip()
        if val:
            env[env_key] = val

    _write_env(env)
    settings.reload()
    return RedirectResponse(url="/settings?saved=1", status_code=303)


# ── Subjects HTML partials (for HTMX) ─────────────────────────────────────


async def _render_subjects(request: Request, repo: Repository) -> HTMLResponse:
    subjects = await repo.get_subjects()
    return templates.TemplateResponse(
        request,
        "partials/subjects_list.html",
        {
            "subjects": subjects,
        },
    )


@router.get("/settings/subjects", response_class=HTMLResponse)
async def subjects_partial(request: Request, repo: Repository = Depends(get_repo)):
    return await _render_subjects(request, repo)


@router.post("/settings/subjects", response_class=HTMLResponse)
async def create_subject_htmx(
    request: Request,
    name: str = Form(...),
    slug: str = Form(...),
    repo: Repository = Depends(get_repo),
):
    import re

    clean_slug = re.sub(r"[^\w-]", "", slug.lower().replace(" ", "-"))
    await repo.create_subject(name=name, slug=clean_slug)
    return await _render_subjects(request, repo)


@router.delete("/settings/subjects/{subject_id}", response_class=HTMLResponse)
async def delete_subject_htmx(
    request: Request,
    subject_id: int,
    repo: Repository = Depends(get_repo),
):
    await repo.delete_subject(subject_id)
    return await _render_subjects(request, repo)


# ── Units (topics) HTML partials ──────────────────────────────────────────


async def _render_units(
    request: Request, repo: Repository, subject_id: int
) -> HTMLResponse:
    units = await repo.get_topics(subject_id)
    return templates.TemplateResponse(
        request,
        "partials/units_list.html",
        {
            "units": units,
            "subject_id": subject_id,
        },
    )


@router.get("/settings/subjects/{subject_id}/units", response_class=HTMLResponse)
async def units_partial(
    request: Request,
    subject_id: int,
    repo: Repository = Depends(get_repo),
):
    return await _render_units(request, repo, subject_id)


@router.post("/settings/subjects/{subject_id}/units", response_class=HTMLResponse)
async def create_unit_htmx(
    request: Request,
    subject_id: int,
    number: int = Form(...),
    repo: Repository = Depends(get_repo),
):
    await repo.create_topic(subject_id=subject_id, number=number, name=None)
    return await _render_units(request, repo, subject_id)


@router.delete(
    "/settings/subjects/{subject_id}/units/{unit_id}", response_class=HTMLResponse
)
async def delete_unit_htmx(
    request: Request,
    subject_id: int,
    unit_id: int,
    repo: Repository = Depends(get_repo),
):
    await repo.db.conn.execute(
        "DELETE FROM topics WHERE id = ? AND subject_id = ?", (unit_id, subject_id)
    )
    await repo.db.conn.commit()
    return await _render_units(request, repo, subject_id)
