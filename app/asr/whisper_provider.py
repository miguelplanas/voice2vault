"""
faster-whisper ASR provider.
Runs locally on CPU or CUDA — no API key required.

Install: pip install faster-whisper
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


class WhisperProvider:
    """
    Local ASR using faster-whisper (CTranslate2 backend).
    4× faster than openai-whisper, runs on CPU.
    """

    def __init__(
        self,
        model_size: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
    ):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model = None  # Lazy-loaded on first use

    def _load_model(self):
        if self._model is not None:
            return
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise RuntimeError(
                "faster-whisper is not installed. "
                "Run: pip install faster-whisper"
            )
        logger.info(
            "Loading Whisper model '%s' on %s (%s)",
            self.model_size, self.device, self.compute_type,
        )
        self._model = WhisperModel(
            self.model_size,
            device=self.device,
            compute_type=self.compute_type,
        )
        logger.info("Whisper model loaded.")

    def transcribe(self, audio_path: str, language: Optional[str] = "auto") -> str:
        """Transcribe audio file. Returns plain text."""
        self._load_model()

        lang = None if language == "auto" else language
        segments, info = self._model.transcribe(
            audio_path,
            language=lang,
            beam_size=5,
            vad_filter=True,           # Skip silence
            vad_parameters={"min_silence_duration_ms": 500},
        )
        logger.info(
            "Detected language: %s (prob=%.2f)",
            info.language, info.language_probability,
        )

        return " ".join(seg.text.strip() for seg in segments)

    def supports_streaming(self) -> bool:
        return True
