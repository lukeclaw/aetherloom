# Framework Architecture & TUI Design Plan

## 1. Look and Feel (The Interface)

The goal is to create a rich, persistent terminal application that feels like a modern evolution of classic text adventures. To keep the interface uncluttered and grounded, the UI will utilize an earthy, off-white color scheme, avoiding the harsh neon greens typically associated with terminal output. 

### TUI Layout Map
The screen will be divided into persistent panes using a CSS-like grid system:

* **Main Narrative Pane (Left, 70% width):** A continuous scrolling log of the story and system events. This pane handles text streaming from Gemma 4.
* **State & Character Pane (Right, 30% width):** * *Top:* Vitals (Health, Mana/Stamina, Current Status Effects).
    * *Middle:* Inventory & Active Equipment.
    * *Bottom:* Framework Metadata (Current Difficulty Level, Active Playstyle modifiers, current Context Token usage).
* **Visual Anchor (Top Center/Left):** A dedicated, fixed-height pane for ASCII art representations of the current room or encounter, generated via a quantized image-to-text pipeline.
* **Command Line (Bottom, 100% width):** The input prompt for the player (`>` or `[1-4]`), clearly separated from the narrative text by a thin, clean line.

## 2. Underlying Technologies

To maintain a highly flexible architecture that can handle both the synchronous UI loop and asynchronous LLM generation, the tech stack requires precise boundaries.

* **TUI Framework:** `Textual` (Python). It provides an asynchronous, React-like component architecture for the terminal. It handles CSS-like styling in the terminal, allowing for precise control over the earthy/off-white palette and clean layout lines.
* **LLM Orchestration:** * `vLLM` or `llama.cpp` (via `llama-cpp-python`): For optimal local inference speed and modular VRAM management, especially when swapping between different 4-bit quantized versions of Gemma 4.
    * `Instructor` or `Outlines`: Essential for forcing the LLM to output syntactically perfect structural JSON alongside the narrative text. This is critical for updating the state manager reliably.
* **Image Pipeline (Optional):** `sd-turbo` piped into `jp2a` for high-speed, localized ASCII art generation without blocking the main story generation thread.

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

## 5. Next Steps for Implementation

1. Define the Schema: Write the Pydantic models in schema.py first. This defines the exact shape of the data Gemma must interact with.
2. Mock the UI: Build app.py with Textual using dummy data to finalize the layout and color scheme.
3. Wire the Engine: Implement engine.py using a lightweight local model first to ensure the structured JSON outputs parse correctly before loading in the heavy Gemma 4 models.
