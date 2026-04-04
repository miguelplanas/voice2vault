"""
Pydantic models for API request/response schemas and internal data structures.
"""

from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel


class ClassType(str, Enum):
    LECTURE = "lecture"
    LAB = "lab"
    PRACTICE = "practice"
    DEMO = "demo"


CLASS_TYPE_LABELS = {
    ClassType.LECTURE: "Lecture",
    ClassType.LAB: "Lab",
    ClassType.PRACTICE: "Practice",
    ClassType.DEMO: "Demo",
}

CLASS_TYPE_ICONS = {
    ClassType.LECTURE: "📘",
    ClassType.LAB: "🧪",
    ClassType.PRACTICE: "✏️",
    ClassType.DEMO: "🎬",
}


class JobStatus(str, Enum):
    QUEUED = "queued"
    INGESTING = "ingesting"
    TRANSCRIBING = "transcribing"
    GENERATING = "generating"
    SAVING = "saving"
    COMPLETED = "completed"
    FAILED = "failed"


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
    llm_model: Optional[str] = None
    error_message: Optional[str] = None
    verbatim_path: Optional[str] = None
    notes_path: Optional[str] = None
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
    llm_model: Optional[str] = None
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    google_api_key: Optional[str] = None
    language: Optional[str] = None
