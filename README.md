# Aetherloom

Aetherloom is a terminal-based (TUI) roleplaying game narrated by an LLM that interprets your actions, advances the story, and tracks your character's state in real time.

It talks to any OpenAI-compatible endpoint. The default is [OpenRouter](docs/openrouter.md), which reaches a wide range of models — several of them free — through one key. A local MLX server still works if you prefer to keep everything on your own hardware; the trade is creative range for privacy.

> OpenRouter is verified: real turns on `minimax/minimax-m3`,
> `deepseek/deepseek-v4-flash`, `qwen/qwen3.7-flash` and the default
> `z-ai/glm-5.3-flash`. See
> [docs/openrouter.md](docs/openrouter.md#verification-status) for what each
> model does with the reasoning setting — they do not agree.

![Aetherloom screenshot placeholder]

## Features

- **LLM-driven narrative** — Every action, encounter, and description is generated on the fly. The story adapts to your choices, not a script.
- **Suggested actions** — Each turn the LLM suggests 3-5 moves. Navigate with `↑`/`↓` arrows and press `Enter` to pick one. Or type anything you want.
- **Character state tracking** — Health, mana, stamina, XP, inventory, equipment, skills, status effects, and active quests persist across turns. The LLM updates them automatically.
- **Thinking/reasoning display** — When the LLM "thinks" about your action (e.g., deeper reasoning tokens), that thinking is shown in the narrative log.
- **Earthy terminal UI** — Clean, off-white/sepia color scheme. No harsh neon greens.
- **Cancellable** — `Ctrl+Q` quits immediately, even during LLM generation.
- **Take back a turn** — `/undo` reverts the last turn, `/reroll` reverts it and plays the same input again for a different telling. Up to 10 turns back, within a session.
- **Pick your model** — OpenRouter, DeepSeek, or a local MLX server, switchable from the Settings screen without restarting. Fall back automatically when a free model is rate limited.

## Requirements

- macOS or Linux
- Python 3.12+
- An OpenRouter API key ([how to set it](docs/openrouter.md#setting-the-key)) — or, for local play, an MLX-compatible LLM server on your network and a Mac with Apple Silicon

## Quick Start

```bash
git clone <repo>
cd aetherloom
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
./run.sh
```

For development (with a debug log tail window):

```bash
./run.sh --dev
```

## Configuration

Provider, model, key, and temperature all live in the Settings screen and are saved
to `~/.aetherloom/config.json`. The default is OpenRouter with
`z-ai/glm-5.3-flash` at `minimal` reasoning — about $0.011 per 100 turns.

Leave the API key field blank to keep the key out of that file — it is then read
from `OPENROUTER_API_KEY`, or from the macOS keychain service
`aetherloom/openrouter`. See [docs/openrouter.md](docs/openrouter.md) for model
choices, what a turn actually costs, and how to compare models against the same
save.

## Project Structure

```
├── rpg_framework/
│   ├── core/              # Game engine (LLM, state, schema)
│   ├── tui/               # Terminal UI (Textual app + widgets)
│   └── assets/            # Static resources (system prompts)
├── docs/                  # Documentation & plans
└── run.sh                 # Launch script
```

## License

MIT
