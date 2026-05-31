# UI — Subsystem Reference

Owns: app orchestration, screens, widgets, CSS, input routing, status/timer display.

## Architecture

```
App (tui/app.py)                    ← TextualApp subclass, orchestrator
  ├── TitleScreen (tui/screens/title.py)   ← save browser, new game, settings entry
  ├── SettingsScreen (tui/screens/settings.py) ← LLM provider config form
  ├── NarrativePane (tui/widgets/narrative.py)  ← story log (RichLog)
  ├── StatPane (tui/widgets/stat_pane.py)     ← character sheet
  ├── ActionsPane (tui/widgets/actions.py)    ← suggested actions + retry
  └── PromptInput (tui/widgets/prompt.py)    ← text entry
layout.tcss                             ← stylesheet (sepia palette)
```

## App responsibilities (`tui/app.py`)

- Widget composition (`compose()`)
- Command routing (`_process_input()` — 12-way if/elif chain)
- Timer management (`_start_query_timer`, `_tick_query_timer`, `_stop_query_timer`)
- LLM turn orchestration via `GameService.execute_turn()` (event loop consumes thinking/narrative/delta/retry/error)
- State display updates (`_update_stats()`)
- Save slot tracking (`current_slot`)
- Retry action handling via `_last_failed_input`

## Screen flow

```
TitleScreen
  ├── New Adventure → reset state → push main screen
  ├── autosave      → load autosave → push main screen
  ├── saved story   → load slot → push main screen
  └── Settings      → push SettingsScreen
                        ├── Save   → persist config, reconfigure engine, pop
                        └── Cancel → revert settings from disk, pop
```

## Key UI patterns

- **Status bar** — id `#status`, updated via `_set_status()`. Shows idle
  "○ Waiting for input", active timer "⧖ 12.3s — Weaving the story...", retry
  "Retrying in 4s...", or error "✖ Failed after 35.2s".
- **ActionsPane** — `can_focus=True`, arrow navigation wrapping, Enter posts
  `ActionSelected` message. Also used for retry action after LLM failure.
- **PromptInput** — Enter triggers `_process_input()` via `call_later`. Down
  arrow focuses ActionsPane if actions exist.
- **NarrativePane** — RichLog with `add_narrative()` (buffered, flushed by
  `flush_narrative()`), `add_thinking()` (dimmed), `add_system_event()`.

## Audit checklist

1. **Event handler wiring** — new widgets must be yielded in `compose()` and
   wired in their `on_*` handlers. Messages must be `post_message()` not
   `post_message_no_wait()` unless fire-and-forget.
2. **CSS variable consistency** — colors use `$bg-*`, `$text-*`, `$border-color`
   variables from top of `layout.tcss`. New screens define their own `DEFAULT_CSS`.
3. **Timer lifecycle** — every `_start_query_timer()` must have a matching
   `_stop_query_timer()` on success or failure. Timer callbacks check
   `_query_start_time > 0` as a guard.
4. **Error surfacing** — all user-facing errors go through
   `narrative.add_system_event()`. Transient UI state (timer, status text)
   goes through `_set_status()`.
5. **Screen stack** — `push_screen()` and `pop_screen()` must remain balanced.
   `dismiss(result)` is preferred when the caller needs the return value.
6. **Retry state** — `_last_failed_input` must be cleared at the start of
   `_process_input()` and on a new manual input. Only the "↻ Retry connection"
   action string triggers retry.
