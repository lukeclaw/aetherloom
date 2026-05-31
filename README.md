# Aetherloom

Aetherloom is a terminal-based (TUI) roleplaying game powered by a local LLM. It runs entirely on your machine — no cloud, no subscription, no internet required. The game is narrated by an LLM (Gemma 4 via MLX on macOS) that interprets your actions, advances the story, and tracks your character's state in real time.

![Aetherloom screenshot placeholder]

## Features

- **LLM-driven narrative** — Every action, encounter, and description is generated on the fly by a local LLM. The story adapts to your choices, not a script.
- **Suggested actions** — Each turn the LLM suggests 3-5 moves. Navigate with `↑`/`↓` arrows and press `Enter` to pick one. Or type anything you want.
- **Character state tracking** — Health, mana, stamina, XP, inventory, equipment, skills, status effects, and active quests persist across turns. The LLM updates them automatically.
- **Thinking/reasoning display** — When the LLM "thinks" about your action (e.g., deeper reasoning tokens), that thinking is shown in the narrative log.
- **Earthy terminal UI** — Clean, off-white/sepia color scheme. No harsh neon greens.
- **Cancellable** — `Ctrl+Q` quits immediately, even during LLM generation.
- **Local & private** — Everything runs on your hardware via MLX. No data leaves your machine.

## Requirements

- macOS with Apple Silicon (for MLX)
- Python 3.12+
- An MLX-compatible LLM server running on your network (default: `http://10.0.0.18:8080/v1`)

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

The LLM endpoint defaults to `http://10.0.0.18:8080/v1` with model `mlx-community/gemma-4-31b-it-4bit`. Edit `rpg_framework/core/engine.py` to change the URL, API key, or model.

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
