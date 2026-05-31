from typing import AsyncIterator, Protocol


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
