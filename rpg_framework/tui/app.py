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
        self.current_slot = "autosave"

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
        self.state_manager.save(self.current_slot)
        self.exit()

    def _set_status(self, text: str):
        self.query_one("#status", Static).update(text)

    def on_actions_pane_action_selected(self, event: ActionsPane.ActionSelected) -> None:
        """Handle action selection."""
        event.stop()
        self.call_later(self._process_input, event.action)

    async def _process_input(self, user_input: str):
        """Process player input through the full pipeline."""
        if not user_input.strip():
            return

        narrative = self._get_narrative()
        prompt = self._get_prompt()
        narrative.write(f"[bold]> {user_input}[/bold]")
        prompt.value = ""

        stripped = user_input.strip()

        is_ask = stripped.startswith("/ask")
        if is_ask:
            saved_actions = list(self._get_actions().actions) if self._get_actions().actions else []
            compiled = self.compiler.compile_ask(self.state_manager.get_state(), stripped[len("/ask"):].strip())

        if not is_ask:
            self._get_actions().set_actions([])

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
            narrative.add_system_event("  [bold]/ask [question][/bold] [dim]— ask about your surroundings[/dim]")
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
            slot = stripped[len("/save"):].strip()
            if slot:
                self.state_manager.save(slot)
                narrative.add_system_event(f"[dim]Saved as \"{slot}\"[/dim]")
            else:
                self.state_manager.save(self.current_slot)
                narrative.add_system_event(f"[dim]Saved (\"{self.current_slot}\")[/dim]")
            return
        elif stripped.startswith("/load"):
            slot = stripped[len("/load"):].strip()
            try:
                self.state_manager.load(slot)
                self.current_slot = slot
                state = self.state_manager.get_state()
                narrative.replay_history(state)
                if state.world.last_actions:
                    self._get_actions().set_actions(state.world.last_actions)
                narrative.add_system_event(f"[dim]Loaded \"{slot}\" — continuing[/dim]")
                self._update_stats()
            except FileNotFoundError:
                narrative.add_system_event(f"[dim italic]Save \"{slot}\" not found.[/dim italic]")
            return
        elif stripped == "/stories":
            saves = self.state_manager.list_saves()
            if saves:
                narrative.add_system_event("[bold]Saved stories:[/bold]")
                for slot, mtime in saves:
                    marker = "  \u25b6" if slot == self.current_slot else "   "
                    narrative.add_system_event(f"{marker} {slot}  ({mtime.strftime('%b %d %H:%M')})")
            else:
                narrative.add_system_event("[dim]No saved stories yet.[/dim]")
            return
        elif stripped.startswith("/delete"):
            slot = stripped[len("/delete"):].strip()
            self.state_manager.delete_save(slot)
            narrative.add_system_event(f"[dim]Deleted \"{slot}\"[/dim]")
            return
        elif stripped == "/new":
            self.current_slot = "autosave"
            self.state_manager.reset()
            narrative.clear()
            narrative.show_init_message()
            self._update_stats()
            narrative.add_system_event("[dim]Started a new story — autosave will overwrite on each turn.[/dim]")
            return
        elif stripped.startswith("/") and not is_ask:
            command_name = stripped.split()[0]
            narrative.add_system_event(f"[dim italic]Unknown command: {command_name}. Type /help for available commands.[/dim italic]")
            return
        elif not is_ask:
            compiled = self.compiler.compile(self.state_manager.get_state(), user_input)

        no_phrase = is_ask or any(
            stripped.startswith(cmd)
            for cmd in ("/equipment", "/skills", "/difficulty", "/playstyle", "/name")
        )

        if is_ask:
            self._set_status("[dim]\u2753 Answering...[/dim]")
        elif no_phrase:
            self._set_status("[dim]\u2699 Applying change...[/dim]")
        else:
            self._set_status("[dim]\u2726 Weaving the story...[/dim]")

        thinking_buffer = ""
        last_error = None
        try:
            for attempt in range(3):
                streamed_narrative = False
                try:
                    if not no_phrase:
                        thinking_phrase = random.choice(THINKING_PHRASES)
                        narrative.add_system_event(f"[dim]{thinking_phrase}[/dim]")
                    async for chunk in self.engine.generate(compiled):
                        if "thinking" in chunk:
                            thinking_buffer += chunk["thinking"]
                        elif "narrative" in chunk:
                            narrative.add_narrative(chunk["narrative"])
                            streamed_narrative = True
                        elif "delta" in chunk:
                            narrative.flush_thinking()
                            narrative.flush_narrative()
                            delta = chunk["delta"]
                            if thinking_buffer:
                                narrative.add_system_event(f"[dim]Thought: {thinking_buffer}[/dim]")
                            if not streamed_narrative and delta.narrative:
                                narrative.add_narrative(delta.narrative)
                                narrative.flush_narrative()
                            self.state_manager.apply_delta(delta)
                            self._update_stats()
                            if delta.location_change and not is_ask:
                                narrative.add_location_header(delta.location_change)
                            if not is_ask:
                                narrative.add_turn_separator()
                            if delta.actions and not is_ask:
                                self._get_actions().set_actions(delta.actions)
                            self.state_manager.save(self.current_slot)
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
            if is_ask and saved_actions:
                self._get_actions().set_actions(saved_actions)
            self._set_status(self.STATUS_IDLE)
