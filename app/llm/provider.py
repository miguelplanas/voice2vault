"""
LLM provider — thin wrapper supporting multiple backends.

Supported providers (via "provider:model" string or model prefix):
  groq:       Groq Cloud (OpenAI-compatible)
  google:     Google AI Studio or Vertex AI (if model starts with "gemini-")
  ollama:     Local Ollama server (if model starts with "llama-" or "qwen-")
  lmstudio:   Local LM Studio server
  vllm:       Self-hosted vLLM (OpenAI-compatible)

Available models are defined in app/config.py — LLM_MODELS.
Install: pip install openai google-genai
"""

import logging
import threading
from typing import Optional

logger = logging.getLogger(__name__)
_llm_sem = threading.Semaphore(1)

PROMPTS_DIR = __import__("pathlib").Path(__file__).parent / "prompts"

# ── OpenAI-compatible provider configs ────────────────────────────────────
_OPENAI_COMPATIBLE = {
    "groq": {"base_url": "https://api.groq.com/openai/v1"},
    "ollama": {"base_url": "http://localhost:11434/v1"},
    "lmstudio": {"base_url": "http://localhost:1234/v1"},
    "vllm": {"base_url": "http://localhost:8000/v1"},
}

_ALL_PROVIDERS = set(_OPENAI_COMPATIBLE.keys()) | {"google"}


class LLMProvider:
    """
    Thin multi-provider LLM wrapper.

    Usage:
        provider = LLMProvider(
            model=settings.llm_model,          # e.g. "groq:<model>" or "google:<model>"
            provider_keys=settings.get_llm_provider_keys(),
        )
        notes = provider.generate(transcript, prompt_name="notes_es")
    """

    def __init__(
        self,
        model: str,
        provider_keys: Optional[dict] = None,
        max_tokens: int = 8192,
        temperature: float = 0.3,
    ):
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._provider_keys = provider_keys or {}
        self._client = None

        if ":" in model:
            self._provider, self._model_name = model.split(":", 1)
        elif model.startswith("gemini-"):
            self._provider, self._model_name = "google", model
        elif model.startswith("llama-") or model.startswith("qwen-"):
            self._provider, self._model_name = "ollama", model
        else:
            raise ValueError(
                f"Invalid model string: '{model}'. "
                f"Expected 'provider:model' format or a known model prefix (e.g., 'gemini-*'). "
                f"See LLM_MODELS in app/config.py."
            )

        if self._provider not in _ALL_PROVIDERS:
            raise ValueError(
                f"Unknown provider: '{self._provider}'. "
                f"Supported: {', '.join(sorted(_ALL_PROVIDERS))}"
            )

    def _get_client(self):
        if self._client is not None:
            return self._client
        if self._provider == "google":
            self._client = self._init_google()
        else:
            self._client = self._init_openai_compatible()
        return self._client

    def _init_openai_compatible(self):
        try:
            from openai import OpenAI
        except ImportError:
            raise RuntimeError("openai is not installed. Run: pip install openai")

        cfg = _OPENAI_COMPATIBLE[self._provider]
        api_key = self._provider_keys.get(self._provider, {}).get("api_key") or None
        base_url = cfg["base_url"]
        if (
            self._provider in self._provider_keys
            and "base_url" in self._provider_keys[self._provider]
        ):
            base_url = self._provider_keys[self._provider]["base_url"]
        return OpenAI(api_key=api_key, base_url=base_url)

    def _init_google(self):
        from app.google_genai import make_client

        cfg = self._provider_keys.get("google", {})
        return make_client(
            backend=cfg.get("backend", "aistudio"),
            api_key=cfg.get("api_key"),
            project=cfg.get("project"),
            location=cfg.get("location", "us-central1"),
            service_account_json=cfg.get("service_account_json"),
        )

    def _load_prompt(self, prompt_name: str) -> str:
        prompt_file = PROMPTS_DIR / f"{prompt_name}.txt"
        if not prompt_file.exists():
            raise FileNotFoundError(
                f"Prompt template not found: {prompt_file}. "
                f"Available: {[p.stem for p in PROMPTS_DIR.glob('*.txt')]}"
            )
        return prompt_file.read_text(encoding="utf-8")

    def generate(
        self,
        user_content: str,
        prompt_name: str = "notes_es",
        context_vars: Optional[dict] = None,
    ) -> str:
        """
        Generate LLM output from user content using a named prompt template.

        Args:
            user_content:  The transcript text to process.
            prompt_name:   Name of prompt file in prompts/ (without .txt).
            context_vars:  Optional dict for template substitution.

        Returns:
            Generated text from the LLM.
        """
        client = self._get_client()
        system_prompt = self._load_prompt(prompt_name)
        if context_vars:
            system_prompt = system_prompt.format(**context_vars)

        logger.info("Calling LLM model: %s (prompt=%s)", self.model, prompt_name)

        if self._provider == "google":
            return self._call_google(client, system_prompt, user_content)
        return self._call_openai_compatible(client, system_prompt, user_content)

    def _call_openai_compatible(
        self, client, system_prompt: str, user_content: str
    ) -> str:
        response = client.chat.completions.create(
            model=self._model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        return response.choices[0].message.content

    def _call_google(self, client, system_prompt: str, user_content: str) -> str:
        from app.google_genai import with_retry

        with _llm_sem:
            return with_retry(
                lambda: (
                    client.models.generate_content(
                        model=self._model_name,
                        contents=user_content,
                        config={
                            "system_instruction": system_prompt,
                            "temperature": self.temperature,
                            "max_output_tokens": self.max_tokens,
                        },
                    ).text
                ),
                label=f"LLM {self.model}",
            )
