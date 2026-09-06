# Aetherloom — Architecture Reference

This file is loaded as context for all opencode sessions. It describes the
current architecture, key files, and data flow.

## Data Flow (one turn)

```
User input (Enter or action selected)
  → App._process_input()                     [tui/app.py]
    → command routing (12-way if/elif)
    → PromptCompiler.compile(state, input)    [core/compiler.py]
    → GameService.execute_turn(compiled)      [core/service.py]
      → OpenAICompatibleEngine.generate()     [core/backends/openai_compatible.py]
        → streams thinking/narrative tokens
      → retry loop (3 attempts, exponential backoff)
      → yields events: attempt/thinking/narrative/delta/retry/error
    → App processes events:
        "thinking" → NarrativePane.add_thinking()
        "narrative" → NarrativePane.add_narrative()
        "delta" → StateManager.apply_delta()  [core/state.py]
                  → StatPane.update_state()
                  → ActionsPane.set_actions()
                  → StateManager.save(slot)
        "retry" → show countdown, clear buffers
        "error" → show failure, offer retry action
```

## Module Reference

### `core/config.py`
**`Settings`** — Pydantic model for all configurable values. Fields: `llm_provider`,
`llm_base_url`, `llm_api_key`, `llm_model`, `llm_temperature`, `llm_max_tokens`,
`llm_timeout`, `retry_attempts`, `retry_backoff_base`, `narrative_delimiter`,
`narrative_chunk_size`, `config_dir`. Methods: `save()`, `load()`.
Persisted to `~/.aetherloom/config.json`.

### `core/schema.py`
Pydantic models for the entire game domain:
- **`GameState`** — top-level container with `character`, `world`, `config`
- **`CharacterSheet`** — health, mana, stamina, XP, inventory, equipment, skills, status effects
- **`WorldState`** — location, quest, narrative history, encounter tracking
- **`FrameworkConfig`** — difficulty, playstyle, token budget
- **`StateDelta`** — the diff the LLM returns each turn. Every field is optional.

### `core/state.py`
**`StateManager`** — holds the single `GameState` instance. `apply_delta()`
mutates state in place with clamping; its `record_turn` flag is False for
/ask and the config commands, which must not advance `turn_count` or append
to `narrative_history`. `save()`/`load()` serializes to
`~/.aetherloom/saves/{slot}.json`, and `load()` clamps vitals back into range.

`checkpoint()`/`rollback()` back /undo and /reroll. A checkpoint is a deep
copy of `GameState` plus the input that produced the turn, taken before the
turn's `Turn` is appended so a failed turn's placeholder rolls back too.
Capped at `HISTORY_LIMIT` and held in memory only — undo does not survive a
reload.

### `core/compiler.py`
**`PromptCompiler`** — loads system prompt templates from
`assets/system_prompts/*.txt` and injects current state via `str.format()`.
Methods: `compile()`, `compile_equipment()`, `compile_skills()`,
`compile_config()`, `compile_ask()`.

### `core/backends/`
**`LLMBackend`** protocol in `__init__.py` — the interface contract. Current
implementation: **`OpenAICompatibleEngine`** in `openai_compatible.py` — generic OpenAI-compatible SSE
streaming over aiohttp, `cancel()` support, regex-based JSON extraction.
`LLMAuthError` marks rejections retrying cannot fix (401/403/404, bad model).

Providers are presets over the same engine: `openrouter` (default), `mlx`,
`deepseek`, `custom`. Keys resolve config → env var → macOS keychain via
`Settings.resolved_api_key()`.

> **Do not assume the providers are at parity.** Only the `mlx` and `deepseek`
> paths have played real turns. The OpenRouter path has been exercised for its
> failure modes only — no successful turn has ever run through it, so its
> streaming, reasoning-token, and prompt-format behavior is unverified. See
> [openrouter.md](openrouter.md#verification-status) before building on it or
> reporting it as working.

### `core/service.py`
**`GameService`** — wraps `LLMBackend.generate()` with a retry loop. Yields
extended events (`attempt`, `retry`, `error`) consumed by `App`.

### `tui/app.py`
**`App`** (TextualApp subclass) — orchestrates everything. Composes 5 widgets,
routes commands via `_process_input()`, manages query timer, handles retry
actions, loads config on startup via `Settings.load()`.

### `tui/screens/title.py`
**`TitleScreen`** — save browser with sections: New Adventure, Resume
(autosave), Saved Stories, Configure LLM Provider.

### `tui/screens/settings.py`
**`SettingsScreen`** — form for LLM provider config. Fields: provider, base
URL, API key, model, temperature. Save persists to config.json and
reconfigures the engine.

### `tui/widgets/`
- **`narrative.py`** — `NarrativePane` (RichLog). Buffers streaming tokens.
- **`stat_pane.py`** — `StatPane`. Custom `render()` for character sheet.
- **`actions.py`** — `ActionsPane`. Arrow-navigable action list with
  `ActionSelected` message. Also used for retry action on LLM failure.
- **`prompt.py`** — `PromptInput` (Input). Enter → `_process_input`,
  Down arrow → `ActionsPane`.

### `layout.tcss`
Stylesheet — earthy sepia palette with `$bg-*`, `$text-*`, `$border-color` variables.

## Feature Champion Agents

Four domain experts defined in `.opencode/agent/*.md` with full knowledge in
`docs/agents/*.md`:

| Agent | Domain | Trigger |
|---|---|---|
| `@llm-backend` | Providers, streaming, retry, config | Changes to `core/backends/`, `core/service.py`, `core/config.py` |
| `@storage` | Schemas, state, persistence | Changes to `core/schema.py`, `core/state.py` |
| `@ui` | Screens, widgets, CSS, routing | Changes to `tui/`, `layout.tcss` |
| `@prompts` | Templates, compiler, output parsing | Changes to `assets/system_prompts/`, `core/compiler.py` |

Run all at once: `opencode audit` after committing changes.

## Key Conventions

### Adding new LLM-driven state
1. Add field to `StateDelta` in `schema.py`
2. Add apply logic in `state.py` (`StateManager.apply_delta()`)
3. Add placeholder + format in `compiler.py` (if LLM reads or writes it)
4. Add template entry in relevant `assets/system_prompts/*.txt`
5. Add display in the relevant widget

### Actions system
- LLM returns `actions: list[str]` in delta
- `ActionsPane.set_actions()` renders with arrow nav
- Enter posts `ActionSelected` → feeds to `_process_input()`

### Cancellation
- `OpenAICompatibleEngine.cancel()` closes the active aiohttp response
- `App.action_quit()` calls `cancel()` then `self.exit()`

### Error recovery
- 3 retry attempts with exponential backoff (2s, 4s)
- `LLMAuthError` skips the retries and reports at once — a bad key or unknown
  model fails identically every time
- HTTP status is checked before the stream is read. Skipping that check was a
  real bug: error responses parsed as valid SSE and produced a silent empty turn
- The provider's own error text is shown, not a generic "failed to reach LLM"
- On final failure: `_last_failed_input` set, "↻ Retry connection" action shown
- Autosave only written on successful delta — no corruption on failure
