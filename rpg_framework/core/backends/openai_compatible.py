import codecs
import json
import os
import re

import aiohttp

from rpg_framework.core.backends import LLMAuthError, LLMBackend
from rpg_framework.core.config import Settings
from rpg_framework.core.schema import StateDelta


# Sent so OpenRouter can attribute the traffic; harmless to other providers.
OPENROUTER_REFERER = "https://github.com/lukeclaw/aetherloom"
OPENROUTER_TITLE = "Aetherloom"

# Rejections no amount of retrying will fix.
PERMANENT_STATUSES = {400, 401, 402, 403, 404}


# Models get the state object slightly wrong in a handful of predictable ways:
# a code fence wrapped around it, a trailing comma, a missing comma between two
# fields, or a reply that stopped mid-object. Each of those used to lose the
# whole turn's state — every stat change, the quest, and the suggested actions
# — while the prose still arrived, so the turn looked fine and the actions pane
# was simply empty. The parser now repairs what it can and says what it did.
_FENCE_RE = re.compile(r"```(?:json)?", re.IGNORECASE)
_TRAILING_COMMA_RE = re.compile(r",(\s*[}\]])")
_MISSING_COMMA_RE = re.compile(
    r'((?:[}\]"\d]|true|false|null))(\s*\n\s*)("[^"\n]*"\s*:)'
)
_TRAILING_COMMA_END_RE = re.compile(r",\s*$")
_DANGLING_KEY_RE = re.compile(r',?\s*"[^"]*"\s*:\s*$')
_ACTIONS_RE = re.compile(r'"actions"\s*:\s*(\[[^\]]*\])')


def _object_span(text: str) -> str:
    r"""The widest brace-delimited span, or the tail from `{` if never closed.

    `re.search(r"\{.*\}")` found nothing at all when a reply was truncated,
    because there was no closing brace to anchor on.
    """
    start = text.find("{")
    if start < 0:
        return ""
    end = text.rfind("}")
    return text[start:end + 1] if end > start else text[start:]


def _repair_punctuation(text: str) -> str:
    """Fix the comma mistakes models make between fields.

    A trailing comma before a closing bracket, and — the one seen in the wild
    — a missing comma between a finished value and the next `"key":`.
    """
    text = _TRAILING_COMMA_RE.sub(r"\1", text)
    return _MISSING_COMMA_RE.sub(r"\1,\2\3", text)


def _close_open_brackets(text: str) -> str:
    """Close a truncated object so the fields that did arrive still parse.

    Whatever was cut off is lost, but everything before the cut is kept.
    """
    stack = []
    in_string = False
    escaped = False
    string_start = -1
    for i, ch in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
            string_start = i
        elif ch in "{[":
            stack.append(ch)
        elif ch in "}]" and stack:
            stack.pop()
    if not stack and not in_string:
        return text
    if in_string:
        # Drop the half-written value rather than closing the quote around it.
        # Closing it kept fragments, and a suggested action reading "wai"
        # is worse than one fewer action.
        text = text[:string_start]
    text = _TRAILING_COMMA_END_RE.sub("", text)
    text = _DANGLING_KEY_RE.sub("", text)
    for ch in reversed(stack):
        text += "}" if ch == "{" else "]"
    return text


def _salvage_actions(text: str) -> list[str]:
    """Last resort: pull just the suggested actions from unreadable state.

    Losing the stat changes is survivable; leaving the player with no moves
    and no explanation is not.
    """
    match = _ACTIONS_RE.search(text)
    if not match:
        return []
    try:
        value = json.loads(match.group(1))
    except json.JSONDecodeError:
        return []
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


class OpenAICompatibleEngine:
    """Generic LLM backend for OpenAI-compatible chat-completions APIs.

    Story text is emitted as it streams. Only genuine reasoning tokens
    (`reasoning` / `reasoning_content`) are reported as "thinking" — the
    atmospheric lead-in used to be dimmed as thinking, but the prompt asks
    for it as in-world prose, so it belongs in the narrative.

    Works with any server exposing a `/chat/completions` SSE streaming
    endpoint compatible with the OpenAI API shape, including OpenRouter,
    local MLX servers, DeepSeek, and other OpenAI-compatible providers.
    Behavior is fully driven by `Settings` (`llm_base_url`, `llm_api_key`,
    `llm_model`, `llm_fallback_models`, `llm_temperature`, `llm_max_tokens`,
    `llm_timeout`).
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self._current_response = None
        self._parse_note = ""
        self._parse_lossy = False

    def cancel(self):
        if self._current_response is not None and not self._current_response.closed:
            self._current_response.close()

    @property
    def _is_openrouter(self) -> bool:
        return "openrouter.ai" in self.settings.llm_base_url

    def _extract_json(self, text: str) -> dict:
        """Parse the state object, repairing the mistakes models actually make.

        Sets `_parse_note` to a short description of what went wrong, and
        `_parse_lossy` when state was genuinely lost rather than just tidied,
        so the turn can report it instead of silently dropping every change.
        """
        self._parse_note = ""
        self._parse_lossy = False
        span = _object_span(_FENCE_RE.sub("", text))
        if not span:
            self._parse_note = "the model returned no state for this turn"
            self._parse_lossy = True
            return {}

        repaired = _repair_punctuation(span)
        attempts = (
            (span, "", False),
            (repaired, "the model's state had a punctuation error", False),
            (
                _close_open_brackets(repaired),
                "the model's state was cut off partway through",
                True,
            ),
        )
        for candidate, note, lossy in attempts:
            try:
                data = json.loads(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict):
                self._parse_note = note
                self._parse_lossy = lossy
                return data

        actions = _salvage_actions(span)
        if actions:
            self._parse_note = "only the suggested actions survived the model's state"
            self._parse_lossy = True
            return {"actions": actions}
        self._parse_note = "the model's state could not be read"
        self._parse_lossy = True
        return {}

    def _parse_delta(self, json_data: dict) -> StateDelta:
        known = {k for k in json_data if k in StateDelta.model_fields}
        return StateDelta(**{k: json_data[k] for k in known})

    def _headers(self, api_key: str) -> dict:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        if self._is_openrouter:
            headers["HTTP-Referer"] = OPENROUTER_REFERER
            headers["X-Title"] = OPENROUTER_TITLE
        return headers

    def _payload(self, prompt: str) -> dict:
        cfg = self.settings
        payload = {
            "model": cfg.llm_model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": cfg.llm_temperature,
            "stream": True,
            "max_tokens": cfg.llm_max_tokens,
        }
        # OpenRouter's own fallback: if the primary model is down or rate
        # limited it routes to the next entry instead of failing the turn.
        if self._is_openrouter and cfg.llm_fallback_models:
            payload["models"] = [cfg.llm_model, *cfg.llm_fallback_models]
        # Only OpenRouter understands `reasoning`; DeepSeek and MLX servers
        # reject unknown fields, so it is not sent to them. A budget wins over
        # an effort level, because the endpoints that take one tend not to
        # take the other.
        if self._is_openrouter:
            if cfg.llm_reasoning_max_tokens > 0:
                payload["reasoning"] = {"max_tokens": cfg.llm_reasoning_max_tokens}
            elif cfg.llm_reasoning_effort:
                payload["reasoning"] = {"effort": cfg.llm_reasoning_effort}
        return payload

    async def _raise_for_status(self, resp):
        """Turn an error response into a message naming the actual cause."""
        if resp.status < 400:
            return
        body = await resp.text()
        detail = body.strip()
        try:
            parsed = json.loads(body)
            if isinstance(parsed.get("error"), dict):
                detail = parsed["error"].get("message", detail)
            elif isinstance(parsed.get("error"), str):
                detail = parsed["error"]
        except (json.JSONDecodeError, AttributeError):
            pass
        detail = detail[:400]
        message = f"{resp.status} from {self.settings.llm_model}: {detail}"
        if resp.status in PERMANENT_STATUSES:
            raise LLMAuthError(message)
        # 429 and 5xx are worth another attempt, so use the retried family.
        raise aiohttp.ClientResponseError(
            resp.request_info,
            resp.history,
            status=resp.status,
            message=message,
        )

    async def generate(self, prompt: str):
        cfg = self.settings
        api_key = cfg.resolved_api_key()
        if not api_key and self._is_openrouter:
            raise LLMAuthError(
                "No OpenRouter API key. Set OPENROUTER_API_KEY, add it to the "
                "keychain as 'aetherloom/openrouter', or enter it in Settings."
            )

        url = f"{cfg.llm_base_url}/chat/completions"
        headers = self._headers(api_key)
        payload = self._payload(prompt)

        full_text = ""
        buffer = ""
        served_by = ""
        emitted = 0        # how much of the prose has already been sent
        delim_pos = -1
        delim = cfg.narrative_delimiter
        timeout = aiohttp.ClientTimeout(total=cfg.llm_timeout)
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        stream_done = False
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, json=payload, headers=headers) as resp:
                await self._raise_for_status(resp)
                self._current_response = resp
                try:
                    async for chunk in resp.content.iter_chunked(1024):
                        buffer += decoder.decode(chunk)
                        while "\n" in buffer:
                            line, buffer = buffer.split("\n", 1)
                            line = line.strip()
                            if not line or not line.startswith("data:"):
                                continue
                            data = line[5:]
                            if data.strip() == "[DONE]":
                                stream_done = True
                                break
                            try:
                                chunk_data = json.loads(data)
                            except json.JSONDecodeError:
                                continue
                            # OpenRouter can report a mid-stream failure in a
                            # 200 response, e.g. when a free model runs out of
                            # capacity after routing.
                            if chunk_data.get("error"):
                                err = chunk_data["error"]
                                detail = (
                                    err.get("message") if isinstance(err, dict) else str(err)
                                )
                                raise aiohttp.ClientPayloadError(
                                    f"stream error from {cfg.llm_model}: {detail}"
                                )
                            served_by = chunk_data.get("model") or served_by
                            choices = chunk_data.get("choices") or [{}]
                            delta = choices[0].get("delta", {})
                            # OpenRouter normalizes reasoning to "reasoning";
                            # DeepSeek and MLX use "reasoning_content".
                            reasoning = (
                                delta.get("reasoning_content")
                                or delta.get("reasoning")
                                or ""
                            )
                            content = delta.get("content", "")
                            if reasoning:
                                yield {"thinking": reasoning}
                            if content:
                                full_text += content
                                # Emit the prose as it arrives. Everything
                                # before the delimiter is story text; the JSON
                                # after it is state, and is never shown.
                                if delim_pos < 0:
                                    delim_pos = full_text.find(delim)
                                if delim_pos >= 0:
                                    safe_end = delim_pos
                                else:
                                    # Hold back the tail in case it is the
                                    # start of a delimiter split across chunks.
                                    safe_end = max(emitted, len(full_text) - (len(delim) - 1))
                                if safe_end > emitted:
                                    yield {"narrative": full_text[emitted:safe_end]}
                                    emitted = safe_end
                        if stream_done:
                            break
                    buffer += decoder.decode(b"", final=True)
                finally:
                    self._current_response = None

        if delim_pos < 0:
            delim_pos = full_text.rfind(delim)

        if delim_pos >= 0:
            prose = full_text[:delim_pos]
            json_source = full_text[delim_pos + len(delim):]
        else:
            # No delimiter: treat the whole reply as prose and still try to
            # find a JSON object in it.
            prose = full_text
            json_source = full_text

        # Flush whatever the hold-back kept from the last chunk.
        if len(prose) > emitted:
            yield {"narrative": prose[emitted:]}
            emitted = len(prose)

        json_data = self._extract_json(json_source)
        narrative_text = prose.strip()

        if narrative_text:
            # What was streamed is the record, so replaying a save shows the
            # same text the player watched arrive. The model is asked to repeat
            # the narrative inside the JSON; that copy is redundant here.
            json_data["narrative"] = narrative_text
        else:
            # Nothing streamed — the model skipped the prose section and only
            # returned JSON. Fall back to its narrative field.
            narrative_text = json_data.get("narrative", "")
            for i in range(0, len(narrative_text), cfg.narrative_chunk_size):
                yield {"narrative": narrative_text[i:i + cfg.narrative_chunk_size]}

        debug_log = os.path.expanduser(cfg.debug_log)
        with open(debug_log, "a", encoding="utf-8") as f:
            f.write(
                f"\n{'='*80}\n[MODEL] requested={cfg.llm_model} served={served_by or 'unknown'}\n"
                f"[RAW LLM OUTPUT]\n{full_text}\n\n"
                f"[PARSE] {self._parse_note or 'clean'}\n"
                f"[EXTRACTED JSON]\n{json.dumps(json_data, indent=2)}\n"
            )
        # Only tell the player when state was actually lost. A repair that
        # recovered everything is a log entry, not an interruption.
        if self._parse_lossy:
            yield {"warning": self._parse_note}
        delta = self._parse_delta(json_data)
        yield {"delta": delta}
