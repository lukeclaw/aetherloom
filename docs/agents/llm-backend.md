# LLM Backend — Subsystem Reference

Owns: LLM provider abstraction, streaming, retry, configuration.

## Architecture

```
Settings (core/config.py)           ← provider + all llm_* fields
  └── LLMBackend protocol           ← core/backends/__init__.py
        └── MLXOpenAIEngine         ← core/backends/mlx.py (concrete impl)
              └── GameService       ← core/service.py (retry wrapper)
                    └── App._process_input()  ← tui/app.py (event consumer)
```

## Protocol contract (`LLMBackend.generate`)

```
async def generate(prompt: str) -> AsyncIterator[dict]
```

Every yielded dict has exactly **one** key:

| Key | When | Value |
|---|---|---|
| `"thinking"` | reasoning tokens arrive | `str` |
| `"narrative"` | story text decoded | `str` (chunked, size = `narrative_chunk_size`) |
| `"delta"` | final parsed state change | `StateDelta` instance |

The generator **must** yield `{"delta": ...}` as its final event. Network
errors bubble up as `aiohttp.ClientError`, `asyncio.TimeoutError`, `OSError`.

## Service event contract (`GameService.execute_turn`)

Extends the base protocol with:

| Key | When | Value |
|---|---|---|
| `"attempt"` | start of each retry attempt | `{"attempt": int}` |
| `"retry"` | before backoff sleep | `{"attempt": int, "delay": float}` |
| `"error"` | all retries exhausted | `str` (error message) |

After `error` or a successful `delta` the generator terminates.

## Key files

| File | Responsibility |
|---|---|
| `core/config.py` | `Settings` model — `llm_provider`, `llm_base_url`, `llm_api_key`, `llm_model`, `llm_temperature`, `llm_max_tokens`, `llm_timeout`, `retry_attempts`, `retry_backoff_base`, `narrative_delimiter`, `narrative_chunk_size`, `config_dir`, `save()`/`load()` |
| `core/backends/__init__.py` | `LLMBackend` protocol — the interface contract every provider must satisfy |
| `core/backends/mlx.py` | `MLXOpenAIEngine` — OpenAI-compatible SSE streaming via aiohttp, `_extract_json()` (regex-based), `_parse_delta()`, `cancel()` |
| `core/service.py` | `GameService` — retry loop with exponential backoff, catches `aiohttp.ClientError \| asyncio.TimeoutError \| OSError` |

## Audit checklist

1. **Protocol compliance** — any new yield keys must be handled in
   `App._process_input()`'s `async for event in self.service.execute_turn()`
2. **Error coverage** — are all exceptions the new code can raise caught in
   `GameService.execute_turn()` or upstream?
3. **Cancellation** — does `cancel()` still close the active HTTP response
   and terminate the generator promptly? Check `_current_response` lifecycle.
4. **Settings centralization** — all hardcoded LLM values (URL, key, model,
   temperature, timeout, chunk sizes) must go into `Settings`, not inline.
5. **Resource leaks** — is `aiohttp.ClientSession` used as an async context
   manager? Are HTTP responses closed in `finally` blocks?
6. **Backward compat** — `Settings.load()` must tolerate old config files
   missing newly-added fields (Pydantic defaults handle this).
