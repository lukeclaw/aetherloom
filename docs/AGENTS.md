# Aetherloom — Agent Summary

This file is a concise reference for LLM agents working on the Aetherloom codebase. It describes the architecture, conventions, key files, and how data flows through the system.

## Architectural Overview

Aetherloom is a Textual TUI application that streams narrative from a local LLM and applies structured state deltas to a Pydantic-backed game model.

The system is decoupled: the UI knows nothing about the LLM; it only reads/writes via the StateManager.

### Data Flow (one turn)

```
User input (Enter or action selected)
  → App._process_input()
    → calls self._get_actions().set_actions([])     # clear old suggestions
    → PromptCompiler.compile(state, input)           # inject state into system prompt
    → LLMEngine.generate(compiled_prompt)            # stream from MLX server
      → yields {"thinking": token}                    # reasoning tokens (shown dimmed)
      → yields {"narrative": token}                   # story tokens (buffered in NarrativePane)
      → yields {"delta": StateDelta}                  # final parsed delta
    → StateManager.apply_delta(delta)                 # mutate game state
    → StatPane.update_state(state)                    # refresh character display
    → ActionsPane.set_actions(delta.actions)          # show new suggested actions
```

## Module Reference

### `rpg_framework/core/schema.py`
Pydantic models for the entire game domain:
- `GameState` — top-level container with `character`, `world`, `config`
- `CharacterSheet` — health, mana, stamina, XP, inventory, equipment, skills, status effects
- `WorldState` — location, quest, narrative history, encounter tracking
- `FrameworkConfig` — difficulty (easy/normal/hard/hardcore), playstyle (immersive_sim/narrative_driven/tactical/speed_run), token budget
- `StateDelta` — the diff the LLM returns each turn: narrative text, stat changes, inventory mutations, suggested actions

### `rpg_framework/core/state.py`
- `StateManager` — holds the single `GameState` instance. `apply_delta()` mutates state in place, clamping health/mana/stamina to valid ranges. `get_state()` returns current snapshot.

### `rpg_framework/core/compiler.py`
- `PromptCompiler` — formats a system prompt template with current state values (location, vitals, inventory, encounter). The system prompt instructs the LLM to respond with a specific JSON schema including `narrative`, stat deltas, and `actions`.

### `rpg_framework/core/engine.py`
- `LLMEngine` — connects to an OpenAI-compatible streaming endpoint (MLX server). Uses aiohttp for SSE streaming. `generate()` is an async generator that yields tokens (thinking, narrative, and a final delta). Stores `_current_response` reference for cancellable HTTP connections via `cancel()`.

### `rpg_framework/tui/app.py`
- `App` (subclass of `textual.app.App`) — the main application. Composes widgets, handles all input routing, orchestrates the turn pipeline. Key methods:
  - `_process_input()` — the full turn pipeline
  - `on_actions_pane_action_selected()` — handles Enter on a highlighted suggestion
  - `action_quit()` — cancels engine and exits immediately
- **CSS**: `layout.tcss` — earthy sepia/off-white palette, vertical layout with title, content split (70/30), action bar, and prompt.

### `rpg_framework/tui/widgets/`
- **`narrative.py`** — `NarrativePane` (RichLog subclass). Buffers streaming tokens and flushes on delta. Includes `add_system_event()`, `add_thinking()`/`flush_thinking()`, `show_init_message()`.
- **`stat_pane.py`** — `StatPane` (Widget subclass with custom `render()`). Shows vitals, equipment, skills, status effects, quest, location.
- **`actions.py`** — `ActionsPane` (Static subclass). Shows LLM-suggested actions with arrow-key navigation. `can_focus = True`. `on_key()` handles up/down (wrap), Enter (posts `ActionSelected` message), escape (clear + refocus prompt). Renders with `[reverse]` highlight on the selected item.
- **`prompt.py`** — `PromptInput` (Input subclass). Down arrow focuses ActionsPane with auto-highlight. Enter submits free-text to `_process_input`.

### `rpg_framework/main.py`
Entry point — `App().run()`.

## Key Conventions

### Adding new LLM-driven state mutations
1. Add the field to `StateDelta` in `schema.py`
2. Add the apply logic in `state.py` (`StateManager.apply_delta()`)
3. Add the field to the system prompt in `compiler.py` (if the LLM needs to know about it or modify it)
4. Add display logic in the relevant widget

### Actions system
- The LLM returns `actions: list[str]` in the delta
- `ActionsPane.set_actions()` renders them and auto-focuses on down arrow from prompt
- When the user presses Enter on a highlighted action, the pane posts `ActionSelected` message
- The app's `on_actions_pane_action_selected()` handler feeds it to `_process_input()`

### Cancellation
- `LLMEngine.cancel()` closes the active aiohttp response, causing the streaming loop to terminate
- `App.action_quit()` calls `cancel()` then `self.exit()`, enabling immediate quit even during generation

### Testing
- No test suite is currently configured. Tests are ad-hoc.
- The `run.sh` script handles virtual environment activation and terminal cleanup after exit.

## Directory Layout

```
rpg_framework/
├── core/
│   ├── engine.py          # LLM streaming (aiohttp → MLX)
│   ├── compiler.py        # System prompt + state injection
│   ├── schema.py          # Pydantic models (GameState, StateDelta, etc.)
│   └── state.py           # StateManager (apply deltas, get state)
├── tui/
│   ├── app.py             # Textual App (orchestrator)
│   ├── layout.tcss        # TUI stylesheet
│   └── widgets/
│       ├── actions.py     # Suggested action list with arrow nav
│       ├── narrative.py   # Story log (RichLog)
│       ├── prompt.py      # Input field
│       └── stat_pane.py   # Character sheet display
├── assets/
│   └── system_prompts/    # (reserved for prompt files)
└── main.py                # Entry point
```
