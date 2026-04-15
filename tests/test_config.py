import importlib.util
import tempfile
import unittest
from pathlib import Path

PYDANTIC_AVAILABLE = importlib.util.find_spec("pydantic") is not None


@unittest.skipUnless(PYDANTIC_AVAILABLE, "pydantic is not installed.")
class ConfigTests(unittest.TestCase):
    def test_settings_from_env_validates_registered_values(self):
        from pydantic import ValidationError

        from app.config import settings_from_env

        with self.assertRaises(ValidationError):
            settings_from_env(
                {
                    "V2V_ASR_PROVIDER": "whisper",
                    "V2V_WHISPER_MODEL_SIZE": "bad-model",
                    "V2V_LLM_MODEL": "google:gemini-2.5-flash",
                    "V2V_LANGUAGE": "es",
                }
            )

    def test_config_store_preserves_comments_and_unknown_keys(self):
        from app.config import ConfigStore

        with tempfile.TemporaryDirectory() as tmp_dir:
            env_file = Path(tmp_dir) / ".env"
            env_file.write_text(
                "# comment\n"
                "V2V_LANGUAGE=es\n"
                "UNMANAGED_KEY=keep-me\n"
                "V2V_GOOGLE_API_KEY=secret\n",
                encoding="utf-8",
            )
            store = ConfigStore(env_file)
            store.write_env(
                {
                    "V2V_LANGUAGE": "en",
                    "V2V_GOOGLE_API_KEY": "rotated",
                }
            )

            payload = env_file.read_text(encoding="utf-8")
            self.assertIn("# comment", payload)
            self.assertIn("UNMANAGED_KEY=keep-me", payload)
            self.assertIn("V2V_LANGUAGE=en", payload)
            self.assertIn("V2V_GOOGLE_API_KEY=rotated", payload)

    def test_secret_statuses_report_presence_without_values(self):
        from app.config import ConfigStore, SECRET_ENV_KEYS

        with tempfile.TemporaryDirectory() as tmp_dir:
            env_file = Path(tmp_dir) / ".env"
            env_file.write_text("V2V_GOOGLE_API_KEY=set\n", encoding="utf-8")
            store = ConfigStore(env_file)
            statuses = store.secret_statuses()
            self.assertTrue(statuses["V2V_GOOGLE_API_KEY"])
            for key in SECRET_ENV_KEYS - {"V2V_GOOGLE_API_KEY"}:
                self.assertFalse(statuses[key])
