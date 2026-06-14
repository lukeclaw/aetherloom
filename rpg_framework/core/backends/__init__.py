from typing import AsyncIterator, Protocol


LLM_PROVIDER_PRESETS = {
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

LLM_MODEL_PRESETS = {
    "mlx": [],
    "deepseek": ["deepseek-chat", "deepseek-reasoner"],
    "custom": [],
}


class LLMBackend(Protocol):
    """Protocol for LLM backends.

    Generate must yield dicts with one of these key sets:
      {"thinking": str}  — reasoning tokens
      {"narrative": str}  — story text chunks
      {"delta": StateDelta}  — final parsed state change

    On network/transport errors it may raise:
      aiohttp.ClientError, asyncio.TimeoutError, OSError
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

    All providers ("mlx", "deepseek", "custom") use the same
    OpenAI-compatible engine — only the `Settings` values differ.
    """
    from rpg_framework.core.backends.openai_compatible import OpenAICompatibleEngine

    return OpenAICompatibleEngine(settings)
