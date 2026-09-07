# Prompt profiles

The main system prompt comes in two versions, chosen by `prompt_profile` in
`~/.aetherloom/config.json` or the Settings screen.

| Profile | Template | Size | For |
|---|---|---|---|
| `lean` (default) | `main_lean.txt` | ~2,600 chars | Capable hosted models |
| `full` | `main.txt` | ~5,900 chars | Small local models |

Both carry the same state block, the same `---JSON---` two-part contract and
the same field names. They are interchangeable mid-story — the profile affects
only what is sent, never what is saved.

## What `lean` drops

- **The worked example.** `full` includes a complete goblin-camp scene with its
  JSON, about a quarter of the whole prompt.
- **Per-field prose.** `full` explains each field in a sentence or two; `lean`
  lists them under four headings — integers, strings, incremental, full
  replacement.
- **The duplicated narrative.** `full` asks the model to write the story, then
  repeat it verbatim inside the JSON. That roughly doubled the output tokens
  spent on prose. Since the engine started streaming, what it streamed is what
  gets recorded, so the JSON copy is dead weight. `lean` says "Do not repeat
  the narrative here."

That last one means `lean` is cheaper on both sides of the request, not just
the prompt.

## Which to use

Small local models need the contract spelled out and an example to copy, or
they drift out of the two-part format and the game stops seeing state changes.
Larger hosted models generally do not, and a 2,500-character field reference
competing with the creative task can make the prose more mechanical.

If a model starts producing turns where nothing changes — no damage, no items,
no new location — switch to `full` before blaming the model.

## Checking whether a model holds the contract

`rpg_framework/check_prompt.py` reads `~/.aetherloom_debug.log`, which records
the raw output and extracted JSON of every turn:

```bash
python3 rpg_framework/check_prompt.py
```

It reports, per turn, whether the delimiter appeared exactly once, whether a
JSON object parsed, and which fields came back — plus totals. Play ten turns on
a profile and run it. A model that is coping will parse every turn and return
`actions` every turn; one that is struggling drops the delimiter or returns
empty objects.
