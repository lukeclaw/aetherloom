import io
import time
from pathlib import Path

import aiohttp

from rpg_framework.core.backends import ImageBackend
from rpg_framework.core.config import Settings


class LensImageBackend:
    """Image generation backend that calls a LAN-deployed Microsoft Lens server."""

    def __init__(self, settings: Settings):
        self.settings = settings

    async def health(self) -> dict:
        """Check Lens server health.  Returns {"loaded": bool, "load_time_s": float}
        or raises on connection failure."""
        url = f"{self.settings.lens_base_url}/health"
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url) as resp:
                resp.raise_for_status()
                return await resp.json()

    async def generate(
        self,
        prompt: str,
        width: int | None = None,
        height: int | None = None,
        steps: int | None = None,
    ) -> bytes:
        """Generate an image from a text prompt via the Lens server.

        Returns raw PNG bytes.  Raises aiohttp.ClientError or asyncio.TimeoutError
        on transport failure, or ValueError if the server returns an error status.
        """
        cfg = self.settings
        width = width or cfg.lens_default_width
        height = height or cfg.lens_default_height
        steps = steps or cfg.lens_default_steps

        url = f"{cfg.lens_base_url}/generate"
        params = {
            "prompt": prompt,
            "width": width,
            "height": height,
            "steps": steps,
        }
        timeout = aiohttp.ClientTimeout(total=300)  # image gen can take minutes
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url, params=params) as resp:
                if resp.status == 503:
                    raise ConnectionError("Lens model not loaded on server")
                if resp.status == 400:
                    text = await resp.text()
                    raise ValueError(f"Lens server rejected request: {text}")
                resp.raise_for_status()
                return await resp.read()

    def save_image(self, image_bytes: bytes, prompt: str) -> Path:
        """Save generated image to the configured output directory.

        Returns the path to the saved file.
        """
        out_dir = Path(self.settings.lens_output_dir).expanduser()
        out_dir.mkdir(parents=True, exist_ok=True)
        timestamp = int(time.time())
        filename = f"lens_{timestamp}.png"
        path = out_dir / filename
        path.write_bytes(image_bytes)
        return path
