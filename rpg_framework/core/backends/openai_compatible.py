import json
import os
import re

import aiohttp

from rpg_framework.core.backends import LLMBackend
from rpg_framework.core.config import Settings
from rpg_framework.core.schema import StateDelta


class OpenAICompatibleEngine:
    """Generic LLM backend for OpenAI-compatible chat-completions APIs.

    Works with any server exposing a `/chat/completions` SSE streaming
    endpoint compatible with the OpenAI API shape, including local MLX
    servers, DeepSeek, and other OpenAI-compatible providers. Behavior is
    fully driven by `Settings` (`llm_base_url`, `llm_api_key`, `llm_model`,
    `llm_temperature`, `llm_max_tokens`, `llm_timeout`).
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self._current_response = None

    def cancel(self):
        if self._current_response is not None and not self._current_response.closed:
            self._current_response.close()

    def _extract_json(self, text: str) -> dict:
        json_match = re.search(r"\{.*\}", text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                return {}
        return {}

    def _parse_delta(self, json_data: dict) -> StateDelta:
        known = {k for k in json_data if k in StateDelta.model_fields}
        return StateDelta(**{k: json_data[k] for k in known})

    async def generate(self, prompt: str):
        cfg = self.settings
        url = f"{cfg.llm_base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg.llm_api_key}",
        }
        payload = {
            "model": cfg.llm_model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": cfg.llm_temperature,
            "stream": True,
            "max_tokens": cfg.llm_max_tokens,
        }

        full_text = ""
        buffer = ""
        timeout = aiohttp.ClientTimeout(total=cfg.llm_timeout)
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
                                    yield {"thinking": reasoning}
                                if content:
                                    full_text += content
                            except json.JSONDecodeError:
                                continue
                finally:
                    self._current_response = None

        delim_pos = full_text.rfind(cfg.narrative_delimiter)
        if delim_pos >= 0:
            thinking_text = full_text[:delim_pos].strip()
            json_source = full_text[delim_pos + len(cfg.narrative_delimiter):]
        else:
            thinking_text = full_text.strip()
            json_source = full_text

        json_data = self._extract_json(json_source)
        narrative_text = json_data.get("narrative", "")

        # The prompt asks the model to write the narrative as part of its
        # pre-JSON text, then repeat it verbatim in the JSON "narrative"
        # field. Strip that duplicate from the displayed reasoning so the
        # narrative isn't shown twice.
        if narrative_text and narrative_text in thinking_text:
            thinking_text = thinking_text[:thinking_text.index(narrative_text)].strip()
        elif not narrative_text and "\n\n" in thinking_text:
            # The model omitted the JSON "narrative" field. Fall back to
            # splitting the pre-JSON text into a lead-in (first paragraph)
            # and the narrative (the rest).
            lead_in, narrative_text = thinking_text.split("\n\n", 1)
            thinking_text = lead_in.strip()
            narrative_text = narrative_text.strip()
            json_data["narrative"] = narrative_text

        if thinking_text:
            for i in range(0, len(thinking_text), cfg.narrative_chunk_size):
                yield {"thinking": thinking_text[i:i + cfg.narrative_chunk_size]}

        if narrative_text:
            for i in range(0, len(narrative_text), cfg.narrative_chunk_size):
                yield {"narrative": narrative_text[i:i + cfg.narrative_chunk_size]}

        debug_log = os.path.expanduser(cfg.debug_log)
        with open(debug_log, "a") as f:
            f.write(f"\n{'='*80}\n[RAW LLM OUTPUT]\n{full_text}\n\n[EXTRACTED JSON]\n{json.dumps(json_data, indent=2)}\n")
        delta = self._parse_delta(json_data)
        yield {"delta": delta}
