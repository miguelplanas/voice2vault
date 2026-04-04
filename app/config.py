"""
Centralized configuration via Pydantic Settings.
All settings can be set via environment variables (V2V_ prefix) or .env file.
"""

from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="V2V_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── API Keys (BYOK) ────────────────────────────────────────────────────
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    google_api_key: Optional[str] = None          # Gemini ASR + LLM (AI Studio)
    groq_api_key: Optional[str] = None
    openrouter_api_key: Optional[str] = None
    mistral_api_key: Optional[str] = None

    # ── ASR ───────────────────────────────────────────────────────────────
    asr_provider: str = "whisper"           # "whisper" | "gemini"
    whisper_model_size: str = "base"        # tiny | base | small | medium | large-v3
    whisper_device: str = "cpu"             # cpu | cuda
    whisper_compute_type: str = "int8"      # int8 | float16 | float32

    # ── LLM ───────────────────────────────────────────────────────────────
    llm_model: str = "openai:gpt-4o-mini"  # provider:model format
    llm_max_tokens: int = 8192
    llm_temperature: float = 0.3

    # ── Vault ─────────────────────────────────────────────────────────────
    obsidian_vault_path: Optional[Path] = None  # REQUIRED for saving notes

    # ── Audio processing ──────────────────────────────────────────────────
    chunk_duration: int = 1800              # seconds (30 min)
    chunk_overlap: int = 10                 # seconds
    max_upload_size_mb: int = 500

    # ── App ───────────────────────────────────────────────────────────────
    language: str = "es"                    # prompt language: "es" | "en"
    host: str = "127.0.0.1"
    port: int = 8000
    debug: bool = False
    db_path: Path = Path("voice2vault.db")

    def get_llm_provider_keys(self) -> dict:
        """Return provider-specific key config for the LLM wrapper."""
        config = {}
        if self.openai_api_key:
            config["openai"] = {"api_key": self.openai_api_key}
        if self.anthropic_api_key:
            config["anthropic"] = {"api_key": self.anthropic_api_key}
        if self.google_api_key:
            config["google"] = {"api_key": self.google_api_key}
        if self.groq_api_key:
            config["groq"] = {"api_key": self.groq_api_key}
        if self.openrouter_api_key:
            config["openrouter"] = {"api_key": self.openrouter_api_key}
        if self.mistral_api_key:
            config["mistral"] = {"api_key": self.mistral_api_key}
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


# Singleton — imported everywhere as `from app.config import settings`
settings = Settings()
