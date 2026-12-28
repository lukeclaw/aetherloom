from typing import AsyncIterator, Protocol


LLM_PROVIDER_PRESETS = {
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "api_key": "",
        "model": "z-ai/glm-5.3-flash",
    },
    "mlx": {
        "base_url": "http://10.0.0.18:8080/v1",
        "api_key": "mlx",
        "model": "mlx-community/Qwen3.6-27B-AEON-Ultimate-Uncensored-BF16-mlx-4Bit",
    },
    "deepseek": {
        "base_url": "https://api.deepseek.com/v1",
        "api_key": "",
        "model": "deepseek-chat",
    },
    "custom": {
        "base_url": "",
        "api_key": "",
        "model": "",
    },
}

# Curated for narrative quality per dollar, cheapest first within each tier.
# ":free" models cost nothing but are rate limited, and OpenRouter's free tier
# may use prompts for training — see docs/openrouter.md.
LLM_MODEL_PRESETS = {
    "openrouter": [
        "z-ai/glm-5.2:free",
        "minimax/minimax-m3:free",
        "minimax/minimax-m2.7:free",
        "nvidia/nemotron-3-ultra-550b-a55b:free",
        "google/gemma-4-31b-it:free",
        "meta/muse-ember-1.1",
        "qwen/qwen3.7-flash",
        "z-ai/glm-5.3-flash",  # default; rejects reasoning effort "none"
        "deepseek/deepseek-v4-flash",
        "minimax/minimax-m3",
        "mistralai/mistral-large-2512",
        "deepseek/deepseek-v4-pro",
    ],
    "mlx": [],
    "deepseek": ["deepseek-chat", "deepseek-reasoner"],
    "custom": [],
}


class LLMAuthError(Exception):
    """The provider rejected the request in a way retrying will not fix.

    Raised for 401/403/404 and for malformed-request 400s, so the retry loop
    surfaces the provider's own message instead of burning three attempts.
    """


class LLMBackend(Protocol):
    """Protocol for LLM backends.

    Generate must yield dicts with one of these key sets:
      {"thinking": str}  — reasoning tokens
      {"narrative": str}  — story text chunks
      {"delta": StateDelta}  — final parsed state change

    On network/transport errors it may raise:
      aiohttp.ClientError, asyncio.TimeoutError, OSError
    On permanent provider rejections it may raise LLMAuthError.
    """

    async def generate(self, prompt: str) -> AsyncIterator[dict]: ...


class ImageBackend(Protocol):
    """Protocol for image generation backends.

    Generate returns raw image bytes (PNG).  Health returns server status.
    On network/transport errors it may raise:
      aiohttp.ClientError, asyncio.TimeoutError, OSError
    """

    async def generate(
        self,
        prompt: str,
        width: int = 512,
        height: int = 512,
        steps: int = 20,
    ) -> bytes: ...

    async def health(self) -> dict: ...


def create_llm_backend(settings) -> LLMBackend:
    """Create the configured LLM backend.

    All providers ("openrouter", "mlx", "deepseek", "custom") use the same
    OpenAI-compatible engine — only the `Settings` values differ.
    """
    from rpg_framework.core.backends.openai_compatible import OpenAICompatibleEngine

    return OpenAICompatibleEngine(settings)
