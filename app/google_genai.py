"""
Shared Google GenAI client factory and retry logic.
Used by both Gemini ASR and LLM providers.
"""

import logging
import os
import re
import time
from typing import Callable, Optional, TypeVar

logger = logging.getLogger(__name__)

_RETRY_AFTER_RE = re.compile(r"retry in ([\d.]+)s", re.IGNORECASE)
_MAX_RETRIES = 4
_BASE_BACKOFF = 5  # seconds

T = TypeVar("T")


def _parse_retry_after(error_str: str) -> Optional[float]:
    """Extract 'retry in Xs' seconds from a Gemini 429 error message, if present."""
    m = _RETRY_AFTER_RE.search(error_str)
    return float(m.group(1)) if m else None


def make_client(
    backend: str,
    api_key: Optional[str] = None,
    project: Optional[str] = None,
    location: str = "us-central1",
    service_account_json: Optional[str] = None,
):
    """
    Create a Google GenAI client for the specified backend.

    Args:
        backend: "aistudio" (AI Studio) or "vertex" (Vertex AI)
        api_key: AI Studio API key (required for aistudio)
        project: GCP project ID (required for vertex)
        location: GCP region (default: us-central1)
        service_account_json: path to service account JSON (optional ADC override)

    Returns:
        A google.genai.Client instance
    """
    from google import genai

    if backend == "vertex":
        if not project:
            raise ValueError("V2V_GOOGLE_PROJECT is required for Vertex AI backend.")
        if service_account_json:
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = service_account_json
        return genai.Client(vertexai=True, project=project, location=location)
    else:
        if not api_key:
            raise ValueError("V2V_GOOGLE_API_KEY is required for AI Studio backend.")
        return genai.Client(api_key=api_key)


def with_retry(fn: Callable[[], T], label: str) -> T:
    """
    Call fn() up to _MAX_RETRIES times, backing off on transient API errors.
    Retryable: 429 / RESOURCE_EXHAUSTED (quota), 503 / UNAVAILABLE (overload).
    All other exceptions propagate immediately.
    """
    backoff = _BASE_BACKOFF
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            return fn()
        except Exception as exc:
            exc_str = str(exc)
            is_quota = "429" in exc_str or "RESOURCE_EXHAUSTED" in exc_str
            is_overload = "503" in exc_str or "UNAVAILABLE" in exc_str
            if not (is_quota or is_overload) or attempt == _MAX_RETRIES:
                raise
            # 503s need a longer initial wait — infrastructure overload, not quota
            base_wait = 30 if is_overload and not is_quota else backoff
            wait = min(_parse_retry_after(exc_str) or base_wait, 120)
            logger.warning(
                "%s: transient error (attempt %d/%d), retrying in %.0fs — %s",
                label,
                attempt,
                _MAX_RETRIES,
                wait,
                exc_str[:120],
            )
            time.sleep(wait)
            backoff = min(backoff * 2, 90)
