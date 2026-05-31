from textual.app import App as TextualApp
from textual.containers import Container
from textual.widgets import Static
import asyncio
import random

import aiohttp

from rpg_framework.core.compiler import PromptCompiler
from rpg_framework.core.engine import LLMEngine
from rpg_framework.core.state import StateManager
from rpg_framework.tui.widgets.narrative import NarrativePane
from rpg_framework.tui.widgets.prompt import PromptInput
from rpg_framework.tui.widgets.stat_pane import StatPane
from rpg_framework.tui.widgets.actions import ActionsPane
from rpg_framework.tui.screens.title import TitleScreen


THINKING_PHRASES = [
    "The wind is whispering your story...",
    "Ancient spirits are watching...",
    "Fate is being woven...",
    "Nanobots are crafting...",
    "Synthesizing your trek...",
    "Quantum processors computing...",
    "Weaving possibilities...",
    "Charting your course...",
    "Reality is shifting...",
    "The void contemplates...",
    "Threads of destiny align...",
    "Silicon dreams crystallizing...",
    "Echoes ripple through time...",
    "Consensus emerges from chaos...",
    "Your tale takes shape...",
]


class App(TextualApp):
    """Main Textual application for the RPG framework."""

    CSS_PATH = "layout.tcss"

    def __init__(self):
        super().__init__()
        self.state_manager = StateManager()
        self.compiler = PromptCompiler()
        self.engine = LLMEngine()

    STATUS_IDLE = "[dim]\u25cb Waiting for input[/dim]"

    def compose(self):
        yield Static("AETHERLOOM", id="title")
        yield Static(self.STATUS_IDLE, id="status")
        with Container(id="content"):
            yield NarrativePane(id="narrative")
            yield StatPane(id="stats")
        yield ActionsPane(id="actions")
        yield PromptInput(id="prompt")

    def on_mount(self):
        self.set_timer(1, self._update_stats)
        self._update_stats()
        self.push_screen(TitleScreen())

    def _update_stats(self):
        stat_pane = self.query_one("#stats", StatPane)
        stat_pane.update_state(self.state_manager.get_state())

    def _get_narrative(self) -> NarrativePane:
        return self.query_one("#narrative", NarrativePane)

    def _get_prompt(self) -> PromptInput:
        return self.query_one("#prompt", PromptInput)

    def _get_actions(self) -> ActionsPane:
        return self.query_one("#actions", ActionsPane)

    def action_quit(self) -> None:
        self.engine.cancel()
        self.exit()

    def _set_status(self, text: str):
        self.query_one("#status", Static).update(text)

    def _archive_story(self):
        import time as _time
        save_dir = self.state_manager.SAVE_DIR
        autosave = save_dir / "autosave.json"
        if autosave.exists():
            ts = _time.strftime("%Y%m%d-%H%M%S")
            autosave.rename(save_dir / f"story-{ts}.json")
        for f in sorted(save_dir.glob("autosave-*.json")):
            f.unlink()

    def on_actions_pane_action_selected(self, event: ActionsPane.ActionSelected) -> None:
        """Handle action selection."""
        event.stop()
        self.call_later(self._process_input, event.action)

    async def _process_input(self, user_input: str):
        """Process player input through the full pipeline."""
        if not user_input.strip():
            return

        self._get_actions().set_actions([])

        narrative = self._get_narrative()
        prompt = self._get_prompt()

        narrative.add_system_event(f"> {user_input}")
        prompt.value = ""

        stripped = user_input.strip()
        if stripped in ("/", "/help"):
            narrative.add_system_event("[bold]Available commands:[/bold]")
            narrative.add_system_event("  [bold]/equipment[/bold] [dim]— manage gear (equip/unequip)[/dim]")
            narrative.add_system_event("  [bold]/skills[/bold] [dim]— learn or manage skills[/dim]")
            narrative.add_system_event("  [bold]/difficulty[/bold] [dim]— change game difficulty[/dim]")
            narrative.add_system_event("  [bold]/playstyle[/bold] [dim]— change playstyle[/dim]")
            narrative.add_system_event("  [bold]/name[/bold] [dim]— rename your character[/dim]")
            narrative.add_system_event("  [bold]/save [slot][/bold] [dim]— save current story[/dim]")
            narrative.add_system_event("  [bold]/load [slot][/bold] [dim]— load a saved story[/dim]")
            narrative.add_system_event("  [bold]/stories[/bold] [dim]— list saved stories[/dim]")
            narrative.add_system_event("  [bold]/delete [slot][/bold] [dim]— delete a save[/dim]")
            narrative.add_system_event("  [bold]/new[/bold] [dim]— start a new story[/dim]")
            narrative.add_system_event("  [dim]Or just type anything to play naturally.[/dim]")
            return

        if stripped.startswith("/equipment"):
            command = stripped[len("/equipment"):].strip()
            compiled = self.compiler.compile_equipment(self.state_manager.get_state(), command)
            narrative.add_system_event("[dim]Managing equipment...[/dim]")
        elif stripped.startswith("/skills"):
            command = stripped[len("/skills"):].strip()
            compiled = self.compiler.compile_skills(self.state_manager.get_state(), command)
            narrative.add_system_event("[dim]Managing skills...[/dim]")
        elif stripped.startswith(("/difficulty", "/playstyle", "/name")):
            command = stripped[len(stripped.split()[0]):].strip()
            compiled = self.compiler.compile_config(self.state_manager.get_state(), command)
            narrative.add_system_event("[dim]Updating configuration...[/dim]")
        elif stripped.startswith("/save"):
            slot = stripped[len("/save"):].strip() or "main"
            self.state_manager.save(slot)
            narrative.add_system_event(f"[dim]Saved as \"{slot}\"[/dim]")
            return
        elif stripped.startswith("/load"):
            slot = stripped[len("/load"):].strip()
            try:
                self.state_manager.load(slot)
                state = self.state_manager.get_state()
                narrative.replay_history(state)
                if state.world.last_actions:
                    self._get_actions().set_actions(state.world.last_actions)
                narrative.add_system_event(f"[dim]Loaded \"{slot}\"[/dim]")
                self._update_stats()
            except FileNotFoundError:
                narrative.add_system_event(f"[dim italic]Save \"{slot}\" not found.[/dim italic]")
            return
        elif stripped == "/stories":
            saves = self.state_manager.list_saves()
            if saves:
                narrative.add_system_event("[bold]Saved stories:[/bold]")
                for slot, mtime in saves:
                    label = slot
                    if slot == "autosave":
                        label = "autosave  (current)"
                    narrative.add_system_event(f"  {label}  ({mtime.strftime('%b %d %H:%M')})")
            else:
                narrative.add_system_event("[dim]No saved stories yet.[/dim]")
            return
        elif stripped.startswith("/delete"):
            slot = stripped[len("/delete"):].strip()
            self.state_manager.delete_save(slot)
            narrative.add_system_event(f"[dim]Deleted \"{slot}\"[/dim]")
            return
        elif stripped == "/new":
            self._archive_story()
            self.state_manager.reset()
            narrative.clear()
            narrative.show_init_message()
            self._update_stats()
            narrative.add_system_event("[dim]Started a new story.[/dim]")
            return
        elif stripped.startswith("/"):
            command_name = stripped.split()[0]
            narrative.add_system_event(f"[dim italic]Unknown command: {command_name}. Type /help for available commands.[/dim italic]")
            return
        else:
            compiled = self.compiler.compile(self.state_manager.get_state(), user_input)

        is_config = any(
            stripped.startswith(cmd)
            for cmd in ("/equipment", "/skills", "/difficulty", "/playstyle", "/name")
        )

        if is_config:
            self._set_status("[dim]\u2699 Applying change...[/dim]")
        else:
            self._set_status("[dim]\u2726 Weaving the story...[/dim]")

        thinking_buffer = ""
        last_error = None
        try:
            for attempt in range(3):
                try:
                    if not is_config:
                        thinking_phrase = random.choice(THINKING_PHRASES)
                        narrative.add_system_event(f"[dim]{thinking_phrase}[/dim]")
                    async for chunk in self.engine.generate(compiled):
                        if "thinking" in chunk:
                            thinking_buffer += chunk["thinking"]
                        elif "delta" in chunk:
                            narrative.flush_thinking()
                            delta = chunk["delta"]
                            if thinking_buffer:
                                narrative.add_system_event(f"[dim]Thought: {thinking_buffer}[/dim]")
                            if delta.narrative:
                                narrative.add_narrative(delta.narrative)
                                narrative.flush_narrative()
                            self.state_manager.apply_delta(delta)
                            self._update_stats()
                            if delta.actions:
                                self._get_actions().set_actions(delta.actions)
                            turn = self.state_manager.state.world.turn_count
                            self.state_manager.save("autosave")
                            self.state_manager.save(f"autosave-{turn:04d}")
                    break
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
                    last_error = e
                    narrative._thinking_buffer = ""
                    narrative._narrative_buffer = ""
                    if attempt < 2:
                        delay = 2 * (attempt + 1)
                        self._set_status(f"[dim italic]\u27f3 Retrying in {delay}s...[/dim italic]")
                        narrative.add_system_event(f"[dim italic]Connection failed — retrying in {delay}s...[/dim italic]")
                        await asyncio.sleep(delay)
                    else:
                        self._set_status("[bold red]\u2716 Connection failed[/bold red]")
                        narrative.add_system_event(f"[bold red]Failed to reach LLM after 3 attempts.[/bold red]")
                        if thinking_buffer:
                            narrative.add_system_event(f"[dim]Partial thought: {thinking_buffer}[/dim]")
        finally:
            self._set_status(self.STATUS_IDLE)
