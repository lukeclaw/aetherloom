# Storage — Subsystem Reference

Owns: game state schemas, state mutations, persistence.

## Architecture

```
StateDelta (core/schema.py)                ← LLM returns this each turn
     ↓
StateManager.apply_delta(delta) → GameState  ← core/state.py
     ↓
GameState                                  ← core/schema.py
  ├── CharacterSheet     ← vitals, inventory, equipment, skills
  ├── WorldState         ← location, quest, history, encounter
  └── FrameworkConfig    ← difficulty, playstyle, token budget
     ↓
StateManager.save() / load()               ← JSON to ~/.aetherloom/saves/{slot}.json
Settings.save() / load()                   ← JSON to ~/.aetherloom/config.json
```

## Key files

| File | Responsibility |
|---|---|
| `core/schema.py` | All Pydantic models. `StateDelta` fields are all optional (default 0/None/empty string). |
| `core/state.py` | `StateManager` — `apply_delta()` clamps vitals to `[0, max]`, `save()` via `model_dump_json()`, `load()` via `model_validate_json()` |
| `core/config.py` | `Settings.save()` / `Settings.load()` for provider config |

## Mutation patterns in `StateDelta`

- **Incremental stats** — `health_change`, `mana_change`, `xp_gained`, `level_change` (int, added to current)
- **Incremental inventory** — `inventory_added` (InventoryItem), `inventory_removed` (str name)
- **Incremental effects** — `status_effect_added`, `status_effect_removed`
- **Full-replacement lists** — `equipment`, `skills`, `status_effects` (replaces entire list)
- **Location** — `location_change` (str), `location_description` (str)
- **Narrative** — `narrative` (str, appended to history)
- **Actions** — `actions` (list[str], replaces last_actions)

## Audit checklist

1. **Schema compat** — new `GameState` / `StateDelta` fields must have
   defaults. New delta fields must be `Optional[T]` or `int` with default 0.
   `apply_delta()` must handle them.
2. **Forward compat** — old save files must load after schema changes.
   Pydantic `model_validate_json()` ignores unknown fields. Prefer
   additive-only changes.
3. **Clamping** — health/mana/stamina stay in `[0, max_*]`. New stats need
   their own clamping in `apply_delta()`.
4. **Incremental vs full-replacement** — pick the right pattern for the data.
   Player-facing lists (equipment, skills) use full-replacement. Event-driven
   changes use incremental.
5. **File I/O safety** — `save()` creates parent dirs. `load()` raises
   `FileNotFoundError` (caught in `app.py`). Handle `OSError`, `PermissionError`,
   corrupt JSON in any new persistence code.
6. **Round-trip integrity** — `save()` then `load()` must produce equivalent
   state. In-memory-only state must be documented.
