# LLM Backend — Subsystem Reference

Owns: LLM provider abstraction, streaming, retry, configuration.

## Architecture

```
Settings (core/config.py)           ← provider + all llm_* fields + lens_* fields
  ├── LLMBackend protocol           ← core/backends/__init__.py
  │     └── OpenAICompatibleEngine  ← core/backends/openai_compatible.py (concrete LLM impl)
  │           └── GameService       ← core/service.py (retry wrapper)
  │                 └── App._process_input()  ← tui/app.py (event consumer)
  └── ImageBackend protocol         ← core/backends/__init__.py
        └── LensImageBackend        ← core/backends/lens.py (image generation)
              └── App._handle_showme()  ← tui/app.py (/showme command)
```

## Providers

`OpenAICompatibleEngine` (`core/backends/openai_compatible.py`) is provider-agnostic —
it just speaks the OpenAI-compatible `/chat/completions` SSE protocol using
`Settings.llm_base_url` / `llm_api_key` / `llm_model`. `create_llm_backend(settings)`
in `core/backends/__init__.py` is the single factory used by the TUI to build it;
all providers currently resolve to the same engine class.

`LLM_PROVIDER_PRESETS` (`core/backends/__init__.py`) holds default
base URL/API key/model for each selectable `llm_provider`: `"mlx"` (local MLX
server), `"deepseek"` (DeepSeek's OpenAI-compatible API), and `"custom"` (blank,
user-supplied OpenAI-compatible endpoint). The Settings screen
(`tui/screens/settings.py`) lets the user pick a provider and auto-fills these
fields from the preset, without clobbering manually-edited values.

## Protocol contract (`LLMBackend.generate`)

```
async def generate(prompt: str) -> AsyncIterator[dict]
```

Every yielded dict has exactly **one** key:

| Key | When | Value |
|---|---|---|
| `"thinking"` | reasoning tokens arrive | `str` |
| `"narrative"` | story text decoded | `str` (chunked, size = `narrative_chunk_size`) |
| `"warning"` | state was lost or repaired lossily | `str` (short reason, shown to the player) |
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
| `core/backends/__init__.py` | `LLMBackend` protocol — text generation contract; `ImageBackend` protocol — image generation contract; `LLM_PROVIDER_PRESETS` — per-provider defaults; `create_llm_backend(settings)` — backend factory |
| `core/backends/openai_compatible.py` | `OpenAICompatibleEngine` — generic OpenAI-compatible SSE streaming via aiohttp, `_extract_json()` (repairing parser, sets `_parse_note`/`_parse_lossy`), `_parse_delta()`, `cancel()`; module helpers `_object_span()`, `_repair_punctuation()`, `_close_open_brackets()`, `_salvage_actions()` |
| `core/backends/lens.py` | `LensImageBackend` — calls LAN Lens server `/generate` and `/health` endpoints via aiohttp, `save_image()` |
| `core/service.py` | `GameService` — retry loop with exponential backoff, catches `aiohttp.ClientError \| asyncio.TimeoutError \| OSError` |

## Image backend contract (`ImageBackend`)

```
async def generate(prompt: str, width: int = 512, height: int = 512, steps: int = 20) -> bytes
async def health() -> dict
```

`generate()` returns raw PNG bytes. `health()` returns `{"loaded": bool, "load_time_s": float}`.

Used by the `/showme` command in the TUI.  Settings fields: `lens_base_url`, `lens_enabled`, `lens_default_width`, `lens_default_height`, `lens_default_steps`, `lens_output_dir`.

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
