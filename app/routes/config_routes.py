"""
Routes: settings page — read/write .env configuration.
"""

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from app.config import (
    ASR_ENGINES,
    LLM_MODELS,
    SECRET_ENV_KEYS,
    WHISPER_COMPUTE_TYPES,
    WHISPER_DEVICES,
    ConfigStore,
    Settings,
    format_validation_error,
    settings_from_env,
)
from app.db.repository import Repository

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def get_repo(request: Request) -> Repository:
    return request.app.state.repo


def get_config_store(request: Request) -> ConfigStore:
    return request.app.state.config_store


def get_runtime_settings(request: Request) -> Settings:
    return request.app.state.settings


def _env_for_display(env: dict[str, str]) -> dict[str, str]:
    display = dict(env)
    for key in SECRET_ENV_KEYS:
        display[key] = ""
    return display


def _render_settings_page(
    request: Request,
    env: dict[str, str],
    settings: Settings,
    secret_statuses: dict[str, bool],
    error_message: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "settings.html",
        {
            "env": _env_for_display(env),
            "settings": settings,
            "asr_engines": ASR_ENGINES,
            "llm_models": LLM_MODELS,
            "whisper_devices": WHISPER_DEVICES,
            "whisper_compute_types": WHISPER_COMPUTE_TYPES,
            "secret_statuses": secret_statuses,
            "settings_error": error_message,
        },
        status_code=status_code,
    )


def _merge_form_into_env(form, current_env: dict[str, str]) -> dict[str, str]:
    merged = dict(current_env)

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
        ("V2V_LLM_MAX_TOKENS", "llm_max_tokens"),
        ("V2V_LLM_TEMPERATURE", "llm_temperature"),
        ("V2V_CHUNK_DURATION", "chunk_duration"),
        ("V2V_CHUNK_OVERLAP", "chunk_overlap"),
        ("V2V_MAX_UPLOAD_SIZE_MB", "max_upload_size_mb"),
    ]:
        value = str(form.get(form_key, "") or "").strip()
        if value:
            merged[env_key] = value

    for spec in ASR_ENGINES.values():
        value = str(form.get(spec.form_field, "") or "").strip()
        if value:
            merged[spec.env_var] = value

    for env_key, form_key in [
        ("V2V_GOOGLE_API_KEY", "google_api_key"),
        ("V2V_GROQ_API_KEY", "groq_api_key"),
    ]:
        value = str(form.get(form_key, "") or "").strip()
        if value:
            merged[env_key] = value

    return merged


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(
    request: Request,
    config_store: ConfigStore = Depends(get_config_store),
    settings: Settings = Depends(get_runtime_settings),
):
    env = config_store.read_env()
    return _render_settings_page(
        request=request,
        env=env,
        settings=settings,
        secret_statuses=config_store.secret_statuses(),
    )


@router.post("/api/settings")
async def update_settings(
    request: Request,
    config_store: ConfigStore = Depends(get_config_store),
):
    form = await request.form()
    current_env = config_store.read_env()
    candidate_env = _merge_form_into_env(form, current_env)

    try:
        validated_settings = settings_from_env(candidate_env)
        validated_settings.validate_vault_path()
    except (ValidationError, ValueError) as exc:
        return _render_settings_page(
            request=request,
            env=candidate_env,
            settings=request.app.state.settings,
            secret_statuses=config_store.secret_statuses(),
            error_message=format_validation_error(exc),
            status_code=400,
        )

    config_store.write_env(candidate_env)
    request.app.state.settings = validated_settings
    return RedirectResponse(url="/settings?saved=1", status_code=303)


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
    await repo.delete_topic(subject_id, unit_id)
    return await _render_units(request, repo, subject_id)
