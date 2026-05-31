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
                 temperature: float = 0.9):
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
        known = {k for k in json_data if k in StateDelta.model_fields}
        return StateDelta(**{k: json_data[k] for k in known})

    NARRATIVE_DELIMITER = "---JSON---"
    NARRATIVE_CHUNK_SIZE = 100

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
            "max_tokens": 8192,
        }

        full_text = ""
        thinking_text = ""
        buffer = ""
        timeout = aiohttp.ClientTimeout(total=180)
        async with aiohttp.ClientSession(timeout=timeout) as session:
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
                            except json.JSONDecodeError:
                                continue
                finally:
                    self._current_response = None

        delim_pos = full_text.find(self.NARRATIVE_DELIMITER)
        if delim_pos >= 0:
            narrative_text = full_text[:delim_pos]
            json_source = full_text[delim_pos + len(self.NARRATIVE_DELIMITER):]
        else:
            narrative_text = ""
            json_source = full_text

        if narrative_text.strip():
            for i in range(0, len(narrative_text), self.NARRATIVE_CHUNK_SIZE):
                yield {"narrative": narrative_text[i:i + self.NARRATIVE_CHUNK_SIZE]}

        json_data = self._extract_json(json_source)
        with open(DEBUG_LOG, "a") as f:
            f.write(f"\n{'='*80}\n[RAW LLM OUTPUT]\n{full_text}\n\n[EXTRACTED JSON]\n{json.dumps(json_data, indent=2)}\n")
        delta = self._parse_delta(json_data)
        yield {"delta": delta}
