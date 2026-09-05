# Framework Architecture & TUI Design Plan

## 1. Look and Feel (The Interface)

The goal is to create a rich, persistent terminal application that feels like a modern evolution of classic text adventures. To keep the interface uncluttered and grounded, the UI will utilize an earthy, off-white color scheme, avoiding the harsh neon greens typically associated with terminal output. 

### TUI Layout Map
The screen will be divided into persistent panes using a CSS-like grid system:

* **Title Bar (Top):** Fixed header with game title "AETHERLOOM"
* **Main Narrative Pane (Left, 70% width):** A continuous scrolling log of the story and system events. This pane handles text streaming from Gemma 4.
* **State & Character Pane (Right, 30% width):** * *Top:* Vitals (Health, Mana/Stamina, Current Status Effects).
    * *Middle:* Inventory & Active Equipment.
    * *Bottom:* Framework Metadata (Current Difficulty Level, Active Playstyle modifiers, current Context Token usage).
* **Command Line (Bottom, 100% width):** The input prompt for the player (`>` or `[1-4]`), clearly separated from the narrative text by a thin, clean line.
* ~~**Visual Anchor (Top Center/Left):** A dedicated, fixed-height pane for ASCII art representations of the current room or encounter, generated via a quantized image-to-text pipeline.~~ *(Deferred - optional)*

## 2. Underlying Technologies

To maintain a highly flexible architecture that can handle both the synchronous UI loop and asynchronous LLM generation, the tech stack requires precise boundaries.

* **TUI Framework:** `Textual` (Python). It provides an asynchronous, React-like component architecture for the terminal. It handles CSS-like styling in the terminal, allowing for precise control over the earthy/off-white palette and clean layout lines.
* **LLM Orchestration:** * `vLLM` or `llama.cpp` (via `llama-cpp-python`): For optimal local inference speed and modular VRAM management, especially when swapping between different 4-bit quantized versions of Gemma 4.
    * `Instructor` or `Outlines`: Essential for forcing the LLM to output syntactically perfect structural JSON alongside the narrative text. This is critical for updating the state manager reliably.
* ~~**Image Pipeline (Optional):** `sd-turbo` piped into `jp2a` for high-speed, localized ASCII art generation without blocking the main story generation thread.~~ *(Deferred)*

## 3. High-Level Architecture (The Scaffolding)

The system is decoupled. The UI knows nothing about the LLM; it only reads from and writes to the State Manager.

### Core Modules

1.  **State Manager (`state.py`)**: The source of truth. Uses Pydantic models to strictly define the `CharacterSheet`, `WorldState`, and `FrameworkConfig`. 
2.  **Prompt Compiler (`compiler.py`)**: Responsible for injecting the State Manager's JSON payloads into Gemma's context window seamlessly. It wraps user input with the necessary system instructions to enforce the active difficulty and playstyle.
3.  **LLM Engine (`engine.py`)**: An abstraction class. It receives the compiled prompt, streams text back to the UI, and returns a secondary JSON object detailing any state changes (e.g., `"health_change": -10`, `"inventory_added": "Iron Key"`).
4.  **UI Controller (`app.py`)**: The Textual application that binds variables to the screen and listens for keyboard events.

## 4. Initial Directory Scaffolding

```text
rpg_framework/
│
├── core/
│   ├── engine.py         # LLM interaction abstraction (vLLM/llama.cpp)
│   ├── compiler.py       # Prompt engineering and injection logic
│   ├── schema.py         # Pydantic models (Character, Inventory, Difficulty)
│   └── state.py          # State Manager (holds active session data)
│
├── tui/
│   ├── app.py            # Main Textual application class
│   ├── layout.tcss       # Textual CSS for the earthy/minimalist aesthetic
│   └── widgets/          # Reusable TUI components
│       ├── narrative.py  # Streaming text box
│       ├── stat_pane.py  # Character sheet display
│       └── prompt.py     # Input handler
│
├── assets/
│   └── system_prompts/   # Base framework instructions for Gemma
│
└── main.py               # Entry point
```

## 5. Implementation Progress

### Completed
- [x] Define the Schema: Pydantic models in `schema.py` (CharacterSheet, WorldState, FrameworkConfig, GameState, StateDelta)
- [x] State Manager: `state.py` with `apply_delta()` and `get_state()`
- [x] Prompt Compiler: `compiler.py` with system prompt template and state injection
- [x] LLM Engine (Mock): `engine.py` with mock streaming response
- [x] UI Layout: `app.py` with `compose()` - title, narrative pane, stat pane, prompt input
- [x] UI Styling: `layout.tcss` with earthy off-white color scheme
- [x] Widgets: `NarrativePane` (RichLog), `StatPane` (render widget), `PromptInput` (Input)
- [x] Virtual environment set up with Textual + Pydantic
- [x] Wire the Engine: Prompt input → compiler → MLX engine → state manager → UI update
- [x] LLM Engine: Connected to MLX server (OpenAI-compatible API)
- [x] Player input handling (Enter key triggers generation)

### In Progress
- [x] Test with real MLX server (gemma-4-31b-it-4bit on Mac)
- [x] Add streaming narrative (token-by-token display instead of wait-for-all)
- [x] Add OpenRouter as a provider (presets, key resolution, fallback models)
- [ ] **Play a real OpenRouter turn.** Only the failure paths are tested. Until a
      turn completes, treat OpenRouter as unverified rather than at parity with
      MLX/DeepSeek — especially whether these models honor the `---JSON---`
      two-part prompt format. See `docs/openrouter.md`
- [ ] Compare 2-3 OpenRouter models on the same save for narrative quality
- [ ] Add difficulty/playstyle configuration UI
- [ ] Add image pipeline (optional ASCII art pane)

### Next Steps
1. ~~**Test with MLX Server**~~ *(Done — tuning prompts/fine-tuning)*
2. ~~**Streaming Narrative**~~ *(Done — 3 lines in app.py)*
3. **Configuration UI**: Add difficulty/playstyle selection screens
4. **Image Pipeline** (Optional): Add ASCII art generation for visual anchor pane
