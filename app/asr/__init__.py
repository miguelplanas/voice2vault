from app.asr.base import ASRProvider
from app.asr.whisper_provider import WhisperProvider
from app.asr.gemini_provider import GeminiProvider

__all__ = ["ASRProvider", "WhisperProvider", "GeminiProvider"]


def get_asr_provider(provider_name: str, **kwargs) -> ASRProvider:
    """Factory: return the correct ASRProvider by name."""
    providers = {
        "whisper": WhisperProvider,
        "gemini": GeminiProvider,
    }
    cls = providers.get(provider_name)
    if cls is None:
        raise ValueError(
            f"Unknown ASR provider '{provider_name}'. "
            f"Choose from: {list(providers.keys())}"
        )
    return cls(**kwargs)
