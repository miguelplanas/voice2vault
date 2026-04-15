"""
Google Cloud STT (Speech-to-Text) provider.
Uses Google's Cloud Speech-to-Text API v2 with Chirp models.

Requires: pip install google-cloud-speech
Note: Chirp models require 'us' or 'eu' region (not global/us-central1).
"""

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)


class CloudSTTProvider:
    """Cloud ASR via Google Cloud Speech-to-Text (Chirp models)."""

    def __init__(
        self,
        project: str,
        location: str = "us",
        model: str = "chirp_3",
        service_account_json: Optional[str] = None,
    ):
        self.project = project
        self.location = location
        self.model = model
        self._client = None

        if service_account_json:
            import tempfile

            if service_account_json.strip().startswith("{"):
                with tempfile.NamedTemporaryFile(
                    mode="w", suffix=".json", delete=False
                ) as f:
                    f.write(service_account_json)
                    tmp_path = f.name
                os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = tmp_path
            else:
                os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = service_account_json

    def _get_client(self):
        if self._client is None:
            from google.cloud.speech_v2 import SpeechClient
            from google.api_core.client_options import ClientOptions

            region = (
                "us"
                if self.location in ("us", "us-central1", "global")
                else self.location
            )
            if region in ("us-central1", "global"):
                region = "us"

            endpoint = f"{region}-speech.googleapis.com"
            client_options = ClientOptions(api_endpoint=endpoint)
            self._client = SpeechClient(client_options=client_options)

        return self._client

    def transcribe(self, audio_path: str, language: Optional[str] = "es") -> str:
        """Transcribe audio file using Cloud STT."""
        client = self._get_client()

        with open(audio_path, "rb") as f:
            audio_content = f.read()

        mapping = {
            "chirp_3": "chirp_3",
            "chirp_3_5": "chirp_3_5",
            "long": "long",
            "video": "video",
            "default": "default",
        }
        model = mapping.get(self.model, "chirp_3")

        lang_code = "es-ES" if language == "es" else "en-US"
        if language == "auto":
            lang_code = "es-ES"

        config = {
            "auto_decoding_config": {},
            "language_codes": [lang_code],
            "model": model,
        }

        region = (
            "us" if self.location in ("us", "us-central1", "global") else self.location
        )

        logger.info(
            "Cloud STT transcribing with model=%s, lang=%s, region=%s",
            model,
            lang_code,
            region,
        )

        response = client.recognize(
            recognizer=f"projects/{self.project}/locations/{region}/recognizers/_",
            config=config,
            content=audio_content,
        )

        if not response.results:
            raise RuntimeError("No transcription results returned.")

        transcripts = []
        for result in response.results:
            alt = result.alternatives[0]
            transcripts.append(alt.transcript)

        return " ".join(transcripts)

    def supports_streaming(self) -> bool:
        return False
