"""
Pydantic models for API request/response schemas and internal data structures.
"""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel

from app.config import CLASS_TYPES, ClassTypeSpec


def _create_class_type_enum():
    """Create ClassType enum from config registry."""
    members = {ct.id: ct.id for ct in CLASS_TYPES}
    return Enum("ClassType", members, type=str)


ClassType = _create_class_type_enum()


CLASS_TYPE_LABELS = {ClassType(ct.id): ct.label for ct in CLASS_TYPES}
CLASS_TYPE_ICONS = {ClassType(ct.id): ct.icon for ct in CLASS_TYPES}
LEGACY_CLASS_TYPE_ALIASES = {
    "lecture": "Clase",
    "demo": "Clase",
    "lab": "Práctica",
    "practice": "Práctica",
}


def parse_class_type(value: str | ClassType | None) -> Optional[ClassType]:
    if value is None or value == "":
        return None
    if isinstance(value, ClassType):
        return value
    normalized = LEGACY_CLASS_TYPE_ALIASES.get(str(value), str(value))
    return ClassType(normalized)


def get_class_type_label(id: str) -> str:
    parsed = parse_class_type(id)
    if parsed is not None:
        return CLASS_TYPE_LABELS[parsed]
    return str(id).capitalize()


def get_class_type_icon(id: str) -> str:
    parsed = parse_class_type(id)
    if parsed is not None:
        return CLASS_TYPE_ICONS[parsed]
    return ""


class ChunkStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ChunkSchema(BaseModel):
    job_id: str
    idx: int
    start_time: int
    duration: int
    status: ChunkStatus
    text: Optional[str] = None
    attempts: int = 0
    error: Optional[str] = None


class JobStatus(str, Enum):
    QUEUED = "queued"
    INGESTING = "ingesting"
    TRANSCRIBING = "transcribing"
    GENERATING = "generating"
    SAVING = "saving"
    COMPLETED = "completed"
    FAILED = "failed"
    PAUSED = "paused"
    CANCELLED = "cancelled"


# ── Request schemas ────────────────────────────────────────────────────────


class TranscribeRequest(BaseModel):
    subject_id: int
    topic_id: int
    class_type: ClassType
    class_number: int


# ── Response schemas ───────────────────────────────────────────────────────


class JobResponse(BaseModel):
    id: str
    status: JobStatus
    subject_name: Optional[str] = None
    topic_number: Optional[int] = None
    topic_name: Optional[str] = None
    class_type: Optional[ClassType] = None
    class_number: Optional[int] = None
    audio_filename: Optional[str] = None
    audio_duration_seconds: Optional[int] = None
    asr_provider: Optional[str] = None
    asr_model: Optional[str] = None
    llm_model: Optional[str] = None
    error_message: Optional[str] = None
    progress_detail: Optional[str] = None
    verbatim_path: Optional[str] = None
    notes_path: Optional[str] = None
    upload_path: Optional[str] = None
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class SubjectSchema(BaseModel):
    id: int
    name: str
    slug: str


class TopicSchema(BaseModel):
    id: int
    subject_id: int
    number: int
    name: Optional[str] = None


class SettingsUpdate(BaseModel):
    obsidian_vault_path: Optional[str] = None
    asr_provider: Optional[str] = None
    whisper_model_size: Optional[str] = None
    gemini_asr_model: Optional[str] = None
    llm_model: Optional[str] = None
    google_api_key: Optional[str] = None
    groq_api_key: Optional[str] = None
    language: Optional[str] = None
