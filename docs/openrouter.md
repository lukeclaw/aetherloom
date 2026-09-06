# OpenRouter provider

Aetherloom talks to any OpenAI-compatible `/chat/completions` endpoint. OpenRouter
is the default because it puts a large range of models behind one key and one URL,
including several that cost nothing.

## Verification status

**As of 2026-09-05, no OpenRouter turn has been played end to end.** Treat
feature parity with the MLX and DeepSeek paths as unproven until someone does.

Verified against live OpenRouter responses:

- a bad key returns `401 from <model>: User not found.` after a single attempt
- a missing key fails before any network call, naming all three key locations
- error bodies are parsed for their message rather than surfacing a bare status

Not exercised at all:

- **Prompt-format compliance**, the likeliest thing to break. `main.txt` asks for
  a two-part reply split by exactly one `---JSON---` line, with the narrative
  repeated verbatim inside the JSON. DeepSeek complies; nothing says a MiniMax,
  GLM, or Gemma model will. `_extract_json` and the missing-`narrative` fallback
  in `openai_compatible.py` have never run against these models' output.
- Streaming: OpenRouter's SSE framing, including `: OPENROUTER PROCESSING`
  keepalive comments, and the `reasoning` delta key that feeds the thinking pane.
- The `models` fallback array actually routing to a second model.
- The mid-stream `{"error": ...}` shape inside a 200 response — handled from the
  documented shape, never seen in practice here.
- 429 handling on a rate-limited `:free` model.

If a turn comes back with an empty narrative or no state change, read
`~/.aetherloom_debug.log` first: `[RAW LLM OUTPUT]` shows whether the model
honored the format, and `[EXTRACTED JSON]` shows what survived parsing.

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

`llm_reasoning_effort` defaults to `"none"`, which asks OpenRouter to stop the
model generating reasoning tokens at all. A turn of narration has no correct
answer to converge on — a first-glance telling is as good as a reconsidered
one — so thinking mostly buys latency and output tokens.

| Value | Effect |
|---|---|
| `none` (default) | No reasoning tokens generated |
| `minimal` / `low` / `medium` / `high` | Progressively more reasoning |
| `""` (empty) | Field omitted; the model's own default applies |

Set it in Settings under "Reasoning (OpenRouter)". It is sent only to
OpenRouter — DeepSeek and MLX servers reject the unknown field.

Two caveats. OpenRouter documents `effort` as supported by OpenAI and Grok
models, with Gemini, Anthropic and some Qwen models taking a `max_tokens`
budget instead, so `none` may not reach every model. And a few models reason
unconditionally and cannot be turned off. If thinking blocks keep appearing
with this set to `none`, that model is one of them — switch models rather
than fighting the setting.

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
