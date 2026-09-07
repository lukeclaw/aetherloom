# OpenRouter provider

Aetherloom talks to any OpenAI-compatible `/chat/completions` endpoint. OpenRouter
is the default because it puts a large range of models behind one key and one URL,
including several that cost nothing.

## Verification status

**OpenRouter works.** `minimax/minimax-m3` has played real turns, checked with
`rpg_framework/check_prompt.py` against the debug log:

    3 turns
      delimiter exactly once : 3/3
      JSON object parsed     : 3/3
      returned actions       : 3/3
      last model             : requested=minimax/minimax-m3 served=minimax/minimax-m3

So the two-part `---JSON---` contract — the thing most likely to break on a
model the prompt was not tuned against — holds on this model. The key facts
ledger also fired on all three turns, which had never been observed before.

Still unverified in practice:

- **Streaming against a live OpenRouter response.** The incremental emit is
  verified against a local SSE server (first narrative event at 0.00s of a
  1.44s stream, no delimiter or JSON leaked), but not yet against the real API.
- **`reasoning: {"effort": "none"}`** actually suppressing reasoning on
  minimax-m3.
- **The `lean` prompt profile**, which is now the default. See
  [prompts.md](prompts.md) — if turns stop producing state changes, switch to
  `full` and re-run the checker.
- **The `models` fallback array** routing to a second model.
- 429 handling on a rate-limited `:free` model.

Error handling was verified separately against live responses: a bad key
returns `401 from <model>: User not found.` after a single attempt, and a
missing key fails before any network call.

## Setting the key

The key is looked up in this order, and the first hit wins:

1. `llm_api_key` in `~/.aetherloom/config.json` (whatever you typed in Settings)
2. the `OPENROUTER_API_KEY` environment variable
3. the macOS keychain, service `aetherloom/openrouter`

Leave the Settings field blank to keep the key out of `config.json`. To use the
keychain:

```sh
security add-generic-password -a "$USER" -s aetherloom/openrouter -U -w
```

With no key anywhere, the first turn fails immediately with a message saying so,
rather than retrying three times against a 401.

## Cost per turn

The prompt is bounded: the template is about 6 KB and only the last three turns of
story are included, so a turn sends roughly 2,500 input tokens and gets back
roughly 500. That works out to, per 100 turns:

| Model | $/M in | $/M out | ~100 turns |
|---|---|---|---|
| `z-ai/glm-5.2:free` | 0 | 0 | free |
| `minimax/minimax-m3:free` | 0 | 0 | free |
| `z-ai/glm-5.3-flash` | 0.07 | 0.25 | $0.03 |
| `deepseek/deepseek-v4-flash` | 0.08 | 0.17 | $0.03 |
| `minimax/minimax-m3` | 0.30 | 1.20 | $0.14 |
| `mistralai/mistral-large-2512` | 0.50 | 1.50 | $0.20 |
| `deepseek/deepseek-v4-pro` | 0.83 | 1.66 | $0.29 |

Prices were read from the OpenRouter catalog on 2026-09-05 and do change. A long
session costs cents, so pick on writing quality, not price.

## Free models, honestly

The `:free` variants are real and good, with two caveats. They are rate limited,
so a fast run of turns can hit a 429; and OpenRouter's free tier may use prompts
for training, which matters if the story goes somewhere you would rather keep
private. The paid tiers above are cheap enough that this is a genuine choice
rather than a compromise.

## Reasoning

`llm_reasoning_effort` defaults to `"minimal"`, the lowest setting every
measured endpoint accepts. `"none"` asks OpenRouter to stop reasoning
generation entirely, but some endpoints reject it outright (see below), and on
the models measured `minimal` already returned no reasoning at all — so it
gets the same result without the failure mode. A turn of narration has no correct
answer to converge on — a first-glance telling is as good as a reconsidered
one — so thinking mostly buys latency and output tokens.

| Value | Effect |
|---|---|
| `none` | No reasoning tokens generated — rejected by some endpoints |
| `minimal` (default) / `low` / `medium` / `high` | Progressively more reasoning |
| `""` (empty) | Field omitted; the model's own default applies |

Set it in Settings under "Reasoning (OpenRouter)". It is sent only to
OpenRouter — DeepSeek and MLX servers reject the unknown field.

`llm_reasoning_max_tokens`, when above zero, sends a token budget
(`{"max_tokens": N}`) instead of an effort level. Some endpoints take one and
not the other.

### Models that refuse to stop reasoning

Some endpoints reject `effort: "none"` outright rather than ignoring it:

    400 from z-ai/glm-5.3-flash: Reasoning is mandatory for this endpoint
    and cannot be disabled.

That is a hard failure, not a degraded turn — the model cannot be used at all
with the shipped default. Measured on `z-ai/glm-5.3-flash`, one turn each:

| Setting | Result | Reasoning returned |
|---|---|---|
| `effort: none` | **rejected, 400** | — |
| `effort: minimal` | ok, 7.2s | 0 chars |
| `effort: low` | ok, 6.6s | 0 chars |
| `max_tokens: 128` | ok, 6.0s | 0 chars |
| `max_tokens: 1024` | ok, 7.3s | 0 chars |

So `minimal` is the fix, and on this model it already returns no reasoning at
all — `none` bought nothing over `minimal` except the rejection.

Separately, `minimax/minimax-m3` accepts `effort: "none"` and then reasons
anyway — 5,625 characters across three turns. Accepting the setting and
honouring it are different things.

If a model errors with something about reasoning, set the effort to `minimal`.
If thinking blocks keep appearing despite `none`, the model is ignoring it;
change models rather than fighting the setting.

Note `{"exclude": true}` is a different thing: it hides reasoning from the
response while the model still generates it, so it costs the same time and
tokens. This setting uses `effort`, not `exclude`.

## Fallback models

`llm_fallback_models` in `config.json` is passed to OpenRouter as its `models`
array. If the primary model is down or rate limited, OpenRouter routes to the next
entry instead of failing the turn. This is most useful when the primary is a
`:free` model:

```json
"llm_model": "z-ai/glm-5.2:free",
"llm_fallback_models": ["minimax/minimax-m3:free", "z-ai/glm-5.3-flash"]
```

The field is ignored by every other provider.

## Comparing models

`~/.aetherloom_debug.log` records the requested and actually-served model next to
the raw output of every turn:

```
[MODEL] requested=minimax/minimax-m3 served=minimax/minimax-m3
```

Switch models in Settings, replay a few turns from the same save, and read the log
side by side. `served` is the one that matters when a fallback fired.
