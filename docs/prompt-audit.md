# Prompt Audit — What We Send to the LLM

## Structure of the Compiled Prompt

Every turn, the final prompt sent to the LLM looks like this (sections in order):

```
=== SECTION 1: Role + Setting ===
You are the narrator of a text-based RPG...
First-turn hint (only on turn 1, picked randomly from first_turn_hints.txt)

=== SECTION 2: CURRENT STATE ===
Turn: N
Character, Level, XP
Health/Mana/Stamina (current/max)
Location
Location Description          ← single paragraph, set by LLM on turn 1
Difficulty, Playstyle
Active Encounter
Status Effects
Inventory
Equipment
Skills
Quest
Last Suggested Actions

=== SECTION 3: STORY SO FAR ===
Last 3 narrative history entries (most recent first, 400 chars each)
(Empty on turn 1)

=== SECTION 4: Response Format ===
Two-section format instruction (---JSON--- delimiter)

=== SECTION 5: FIELD REFERENCE (~40 lines) ===
All possible JSON fields and their types
EXAMPLE block

=== SECTION 6: Closing Directives ===
Be generous with consequences...
Vary vocabulary, introduce fresh sensory details...

=== SECTION 7: Player Input ===
Player input: {user_input}
```

## Estimated Token Breakdown (turn 5+)

| Section | Lines | Est. Tokens |
|---|---|---|
| Role + Setting | ~3 | ~30 |
| CURRENT STATE | ~16 | ~120 |
| STORY SO FAR | ~15 | ~300 |
| Response Format | ~8 | ~80 |
| FIELD REFERENCE | ~40 | ~350 |
| Closing Directives | ~4 | ~40 |
| Player Input | ~1 | ~10 |
| **Total** | **~87** | **~930** |

## What Changed (May 2026)

### Added
- **`{story_so_far}`** — Last 3 narrative entries injected into the prompt. Gives the LLM memory of what it wrote, so it can introduce *new* sensory details instead of reusing "ozone", "spires", "smog".
- **`{turn_count}`** — So the LLM knows how far into the story it is.
- **`{last_actions}`** — Previous turn's suggested actions, for continuity.
- **Freshness directive** — "Vary your vocabulary and sensory details each turn. Do not reuse the same descriptive words from previous turns."

### Raised
- **Temperature: 0.7 → 0.9** — Encourages more lexical variety.

### Moved to files
- All prompt templates extracted from `compiler.py` to `assets/system_prompts/*.txt` (5 files).

## Why Repetition Happened (Root Cause)

The LLM had **zero narrative memory**. The `narrative_history` list was stored in `GameState.world.narrative_history` but never injected into the prompt. Every turn, the LLM only saw:

1. `location_description` — A single paragraph it wrote on turn 1.
2. Current stats.

Without knowing what sensory details it already used, the model naturally reached for the most salient descriptors from that one paragraph — which is why "ozone" and "spires" appeared in every response.

## Template Files

All in `rpg_framework/assets/system_prompts/`:

| File | Used By | Placeholders |
|---|---|---|
| `main.txt` | `compile()` | `{first_turn_hint}`, `{turn_count}`, `{character_name}`, `{level}`, `{xp}`, `{health}`, `{max_health}`, `{mana}`, `{max_mana}`, `{stamina}`, `{max_stamina}`, `{location}`, `{location_description}`, `{difficulty}`, `{playstyle}`, `{encounter_context}`, `{status_effects}`, `{inventory}`, `{equipment}`, `{skills}`, `{quest}`, `{last_actions}`, `{story_so_far}` |
| `equipment.txt` | `compile_equipment()` | `{equipment}`, `{user_input}` |
| `skills.txt` | `compile_skills()` | `{skills}`, `{user_input}` |
| `config.txt` | `compile_config()` | `{character_name}`, `{difficulty}`, `{playstyle}`, `{user_input}` |
| `ask.txt` | `compile_ask()` | `{state_context}`, `{user_input}` |
