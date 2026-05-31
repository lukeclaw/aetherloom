import json
import re
import sys
from typing import AsyncIterator
import os

import aiohttp

from rpg_framework.core.schema import StateDelta

DEBUG_LOG = os.path.expanduser("~/.aetherloom_debug.log")


class LLMEngine:
    """LLM engine using OpenAI-compatible API (MLX server)."""

    def __init__(self, base_url: str = "http://10.0.0.18:8080/v1",
                 api_key: str = "mlx",
                 model: str = "mlx-community/gemma-4-31b-it-4bit",
                 temperature: float = 0.7):
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self._current_response = None

    def cancel(self):
        """Cancel an in-progress generate() call by closing the HTTP connection."""
        if self._current_response is not None and not self._current_response.closed:
            self._current_response.close()

    def _extract_json(self, text: str) -> dict:
        """Extract JSON object from LLM output (handles markdown code blocks)."""
        json_match = re.search(r"\{.*\}", text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                return {}
        return {}

    def _parse_delta(self, json_data: dict) -> StateDelta:
        """Parse LLM JSON output into a StateDelta."""
        return StateDelta(
            narrative=json_data.get("narrative", ""),
            health_change=json_data.get("health_change", 0),
            mana_change=json_data.get("mana_change", 0),
            stamina_change=json_data.get("stamina_change", 0),
            xp_gained=json_data.get("xp_gained", 0),
            location_change=json_data.get("location_change"),
            location_description=json_data.get("location_description"),
            active_encounter=json_data.get("active_encounter"),
            actions=json_data.get("actions", []),
        )

    async def generate(self, prompt: str) -> AsyncIterator[dict]:
        """Stream response from the MLX server.
        Yields dicts with 'thinking' or 'narrative' keys as tokens arrive.
        Final yield includes the parsed StateDelta.
        """
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.temperature,
            "stream": True,
            "max_tokens": 2048,
        }

        full_text = ""
        thinking_text = ""
        buffer = ""
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, headers=headers) as resp:
                self._current_response = resp
                try:
                    async for chunk in resp.content.iter_chunked(1024):
                        buffer += chunk.decode("utf-8")
                        while "\n" in buffer:
                            line, buffer = buffer.split("\n", 1)
                            line = line.strip()
                            if not line or not line.startswith("data:"):
                                continue
                            data = line[5:]
                            if data == "[DONE]":
                                break
                            try:
                                chunk_data = json.loads(data)
                                delta = chunk_data.get("choices", [{}])[0].get("delta", {})
                                reasoning = delta.get("reasoning_content", "")
                                content = delta.get("content", "")
                                if reasoning:
                                    thinking_text += reasoning
                                    yield {"thinking": reasoning}
                                if content:
                                    full_text += content
                                    yield {"narrative": content}
                            except json.JSONDecodeError:
                                continue
                finally:
                    self._current_response = None

        json_data = self._extract_json(full_text)
        with open(DEBUG_LOG, "a") as f:
            f.write(f"\n{'='*80}\n[RAW LLM OUTPUT]\n{full_text}\n\n[EXTRACTED JSON]\n{json.dumps(json_data, indent=2)}\n")
        delta = self._parse_delta(json_data)
        yield {"delta": delta}
