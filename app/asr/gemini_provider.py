"""
Google Gemini ASR provider.
Uses Gemini's native audio understanding — no local model needed.

Requires: pip install google-genai
"""

import logging
import time
from typing import Optional

from app.google_genai import with_retry

logger = logging.getLogger(__name__)

VERBATIM_PROMPT = """Transcribe this recording EXACTLY word for word.

Requirements:
- Include EVERY spoken word (including filler words)
- Include false starts and self-corrections
- Add punctuation ONLY where the speaker makes natural pauses
- Do NOT clean up, summarize, or restructure anything
- Do NOT add timestamps
- Return only the transcription text"""


class GeminiProvider:
    """Cloud ASR via Google Gemini audio understanding."""

    def __init__(self, client, model: str):
        self._client = client
        self.model = model

    def transcribe(self, audio_path: str, language: Optional[str] = "auto") -> str:
        """Upload audio to Gemini and return verbatim transcription."""
        logger.info("Uploading audio to Gemini (%s): %s", self.model, audio_path)

        audio_file = with_retry(
            lambda: self._client.files.upload(file=audio_path),
            label=f"Gemini upload ({audio_path})",
        )

        while audio_file.state.name == "PROCESSING":
            time.sleep(2)
            audio_file = self._client.files.get(name=audio_file.name)

        if audio_file.state.name == "FAILED":
            raise RuntimeError("Gemini audio processing failed.")

        prompt = VERBATIM_PROMPT
        if language and language != "auto":
            prompt += f"\nLanguage: {language}"

        logger.info("Requesting transcription from %s", self.model)
        response = with_retry(
            lambda: self._client.models.generate_content(
                model=self.model,
                contents=[audio_file, prompt],
                config={"max_output_tokens": 8192},
            ),
            label=f"Gemini generate_content ({self.model})",
        )
        return response.text

    def supports_streaming(self) -> bool:
        return False
