import asyncio

import aiohttp

from rpg_framework.core.backends import LLMAuthError, LLMBackend
from rpg_framework.core.config import Settings


class GameService:
    """Orchestrates a game turn: calls the LLM backend with retry logic."""

    def __init__(self, engine: LLMBackend, settings: Settings):
        self.engine = engine
        self.settings = settings

    async def execute_turn(self, compiled: str):
        """Run a single turn against the LLM with automatic retries.

        Yields the same dicts as LLMBackend.generate() plus additional
        event types:
          {"retry": {"attempt": int, "delay": float}}
          {"error": str}
        """
        last_error = None
        for attempt in range(self.settings.retry_attempts):
            yield {"attempt": attempt + 1}
            try:
                async for chunk in self.engine.generate(compiled):
                    yield chunk
                    if "delta" in chunk:
                        return
                return
            except LLMAuthError as e:
                # A bad key or an unknown model fails the same way every time,
                # so report it immediately instead of retrying twice more.
                yield {"error": str(e)}
                return
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
                last_error = str(e) or e.__class__.__name__
                if attempt < self.settings.retry_attempts - 1:
                    delay = self.settings.retry_backoff_base * (attempt + 1)
                    yield {"retry": {"attempt": attempt + 1, "delay": delay, "error": last_error}}
                    await asyncio.sleep(delay)
                else:
                    yield {"error": last_error}
