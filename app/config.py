"""
Centralized configuration via Pydantic Settings.
All settings can be set via environment variables (V2V_ prefix) or .env file.

ASR_ENGINES and LLM_MODELS are the single sources of truth for model metadata.
Templates and routes read from them — no model IDs or option labels hardcoded elsewhere.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_path(s: str) -> Path:
    """Convert a Windows-style path to its WSL /mnt/X/ equivalent if needed.

    Handles both forward-slash (C:/...) and backslash (C:\\...) variants so
    that .env files written on Windows work transparently under WSL.
    """
    m = re.match(r'^([A-Za-z]):[\\\/](.*)', s)
    if m:
        drive = m.group(1).lower()
        rest = m.group(2).replace('\\', '/')
        return Path(f'/mnt/{drive}/{rest}')
    return Path(s)


# ── ASR Engine Registry ────────────────────────────────────────────────────


@dataclass(frozen=True)
class ASRModelSpec:
    id: str
    label: str


@dataclass(frozen=True)
class ASREngineSpec:
    provider: str  # key into ASR_ENGINES
    display_name: str
    models: Tuple[ASRModelSpec, ...]
    default_model: str  # must match one of models[].id
    env_var: str  # env var that stores the selected model
    form_field: str  # HTML form field name


ASR_ENGINES: dict[str, ASREngineSpec] = {
    "whisper": ASREngineSpec(
        provider="whisper",
        display_name="faster-whisper (local)",
        models=(
            ASRModelSpec("tiny", "tiny — fastest, least accurate"),
            ASRModelSpec("base", "base — recommended"),
            ASRModelSpec("small", "small"),
            ASRModelSpec("large", "large — most accurate"),
        ),
        default_model="base",
        env_var="V2V_WHISPER_MODEL_SIZE",
        form_field="whisper_model_size",
    ),
    "gemini": ASREngineSpec(
        provider="gemini",
        display_name="Google Gemini (AI Studio)",
        models=(
            ASRModelSpec("gemini-2.5-flash", "gemini-2.5-flash — recommended"),
            ASRModelSpec("gemini-3-flash-preview", "gemini-3-flash-preview"),
            ASRModelSpec(
                "gemini-3.1-pro-preview", "gemini-3.1-pro-preview — highest quality"
            ),
        ),
        default_model="gemini-2.5-flash",
        env_var="V2V_GEMINI_ASR_MODEL",
        form_field="gemini_asr_model",
    ),
    "cloud_stt": ASREngineSpec(
        provider="cloud_stt",
        display_name="Google Cloud STT (Vertex)",
        models=(
            ASRModelSpec("chirp_3", "Chirp 3 — latest AI, all languages"),
            ASRModelSpec("chirp_3_5", "Chirp 3.5 — enhanced accuracy"),
            ASRModelSpec("long", "Long — for very long audio"),
            ASRModelSpec("video", "Video — optimized for video audio"),
            ASRModelSpec("default", "Default — standard model"),
        ),
        default_model="chirp_3",
        env_var="V2V_CLOUD_STT_MODEL",
        form_field="cloud_stt_model",
    ),
}


# ── LLM Model Registry ─────────────────────────────────────────────────────


@dataclass(frozen=True)
class LLMModelSpec:
    id: str  # full "provider:model" string passed to LLMProvider
    label: str


LLM_MODELS: Tuple[LLMModelSpec, ...] = (
    LLMModelSpec("google:gemini-2.5-flash", "gemini-2.5-flash — recommended"),
    LLMModelSpec("google:gemini-3-flash-preview", "gemini-3-flash-preview"),
    LLMModelSpec(
        "google:gemini-3.1-pro-preview", "gemini-3.1-pro-preview — highest quality"
    ),
)


# ── Class Type Registry ─────────────────────────────────────────────────


@dataclass(frozen=True)
class ClassTypeSpec:
    id: str  # enum value
    label: str  # human-readable
    icon: str  # emoji


CLASS_TYPES: Tuple[ClassTypeSpec, ...] = (
    ClassTypeSpec("lecture", "Lecture", "📘"),
    ClassTypeSpec("lab", "Lab", "🧪"),
    ClassTypeSpec("practice", "Practice", "✏️"),
    ClassTypeSpec("demo", "Demo", "🎬"),
)


# ── Whisper hardware options ───────────────────────────────────────────────
# Not model choices — kept here so they're not magic strings in templates.

WHISPER_DEVICES: Tuple[Tuple[str, str], ...] = (
    ("cpu", "CPU"),
    ("cuda", "CUDA (GPU)"),
)

WHISPER_COMPUTE_TYPES: Tuple[Tuple[str, str], ...] = (
    ("int8", "int8 — recommended for CPU"),
    ("float16", "float16 — recommended for GPU"),
    ("float32", "float32 — full precision"),
)


# ── Application Settings ───────────────────────────────────────────────────


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="V2V_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── API Keys (BYOK) ────────────────────────────────────────────────────
    google_api_key: Optional[str] = None  # Gemini ASR + LLM (AI Studio)
    google_backend: str = "aistudio"  # "aistudio" | "vertex"
    google_project: Optional[str] = None  # GCP project (Vertex AI)
    google_location: str = "us"  # GCP region ("us" or "eu" for Chirp models)
    google_service_account_json: Optional[str] = None  # path to SA JSON
    groq_api_key: Optional[str] = None

    # ── ASR ───────────────────────────────────────────────────────────────
    asr_provider: str = next(iter(ASR_ENGINES))  # first registered engine
    whisper_model_size: str = ASR_ENGINES["whisper"].default_model
    whisper_device: str = WHISPER_DEVICES[0][0]
    whisper_compute_type: str = WHISPER_COMPUTE_TYPES[0][0]
    gemini_asr_model: str = ASR_ENGINES["gemini"].default_model
    cloud_stt_model: str = ASR_ENGINES["cloud_stt"].default_model

    # ── LLM ───────────────────────────────────────────────────────────────
    llm_model: str = LLM_MODELS[0].id
    llm_max_tokens: int = 8192
    llm_temperature: float = 0.3

    # ── Vault ─────────────────────────────────────────────────────────────
    obsidian_vault_path: Optional[Path] = None  # REQUIRED for saving notes

    @field_validator('obsidian_vault_path', mode='before')
    @classmethod
    def _normalize_vault_path(cls, v: object) -> object:
        if v is None or v == '':
            return None
        return normalize_path(str(v))

    # ── Audio processing ──────────────────────────────────────────────────
    chunk_duration: int = 1800  # seconds (30 min)
    chunk_overlap: int = 10  # seconds
    max_upload_size_mb: int = 500

    # ── App ───────────────────────────────────────────────────────────────
    language: str = "es"  # prompt language: "es" | "en"
    host: str = "127.0.0.1"
    port: int = 8000
    debug: bool = False
    db_path: Path = Path("voice2vault.db")

    def get_llm_provider_keys(self) -> dict:
        """Return provider-specific key config for the LLM wrapper."""
        config = {}
        if self.google_api_key or (
            self.google_backend == "vertex" and self.google_project
        ):
            config["google"] = {
                "backend": self.google_backend,
                "api_key": self.google_api_key,
                "project": self.google_project,
                "location": self.google_location,
                "service_account_json": self.google_service_account_json,
            }
        if self.groq_api_key:
            config["groq"] = {"api_key": self.groq_api_key}
        return config

    def validate_vault_path(self) -> Path:
        """Raise if vault path is not set or not writable."""
        if self.obsidian_vault_path is None:
            raise ValueError(
                "V2V_OBSIDIAN_VAULT_PATH is not set. "
                "Please configure it in your .env file."
            )
        path = self.obsidian_vault_path
        path.mkdir(parents=True, exist_ok=True)
        if not path.is_dir():
            raise ValueError(f"Vault path is not a directory: {path}")
        return path

    def reload(self) -> None:
        """Re-read .env and update all fields in-place."""
        fresh = Settings()
        for field_name in self.model_fields:
            object.__setattr__(self, field_name, getattr(fresh, field_name))


# Singleton — imported everywhere as `from app.config import settings`
settings = Settings()
