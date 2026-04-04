"""
ASRProvider Protocol — all ASR backends must implement this interface.
"""

from typing import Protocol, runtime_checkable


@runtime_checkable
class ASRProvider(Protocol):
    """Interface for speech-to-text backends."""

    def transcribe(self, audio_path: str, language: str = "auto") -> str:
        """
        Transcribe an audio file to plain text.

        Args:
            audio_path: Absolute path to the audio file.
            language: BCP-47 language code ("es", "en") or "auto" for detection.

        Returns:
            Plain text transcription.
        """
        ...

    def supports_streaming(self) -> bool:
        """Return True if this provider supports chunk streaming."""
        ...
