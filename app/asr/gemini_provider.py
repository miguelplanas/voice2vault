"""
Google Gemini ASR provider.
Uses Gemini's native audio understanding — no local model needed.

Requires: pip install google-genai
"""

import logging
import time
from typing import Optional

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

    def __init__(self, api_key: str, model: str = "gemini-2.0-flash"):
        self.api_key = api_key
        self.model = model
        self._client = None

    def _get_client(self):
        if self._client is not None:
            return self._client
        try:
            from google import genai
        except ImportError:
            raise RuntimeError(
                "google-genai is not installed. "
                "Run: pip install google-genai"
            )
        self._client = genai.Client(api_key=self.api_key)
        return self._client

    def transcribe(self, audio_path: str, language: Optional[str] = "auto") -> str:
        """Upload audio to Gemini and return verbatim transcription."""
        client = self._get_client()

        logger.info("Uploading audio to Gemini: %s", audio_path)
        audio_file = client.files.upload(file=audio_path)

        # Wait for Gemini to process the file
        while audio_file.state.name == "PROCESSING":
            time.sleep(2)
            audio_file = client.files.get(name=audio_file.name)

        if audio_file.state.name == "FAILED":
            raise RuntimeError("Gemini audio processing failed.")

        prompt = VERBATIM_PROMPT
        if language and language != "auto":
            prompt += f"\nLanguage: {language}"

        response = client.models.generate_content(
            model=self.model,
            contents=[audio_file, prompt],
            config={"max_output_tokens": 8192},
        )
        return response.text

    def supports_streaming(self) -> bool:
        return False
