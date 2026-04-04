"""
Upload handling: save incoming files to a temp location, validate them.
"""

import logging
import shutil
import tempfile
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from app.ingest.audio_processor import SUPPORTED_FORMATS

logger = logging.getLogger(__name__)

UPLOAD_DIR = Path(tempfile.gettempdir()) / "voice2vault_uploads"


class FileHandler:
    """Save and validate uploaded audio files."""

    def __init__(self, max_size_mb: int = 500):
        self.max_size_bytes = max_size_mb * 1024 * 1024
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    def validate_extension(self, filename: str) -> None:
        suffix = Path(filename).suffix.lower()
        if suffix not in SUPPORTED_FORMATS:
            raise ValueError(
                f"Unsupported file type '{suffix}'. "
                f"Supported: {sorted(SUPPORTED_FORMATS)}"
            )

    async def save_upload(self, file) -> Path:
        """
        Save a FastAPI UploadFile to disk.
        Returns the path to the saved file.
        """
        self.validate_extension(file.filename)

        unique_name = f"{uuid.uuid4()}{Path(file.filename).suffix.lower()}"
        dest = UPLOAD_DIR / unique_name

        total = 0
        with open(dest, "wb") as out:
            while chunk := await file.read(1024 * 1024):  # 1MB chunks
                total += len(chunk)
                if total > self.max_size_bytes:
                    dest.unlink(missing_ok=True)
                    raise ValueError(
                        f"File exceeds maximum upload size "
                        f"({self.max_size_bytes // (1024*1024)} MB)."
                    )
                out.write(chunk)

        logger.info("Saved upload: %s (%d bytes)", dest, total)
        return dest

    @staticmethod
    def cleanup(path: Path) -> None:
        """Delete a saved upload file."""
        try:
            path.unlink(missing_ok=True)
        except Exception as e:
            logger.warning("Could not delete upload %s: %s", path, e)
