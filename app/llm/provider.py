"""
LLM provider — custom thin wrapper over 3 official SDKs.

Supported providers (via "provider:model" string):
  openai:     OpenAI API
  anthropic:  Anthropic API
  google:     Google AI Studio (Gemini API key)
  groq:       Groq Cloud (OpenAI-compatible)
  ollama:     Local Ollama server
  lmstudio:   Local LM Studio server
  openrouter: OpenRouter API
  mistral:    Mistral API (OpenAI-compatible)
  vllm:       Self-hosted vLLM (OpenAI-compatible)

Install: pip install openai anthropic google-genai
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

PROMPTS_DIR = __import__("pathlib").Path(__file__).parent / "prompts"

# ── OpenAI-compatible provider configs ────────────────────────────────────
_OPENAI_COMPATIBLE = {
    "openai":     {"base_url": None, "env_key": "OPENAI_API_KEY"},
    "groq":       {"base_url": "https://api.groq.com/openai/v1", "env_key": "GROQ_API_KEY"},
    "ollama":     {"base_url": "http://localhost:11434/v1", "env_key": None},
    "lmstudio":   {"base_url": "http://localhost:1234/v1", "env_key": None},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "env_key": "OPENROUTER_API_KEY"},
    "mistral":    {"base_url": "https://api.mistral.ai/v1", "env_key": "MISTRAL_API_KEY"},
    "vllm":       {"base_url": "http://localhost:8000/v1", "env_key": None},
}


class LLMProvider:
    """
    Thin multi-provider LLM wrapper.

    Usage:
        provider = LLMProvider(
            model="groq:llama-3.3-70b",
            provider_keys={"groq": {"api_key": "gsk_..."}}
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

        # Parse provider prefix
        if ":" in model:
            self._provider, self._model_name = model.split(":", 1)
        else:
            raise ValueError(
                f"Invalid model string: '{model}'. "
                f"Expected 'provider:model' format (e.g. 'openai:gpt-4o')."
            )

        if self._provider not in _OPENAI_COMPATIBLE and self._provider not in ("anthropic", "google"):
            raise ValueError(
                f"Unknown provider: '{self._provider}'. "
                f"Supported: {', '.join(sorted(set(list(_OPENAI_COMPATIBLE.keys()) + ['anthropic', 'google'])))}"
            )

    def _get_client(self):
        if self._client is not None:
            return self._client

        if self._provider == "anthropic":
            self._client = self._init_anthropic()
        elif self._provider == "google":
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

        # Allow override via provider_keys
        if self._provider in self._provider_keys:
            pk = self._provider_keys[self._provider]
            if "base_url" in pk:
                base_url = pk["base_url"]

        return OpenAI(api_key=api_key, base_url=base_url)

    def _init_anthropic(self):
        try:
            from anthropic import Anthropic
        except ImportError:
            raise RuntimeError("anthropic is not installed. Run: pip install anthropic")

        api_key = self._provider_keys.get("anthropic", {}).get("api_key")
        return Anthropic(api_key=api_key)

    def _init_google(self):
        try:
            from google import genai
        except ImportError:
            raise RuntimeError(
                "google-genai is not installed. Run: pip install google-genai"
            )

        api_key = self._provider_keys.get("google", {}).get("api_key")
        if not api_key:
            raise ValueError(
                "V2V_GOOGLE_API_KEY is required for the google: provider. "
                "Set it in Settings or your .env file."
            )
        return genai.Client(api_key=api_key)

    def _load_prompt(self, prompt_name: str) -> str:
        """Load a prompt template from the prompts/ directory."""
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
            user_content: The transcript text to process.
            prompt_name: Name of prompt file in prompts/ (without .txt).
            context_vars: Optional dict for template substitution (e.g. subject_name).

        Returns:
            Generated text from the LLM.
        """
        client = self._get_client()

        system_prompt = self._load_prompt(prompt_name)
        if context_vars:
            system_prompt = system_prompt.format(**context_vars)

        logger.info("Calling LLM model: %s (prompt=%s)", self.model, prompt_name)

        if self._provider == "anthropic":
            return self._call_anthropic(client, system_prompt, user_content)
        elif self._provider == "google":
            return self._call_google(client, system_prompt, user_content)
        else:
            return self._call_openai(client, system_prompt, user_content)

    def _call_openai(self, client, system_prompt: str, user_content: str) -> str:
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

    def _call_anthropic(self, client, system_prompt: str, user_content: str) -> str:
        response = client.messages.create(
            model=self._model_name,
            system=system_prompt,
            messages=[{"role": "user", "content": user_content}],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        return response.content[0].text

    def _call_google(self, client, system_prompt: str, user_content: str) -> str:
        response = client.models.generate_content(
            model=self._model_name,
            contents=[
                {"role": "user", "parts": [{"text": system_prompt}]},
                {"role": "user", "parts": [{"text": user_content}]},
            ],
            config={
                "temperature": self.temperature,
                "max_output_tokens": self.max_tokens,
            },
        )
        return response.text
