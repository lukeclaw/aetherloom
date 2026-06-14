# Prompts — Subsystem Reference

Owns: system prompt templates, state formatting, compiler, LLM output protocol.

## Architecture

```
System prompt templates (assets/system_prompts/*.txt)     ← source of truth
     ↓
PromptCompiler (core/compiler.py)                         ← loads + formats
     │
     ├── .compile()              → main gameplay prompt
     ├── .compile_equipment()    → equipment management
     ├── .compile_skills()       → skills management
     ├── .compile_config()       → difficulty/playstyle/name changes
     └── .compile_ask()          → /ask questions

Each injects current GameState into {placeholder} fields via str.format().
```

## Template files

| File | Used by | Placeholders |
|---|---|---|
| `assets/system_prompts/main.txt` | `compile()` | `{first_turn_hint}`, `{turn_count}`, `{story_so_far}`, `{character_name}`, `{level}`, `{xp}`, `{health}`, `{max_health}`, `{mana}`, `{max_mana}`, `{stamina}`, `{max_stamina}`, `{location}`, `{location_description}`, `{difficulty}`, `{playstyle}`, `{encounter_context}`, `{status_effects}`, `{inventory}`, `{equipment}`, `{skills}`, `{quest}`, `{last_actions}` |
| `assets/system_prompts/equipment.txt` | `compile_equipment()` | `{equipment}`, `{user_input}` |
| `assets/system_prompts/skills.txt` | `compile_skills()` | `{skills}`, `{user_input}` |
| `assets/system_prompts/config.txt` | `compile_config()` | `{character_name}`, `{difficulty}`, `{playstyle}`, `{user_input}` |
| `assets/system_prompts/ask.txt` | `compile_ask()` | `{state_context}`, `{user_input}` |

## LLM output protocol

The LLM must respond with JSON containing a `"narrative"` field and optionally
stat deltas and actions. The raw LLM output uses `---JSON---` as a delimiter:

```
<story narrative text>
---JSON---
{ "narrative": "...", "health_change": -5, ... }
```

The `LLMBackend` implementation in `core/backends/openai_compatible.py` splits on this
delimiter, streams the narrative in chunks, then parses the JSON into a
`StateDelta`.

## State formatting helpers

All in `PromptCompiler`:

- `_fmt_status_effects()` — semicolon-separated, includes duration
- `_fmt_inventory()` — name, quantity, equipped marker, description
- `_fmt_equipment()` — slot: name (bonuses)
- `_fmt_skills()` — name Lv.N — description
- `_fmt_quest()` — title: objective [✓ Active / ○ Completed]
- `_fmt_story_so_far()` — last 3 history entries, truncated to 400 chars each

## Audit checklist

1. **Template drift** — every placeholder `{name}` in template files must have
   a corresponding `.format(name=...)` in the compiler, and vice versa. Missing
   placeholders raise `KeyError` (caught in `app.py`).
2. **State formatting** — new state fields added to `GameState` should be
   reflected in the relevant template + formatter. Decide whether the LLM
   needs to read it (add to template) or modify it (add to StateDelta + template).
3. **Narrative delimiter** — the `---JSON---` delimiter must remain unique and
   unlikely to appear in story text. Any change to the delimiter must be
   mirrored in `OpenAICompatibleEngine` and `Settings.narrative_delimiter`.
4. **Chunk size** — `narrative_chunk_size` controls streaming granularity.
   Too large = choppy display. Too small = overhead. Default 100 chars.
5. **Output validation** — `_extract_json()` uses regex `\{.*\}` which is
   greedy and fragile. Any improved parsing (e.g., markdown code block
   extraction) should be backward-compatible.
