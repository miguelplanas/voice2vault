"""
Google Gemini ASR provider.
Uses Gemini's native audio understanding — no local model needed.

Requires: pip install google-genai
"""

import logging
import re
import threading
import time
from typing import Optional

from app.google_genai import with_retry

logger = logging.getLogger(__name__)

_sem = threading.Semaphore(1)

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
        with _sem:
            logger.info("Uploading audio to Gemini (%s): %s", self.model, audio_path)
            audio_file = with_retry(
                lambda: self._client.files.upload(file=audio_path),
                label=f"Gemini upload ({audio_path})",
            )

            _FILE_PROCESS_TIMEOUT = 120
            deadline = time.monotonic() + _FILE_PROCESS_TIMEOUT
            while audio_file.state.name == "PROCESSING":
                if time.monotonic() > deadline:
                    raise RuntimeError(
                        "Gemini file processing timed out after 120 s. [UNAVAILABLE]"
                    )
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
                    config={
                        "max_output_tokens": 8192,
                        "temperature": 0.0,
                        "top_p": 0.1,
                    },
                ),
                label=f"Gemini generate_content ({self.model})",
            )
        text = getattr(response, "text", None)
        if text is None:
            candidates = getattr(response, "candidates", None) or []
            if not candidates:
                # Empty response body — model was still degraded despite 200
                raise RuntimeError(
                    "Gemini returned an empty response (no candidates). "
                    "This is a transient overload issue. [UNAVAILABLE]"
                )
            finish_reason = str(getattr(candidates[0], "finish_reason", "UNKNOWN"))
            safety = getattr(candidates[0], "safety_ratings", [])
            logger.warning(
                "Gemini no-text response: finish_reason=%s safety=%s",
                finish_reason,
                safety,
            )
            if "SAFETY" in finish_reason:
                raise RuntimeError(
                    f"Gemini refused to transcribe this audio chunk "
                    f"(finish_reason={finish_reason})."
                )
            if "RECITATION" in finish_reason:
                # Gemini falsely flagged the audio as reproducing memorised text.
                # Retrying with a small temperature breaks the tie.
                raise RuntimeError(
                    f"Gemini flagged chunk as recitation — will retry. [UNAVAILABLE]"
                )
            # MAX_TOKENS, OTHER, or unknown — treat as transient
            raise RuntimeError(
                f"Gemini returned no text (finish_reason={finish_reason}). [UNAVAILABLE]"
            )
        text = text.strip()
        if not text:
            raise RuntimeError(
                "Gemini returned an empty transcription for this audio chunk."
            )
        original_len = len(text)
        text = _collapse_repetitions(text)
        if len(text) < max(200, int(original_len * 0.3)):
            # Heavy collapse means the model was stuck in a decoding loop —
            # the remaining text is almost certainly incomplete. Let the
            # per-chunk retry loop try again.
            raise RuntimeError(
                "Gemini output was dominated by repeated phrases "
                f"(collapsed {original_len}→{len(text)} chars). [UNAVAILABLE]"
            )
        return text

    def supports_streaming(self) -> bool:
        return False


_WORD_RE = re.compile(r"\S+")


def _collapse_repetitions(text: str) -> str:
    """Collapse consecutive repetitions of the same n-gram (>3 times in a row).

    Gemini sometimes falls into a decoding loop and emits the same short
    phrase hundreds of times back-to-back. We scan the token stream and, for
    window sizes 1..20, detect >3 consecutive identical windows and keep
    only one copy.
    """
    tokens = _WORD_RE.findall(text)
    if len(tokens) < 12:
        return text

    out: list[str] = []
    i = 0
    n = len(tokens)
    while i < n:
        collapsed = False
        max_window = min(20, (n - i) // 4)
        # Prefer the shortest repeating period — a longer window would contain
        # multiple copies of the same sub-phrase and "collapse" to something
        # still duplicated.
        for w in range(1, max_window + 1):
            window = tokens[i : i + w]
            reps = 1
            j = i + w
            while j + w <= n and tokens[j : j + w] == window:
                reps += 1
                j += w
            if reps > 3:
                out.extend(window)
                i = j
                collapsed = True
                break
        if not collapsed:
            out.append(tokens[i])
            i += 1

    # Token-level join loses original whitespace/newlines, but that's an
    # acceptable trade-off: the raw transcript is intended to be plain prose.
    return " ".join(out)
