"""
Centralized configuration via Pydantic Settings.
All settings can be set via environment variables (V2V_ prefix) or .env file.

ASR_ENGINES and LLM_MODELS are the single sources of truth for model metadata.
Templates and routes read from them — no model IDs or option labels hardcoded elsewhere.
"""

import ipaddress
import os
import re
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Tuple

from pydantic import ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PREFIX = "V2V_"
ENV_FILE = Path(".env")
SECRET_ENV_KEYS = frozenset(
    {
        "V2V_GOOGLE_API_KEY",
        "V2V_GROQ_API_KEY",
    }
)


def normalize_path(s: str) -> Path:
    """Convert a Windows-style path to its WSL /mnt/X/ equivalent if needed."""
    m = re.match(r"^([A-Za-z]):[\\\\/](.*)", s)
    if m:
        drive = m.group(1).lower()
        rest = m.group(2).replace("\\", "/")
        return Path(f"/mnt/{drive}/{rest}")
    return Path(s)


@dataclass(frozen=True)
class ASRModelSpec:
    id: str
    label: str


@dataclass(frozen=True)
class ASREngineSpec:
    provider: str
    display_name: str
    models: Tuple[ASRModelSpec, ...]
    default_model: str
    env_var: str
    form_field: str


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
            ASRModelSpec(
                "gemini-3-flash-preview", "gemini-3-flash-preview — recommended"
            ),
            ASRModelSpec("gemini-2.5-flash", "gemini-2.5-flash"),
            ASRModelSpec(
                "gemini-3.1-pro-preview", "gemini-3.1-pro-preview — highest quality"
            ),
            ASRModelSpec("gemini-3.1-flash-lite-preview", "gemini-3.1-flash-lite-preview"),
        ),
        default_model="gemini-3-flash-preview",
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


@dataclass(frozen=True)
class LLMModelSpec:
    id: str
    label: str


LLM_MODELS: Tuple[LLMModelSpec, ...] = (
    LLMModelSpec(
        "google:gemini-3-flash-preview", "gemini-3-flash-preview — recommended"
    ),
    LLMModelSpec("google:gemini-2.5-flash", "gemini-2.5-flash"),
    LLMModelSpec(
        "google:gemini-3.1-pro-preview", "gemini-3.1-pro-preview — highest quality"
    ),
    LLMModelSpec("google:gemini-3.1-flash-lite-preview", "gemini-3.1-flash-lite-preview"),
    LLMModelSpec("google:gemma-4-31b-it", "gemma-4-31b-it — open model, 256K ctx"),
    LLMModelSpec("google:gemma-4-26b-a4b-it", "gemma-4-26b-a4b-it — open model, MoE"),
)


@dataclass(frozen=True)
class ClassTypeSpec:
    id: str
    label: str
    icon: str


CLASS_TYPES: Tuple[ClassTypeSpec, ...] = (
    ClassTypeSpec("Clase", "Clase", "📘"),
    ClassTypeSpec("Práctica", "Práctica", "🧪"),
)


WHISPER_DEVICES: Tuple[Tuple[str, str], ...] = (
    ("cpu", "CPU"),
    ("cuda", "CUDA (GPU)"),
)

WHISPER_COMPUTE_TYPES: Tuple[Tuple[str, str], ...] = (
    ("int8", "int8 — recommended for CPU"),
    ("float16", "float16 — recommended for GPU"),
    ("float32", "float32 — full precision"),
)

SUPPORTED_LLM_PROVIDERS = frozenset({"google", "groq", "ollama", "lmstudio", "vllm"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    google_api_key: Optional[str] = None
    google_backend: str = "aistudio"
    google_project: Optional[str] = None
    google_location: str = "us"
    google_service_account_json: Optional[str] = None
    groq_api_key: Optional[str] = None

    asr_provider: str = next(iter(ASR_ENGINES))
    whisper_model_size: str = ASR_ENGINES["whisper"].default_model
    whisper_device: str = WHISPER_DEVICES[0][0]
    whisper_compute_type: str = WHISPER_COMPUTE_TYPES[0][0]
    gemini_asr_model: str = ASR_ENGINES["gemini"].default_model
    cloud_stt_model: str = ASR_ENGINES["cloud_stt"].default_model

    llm_model: str = LLM_MODELS[0].id
    llm_max_tokens: int = 65536
    llm_temperature: float = 0.3

    obsidian_vault_path: Optional[Path] = None

    chunk_duration: int = 1800
    chunk_overlap: int = 10
    max_upload_size_mb: int = 500

    language: str = "es"
    host: str = "127.0.0.1"
    port: int = 8000
    debug: bool = False
    db_path: Path = Path("voice2vault.db")

    @field_validator("obsidian_vault_path", mode="before")
    @classmethod
    def _normalize_vault_path(cls, value: object) -> object:
        if value is None or value == "":
            return None
        return normalize_path(str(value))

    @field_validator("asr_provider")
    @classmethod
    def _validate_asr_provider(cls, value: str) -> str:
        if value not in ASR_ENGINES:
            raise ValueError(f"Unsupported ASR provider: {value}")
        return value

    @field_validator("google_backend")
    @classmethod
    def _validate_google_backend(cls, value: str) -> str:
        if value not in {"aistudio", "vertex"}:
            raise ValueError("google_backend must be 'aistudio' or 'vertex'")
        return value

    @field_validator("language")
    @classmethod
    def _validate_language(cls, value: str) -> str:
        if value not in {"es", "en"}:
            raise ValueError("language must be 'es' or 'en'")
        return value

    @field_validator("host")
    @classmethod
    def _validate_host(cls, value: str) -> str:
        if not value:
            raise ValueError("host cannot be blank")
        return value

    @model_validator(mode="after")
    def _validate_configuration(self) -> "Settings":
        if self.whisper_model_size not in {m.id for m in ASR_ENGINES["whisper"].models}:
            raise ValueError(f"Unsupported whisper model: {self.whisper_model_size}")
        if self.gemini_asr_model not in {m.id for m in ASR_ENGINES["gemini"].models}:
            raise ValueError(f"Unsupported Gemini ASR model: {self.gemini_asr_model}")
        if self.cloud_stt_model not in {m.id for m in ASR_ENGINES["cloud_stt"].models}:
            raise ValueError(f"Unsupported Cloud STT model: {self.cloud_stt_model}")
        if self.whisper_device not in {value for value, _ in WHISPER_DEVICES}:
            raise ValueError(f"Unsupported whisper device: {self.whisper_device}")
        if self.whisper_compute_type not in {
            value for value, _ in WHISPER_COMPUTE_TYPES
        }:
            raise ValueError(
                f"Unsupported whisper compute type: {self.whisper_compute_type}"
            )
        if not self._is_supported_llm_model():
            raise ValueError(
                f"Unsupported llm_model: {self.llm_model}. "
                "Expected a registered model or provider:model for a supported provider."
            )
        if self.max_upload_size_mb <= 0:
            raise ValueError("max_upload_size_mb must be greater than 0")
        if self.chunk_duration <= 0:
            raise ValueError("chunk_duration must be greater than 0")
        if self.chunk_overlap < 0:
            raise ValueError("chunk_overlap cannot be negative")
        if self.chunk_overlap >= self.chunk_duration:
            raise ValueError("chunk_overlap must be smaller than chunk_duration")
        if self.llm_max_tokens <= 0:
            raise ValueError("llm_max_tokens must be greater than 0")
        if not 0 <= self.llm_temperature <= 2:
            raise ValueError("llm_temperature must be between 0 and 2")
        return self

    def get_llm_provider_keys(self) -> dict[str, dict[str, Optional[str]]]:
        config: dict[str, dict[str, Optional[str]]] = {}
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
        if self.obsidian_vault_path is None:
            raise ValueError(
                "V2V_OBSIDIAN_VAULT_PATH is not set. Please configure it in your .env file."
            )
        path = self.obsidian_vault_path
        if not path.is_absolute():
            raise ValueError(f"Vault path must be absolute: {path}")
        path.mkdir(parents=True, exist_ok=True)
        if not path.is_dir():
            raise ValueError(f"Vault path is not a directory: {path}")
        return path

    def copy_for_job(self) -> "Settings":
        return self.model_copy(deep=True)

    def selected_asr_model(self) -> str:
        if self.asr_provider == "whisper":
            return self.whisper_model_size
        if self.asr_provider == "gemini":
            return self.gemini_asr_model
        if self.asr_provider == "cloud_stt":
            return self.cloud_stt_model
        raise ValueError(f"Unknown ASR provider: {self.asr_provider}")

    def is_loopback_host(self) -> bool:
        if self.host in {"127.0.0.1", "localhost", "::1"}:
            return True
        try:
            return ipaddress.ip_address(self.host).is_loopback
        except ValueError:
            return False

    def _is_supported_llm_model(self) -> bool:
        if self.llm_model in {model.id for model in LLM_MODELS}:
            return True
        if ":" not in self.llm_model:
            return False
        provider, model_name = self.llm_model.split(":", 1)
        return provider in SUPPORTED_LLM_PROVIDERS and bool(model_name.strip())


def env_key_to_field_name(env_key: str) -> str:
    if not env_key.startswith(ENV_PREFIX):
        return env_key.lower()
    return env_key[len(ENV_PREFIX) :].lower()


def settings_from_env(env_map: Mapping[str, str]) -> Settings:
    data: dict[str, Any] = {}
    for key, value in env_map.items():
        if key.startswith(ENV_PREFIX) and value.strip():
            data[env_key_to_field_name(key)] = value
    return Settings.model_validate(data)


def load_settings(env_file: Path = ENV_FILE) -> Settings:
    return Settings(_env_file=env_file)


class ConfigStore:
    """Atomic .env persistence that preserves unknown lines and comments."""

    _line_re = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$")

    def __init__(self, env_file: Path = ENV_FILE):
        self.env_file = env_file

    def read_env(self) -> dict[str, str]:
        env: dict[str, str] = {}
        for line in self._read_lines():
            match = self._line_re.match(line)
            if match:
                env[match.group(1)] = self._strip_inline_comment(match.group(2))
        return env

    @staticmethod
    def _strip_inline_comment(value: str) -> str:
        """Strip inline comments from a raw .env value, matching dotenv behaviour."""
        v = value.strip()
        if v and v[0] in ('"', "'"):
            # Quoted value: remove surrounding quotes; no comment stripping inside
            q = v[0]
            end = v.rfind(q)
            return v[1:end] if end > 0 else v[1:]
        # Unquoted: strip trailing inline comment (whitespace + #)
        idx = v.find(" #")
        return v[:idx].rstrip() if idx >= 0 else v

    def load_settings(self) -> Settings:
        return load_settings(self.env_file)

    def secret_statuses(self) -> dict[str, bool]:
        env = self.read_env()
        return {key: bool(env.get(key, "").strip()) for key in SECRET_ENV_KEYS}

    def write_env(self, updates: Mapping[str, str]) -> None:
        original_lines = self._read_lines()
        rendered = original_lines[:]
        seen: set[str] = set()

        for idx, line in enumerate(original_lines):
            match = self._line_re.match(line)
            if not match:
                continue
            key = match.group(1)
            if key in updates:
                rendered[idx] = f"{key}={updates[key]}"
                seen.add(key)

        missing = [key for key in updates if key not in seen]
        if rendered and rendered[-1].strip():
            rendered.append("")
        rendered.extend(f"{key}={updates[key]}" for key in missing)

        payload = "\n".join(rendered).rstrip() + "\n"
        self._atomic_write(payload)

    def _read_lines(self) -> list[str]:
        if not self.env_file.exists():
            return []
        return self.env_file.read_text(encoding="utf-8").splitlines()

    def _atomic_write(self, payload: str) -> None:
        self.env_file.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(
            dir=str(self.env_file.parent),
            prefix=f".{self.env_file.name}.",
            text=True,
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.replace(tmp_path, self.env_file)
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)


def format_validation_error(exc: ValidationError | ValueError) -> str:
    if isinstance(exc, ValidationError):
        parts = []
        for error in exc.errors():
            location = ".".join(str(part) for part in error.get("loc", []))
            parts.append(f"{location or 'settings'}: {error.get('msg')}")
        return "; ".join(parts)
    return str(exc)


settings = load_settings()
