"""
Audio processing utilities: duration detection and chunking via ffmpeg.
Adapted from the original audio_processor.py — now uses context managers
for safe temp file cleanup instead of fragile __del__.
"""

import json
import logging
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Generator, List

logger = logging.getLogger(__name__)

SUPPORTED_FORMATS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".wma", ".opus"}


@dataclass
class AudioSegment:
    """A single chunk of audio to be transcribed."""

    path: str
    start_time: int  # seconds from original file start
    duration: int  # seconds

    @property
    def end_time(self) -> int:
        return self.start_time + self.duration


class AudioProcessor:
    """Process audio files: validate, probe metadata, chunk into segments."""

    def __init__(self):
        self._check_dependencies()

    @staticmethod
    def _check_dependencies():
        for tool in ("ffmpeg", "ffprobe"):
            if not shutil.which(tool):
                raise RuntimeError(
                    f"{tool} not found. Install it:\n"
                    "  Ubuntu/Debian: sudo apt-get install ffmpeg\n"
                    "  macOS:         brew install ffmpeg\n"
                    "  Windows:       choco install ffmpeg"
                )

    @staticmethod
    def validate_format(file_path: str) -> None:
        """Raise ValueError if the file extension is not supported."""
        suffix = Path(file_path).suffix.lower()
        if suffix not in SUPPORTED_FORMATS:
            raise ValueError(
                f"Unsupported audio format '{suffix}'. "
                f"Supported: {sorted(SUPPORTED_FORMATS)}"
            )

    def get_duration(self, audio_path: str) -> int:
        """Return duration in seconds using ffprobe."""
        cmd = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            audio_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return int(float(result.stdout.strip()))

    def get_metadata(self, audio_path: str) -> dict:
        """Return full ffprobe metadata as a dict."""
        cmd = [
            "ffprobe",
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            audio_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return json.loads(result.stdout)

    @contextmanager
    def chunked(
        self,
        audio_path: str,
        chunk_duration: int = 1800,
        overlap: int = 10,
    ) -> Generator[List[AudioSegment], None, None]:
        """
        Context manager that yields a list of AudioSegment objects.
        Temporary chunk files are automatically cleaned up on exit.

        Usage:
            with processor.chunked("lecture.mp3") as segments:
                for seg in segments:
                    text = asr.transcribe(seg.path)
        """
        tmp_dir = tempfile.mkdtemp(prefix="voice2vault_")
        try:
            segments = self._split(audio_path, tmp_dir, chunk_duration, overlap)
            yield segments
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            logger.debug("Cleaned up temp dir: %s", tmp_dir)

    def _split(
        self,
        audio_path: str,
        tmp_dir: str,
        chunk_duration: int,
        overlap: int,
    ) -> List[AudioSegment]:
        total = self.get_duration(audio_path)
        segments: List[AudioSegment] = []
        start = 0
        idx = 0

        while start < total:
            end = min(start + chunk_duration, total)
            actual = end - start
            chunk_path = str(Path(tmp_dir) / f"chunk_{idx:03d}.mp3")

            self._extract(audio_path, chunk_path, start, actual)
            segments.append(
                AudioSegment(path=chunk_path, start_time=start, duration=actual)
            )

            if end >= total:
                break
            start = end - overlap
            idx += 1

        logger.info("Split '%s' into %d segment(s).", audio_path, len(segments))
        return segments

    @staticmethod
    def _extract(input_path: str, output_path: str, start: int, duration: int) -> None:
        """Extract a chunk with ffmpeg, resampled to 16kHz mono."""
        import os

        if not os.path.exists(input_path):
            raise RuntimeError(f"Audio file not found: {input_path}")

        file_size = os.path.getsize(input_path)
        if file_size == 0:
            raise RuntimeError(f"Audio file is empty: {input_path}")

        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            str(start),
            "-i",
            input_path,
            "-t",
            str(duration),
            "-c:a",
            "libmp3lame",
            "-q:a",
            "2",
            "-ar",
            "16000",
            "-ac",
            "1",
            output_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(
                f"ffmpeg error (exit {result.returncode}) for {input_path} "
                f"(size={file_size}):\n{result.stderr[-1000:]}"
            )

    @staticmethod
    def format_duration(seconds: int) -> str:
        """Return HH:MM:SS string."""
        h = seconds // 3600
        m = (seconds % 3600) // 60
        s = seconds % 60
        return f"{h:02d}:{m:02d}:{s:02d}"
