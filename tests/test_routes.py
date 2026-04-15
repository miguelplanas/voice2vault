import importlib.util
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(
    importlib.util.find_spec("fastapi") and importlib.util.find_spec("httpx"),
    "FastAPI test dependencies are not installed.",
)
class RouteTests(unittest.TestCase):
    def test_settings_page_does_not_render_secret_values(self):
        from fastapi.testclient import TestClient

        from app.config import ConfigStore, load_settings
        from app.main import create_app

        with tempfile.TemporaryDirectory() as tmp_dir:
            env_file = Path(tmp_dir) / ".env"
            env_file.write_text(
                "V2V_OBSIDIAN_VAULT_PATH={0}\n"
                "V2V_LLM_MODEL=google:gemini-2.5-flash\n"
                "V2V_ASR_PROVIDER=whisper\n"
                "V2V_WHISPER_MODEL_SIZE=base\n"
                "V2V_LANGUAGE=es\n"
                "V2V_GOOGLE_API_KEY=super-secret\n".format(tmp_dir),
                encoding="utf-8",
            )
            store = ConfigStore(env_file)
            app = create_app(runtime_settings=load_settings(env_file), config_store=store)
            client = TestClient(app)

            response = client.get("/settings")
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("super-secret", response.text)
            self.assertIn("Configured. Leave blank to keep the existing key.", response.text)
