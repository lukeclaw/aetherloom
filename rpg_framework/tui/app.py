import json
import time

from pydantic import ValidationError
from rich.markup import escape
from textual.app import App as TextualApp
from textual.containers import Container, VerticalScroll
from textual.widgets import Static
import random

from rpg_framework.core.compiler import PromptCompiler
from rpg_framework.core.config import Settings
from rpg_framework.core.backends import create_llm_backend
from rpg_framework.core.backends.lens import LensImageBackend
from rpg_framework.core.schema import DifficultyLevel, Playstyle, Turn
from rpg_framework.core.service import GameService
from rpg_framework.core.state import StateManager, format_delta_summary
from rpg_framework.tui.widgets.narrative import NarrativePane
from rpg_framework.tui.widgets.prompt import PromptInput
from rpg_framework.tui.widgets.stat_pane import StatPane
from rpg_framework.tui.widgets.actions import ActionsPane
from rpg_framework.tui.screens.settings import SettingsScreen
from rpg_framework.tui.screens.title import TitleScreen


THINKING_PHRASES = [
    "The wind whispers what comes next...",
    "Fate turns a page...",
    "Weaving possibilities...",
    "Charting your course...",
    "Shadows lengthen as the scene shifts...",
    "Threads of consequence align...",
    "Echoes settle into silence...",
    "Your tale takes shape...",
    "The world holds its breath...",
]


class App(TextualApp):
    """Main Textual application for the RPG framework."""

    CSS_PATH = "layout.tcss"
    BINDINGS = [
        ("ctrl+s", "quick_save", "Save"),
        ("ctrl+z", "undo_turn", "Undo"),
        ("ctrl+r", "reroll_turn", "Reroll"),
        ("f2", "open_settings", "Settings"),
    ]

    def __init__(self):
        super().__init__()
        self.settings = Settings.load()
        self.state_manager = StateManager()
        self.compiler = PromptCompiler()
        self.engine = create_llm_backend(self.settings)
        self.service = GameService(self.engine, self.settings)
        self.lens_backend = LensImageBackend(self.settings)
        self.current_slot = self.settings.autosave_slot
        self._last_failed_input: str | None = None
        self._query_start_time: float = 0.0
        self._timer_handle = None
        self._current_query_message = ""
        self._turn_in_progress = False

    STATUS_IDLE = "[dim]\u25cb Waiting for input[/dim]"

    def compose(self):
        yield Static("AETHERLOOM", id="title")
        yield Static(self.STATUS_IDLE, id="status")
        with Container(id="content"):
            yield NarrativePane(id="narrative")
            with VerticalScroll(id="stats"):
                yield StatPane(id="stat-content")
        yield ActionsPane(id="actions")
        yield PromptInput(id="prompt")
        yield Static(
            "Ctrl+S save  ·  Ctrl+Z undo  ·  Ctrl+R reroll  ·  F2 settings  ·  Ctrl+Q quit",
            id="keyhints",
        )

    def on_mount(self):
        self.set_timer(1, self._update_stats)
        self._update_stats()
        self.push_screen(TitleScreen())

    def _update_stats(self):
        stat_pane = self.query_one("#stat-content", StatPane)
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

    def action_quick_save(self) -> None:
        if len(self.screen_stack) == 1:
            self.call_later(self._process_input, "/save")

    def action_undo_turn(self) -> None:
        if len(self.screen_stack) == 1:
            self.call_later(self._process_input, "/undo")

    def action_reroll_turn(self) -> None:
        if len(self.screen_stack) == 1:
            self.call_later(self._process_input, "/reroll")

    def action_open_settings(self) -> None:
        if len(self.screen_stack) == 1:
            self.push_screen(SettingsScreen())

    def _set_status(self, text: str):
        self.query_one("#status", Static).update(text)

    def _redraw_after_rollback(self):
        """Rebuild the log, stats and actions after the state moved backwards."""
        state = self.state_manager.get_state()
        self._get_narrative().replay_history(state)
        self._get_actions().set_actions(state.world.last_actions)
        self._update_stats()

    def _reconfigure_engine(self):
        self.engine.cancel()
        self.engine = create_llm_backend(self.settings)
        self.service = GameService(self.engine, self.settings)
        self.lens_backend = LensImageBackend(self.settings)

    def _start_query_timer(self, message: str):
        self._query_start_time = time.monotonic()
        self._current_query_message = message
        if self._timer_handle is None:
            self._timer_handle = self.set_interval(0.1, self._tick_query_timer)

    def _tick_query_timer(self):
        if self._query_start_time > 0:
            elapsed = time.monotonic() - self._query_start_time
            self._set_status(f"[dim]\u29d6 {elapsed:.1f}s \u2014 {self._current_query_message}[/dim]")

    def _stop_query_timer(self):
        self._query_start_time = 0.0
        if self._timer_handle:
            self._timer_handle.stop()
            self._timer_handle = None

    def on_actions_pane_action_selected(self, event: ActionsPane.ActionSelected) -> None:
        """Handle action selection."""
        event.stop()
        if self._last_failed_input is not None and event.action == "\u21bb Retry connection":
            user_input = self._last_failed_input
            self._last_failed_input = None
            self.call_later(self._process_input, user_input)
            return
        self.call_later(self._process_input, event.action)

    async def _handle_showme(self, description: str = ""):
        """Generate an image via the LAN Lens server and open it.

        If no description is given, uses the last narrative from the LLM.
        """
        narrative = self._get_narrative()
        if not self.settings.lens_enabled:
            narrative.add_system_event("[dim italic]Lens image generation is disabled. Enable it in Settings.[/dim italic]")
            return

        # Resolve prompt: explicit description, or last narrative from LLM
        prompt = description.strip()
        if not prompt:
            turns = self.state_manager.get_state().world.turns
            if not turns or not turns[-1].narrative:
                narrative.add_system_event("[dim italic]No narrative to visualize yet. Try playing a turn first, or use /showme <description>.[/dim italic]")
                return
            prompt = turns[-1].narrative.strip()

        # Truncate overly long prompts (Lens encoders have context limits)
        if len(prompt) > 500:
            prompt = prompt[:497] + "..."

        self._start_query_timer("Generating image via Lens...")
        narrative.add_system_event(f"[dim]Showing: {escape(prompt[:120])}{'...' if len(prompt) > 120 else ''}[/dim]")

        try:
            image_bytes = await self.lens_backend.generate(prompt)
        except ConnectionError:
            self._stop_query_timer()
            narrative.add_system_event(f"[bold red]Lens model not loaded on server at {escape(self.settings.lens_base_url)}[/bold red]")
            narrative.add_system_event("[dim italic]Wait for the server to finish loading or check the URL in Settings.[/dim italic]")
            return
        except ValueError as e:
            self._stop_query_timer()
            narrative.add_system_event(f"[bold red]Lens server error: {escape(str(e))}[/bold red]")
            return
        except Exception as e:
            self._stop_query_timer()
            narrative.add_system_event(f"[bold red]Cannot reach Lens server at {escape(self.settings.lens_base_url)}[/bold red]")
            narrative.add_system_event(f"[dim italic]{escape(str(e))}[/dim italic]")
            return

        try:
            path = self.lens_backend.save_image(image_bytes, prompt)
        except OSError as e:
            self._stop_query_timer()
            narrative.add_system_event(f"[bold red]Failed to save image: {escape(str(e))}[/bold red]")
            return

        self._stop_query_timer()
        self._set_status(self.STATUS_IDLE)
        narrative.add_system_event(f"[dim]Image saved: {escape(str(path))}[/dim]")

        # Open the image on macOS
        import subprocess
        try:
            subprocess.Popen(["open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass  # opening is best-effort

    async def _process_input(self, user_input: str):
        """Run one turn at a time.

        Both Enter and an action selection reach this through call_later, so
        without a guard a second press started a second turn while the first
        was still streaming: two coroutines writing into the same pane, each
        applying its own delta and saving over the other. A turn can take the
        full llm_timeout, so this was easy to hit by accident.

        The prompt is left untouched when a turn is rejected, so whatever the
        player typed is still there to send again.
        """
        if not user_input.strip():
            return
        if self._turn_in_progress:
            self._get_narrative().add_system_event(
                "[dim italic]Still weaving the last turn — one moment.[/dim italic]"
            )
            return
        self._turn_in_progress = True
        try:
            await self._run_input(user_input)
        finally:
            self._turn_in_progress = False

    async def _run_input(self, user_input: str):
        """Process player input through the full pipeline."""
        self._stop_query_timer()
        self._last_failed_input = None

        narrative = self._get_narrative()
        prompt = self._get_prompt()
        narrative.add_player_input(user_input)
        prompt.value = ""

        stripped = user_input.strip()
        cmd_word = stripped.split()[0] if stripped.startswith("/") else ""

        is_ask = cmd_word == "/ask"
        is_config = cmd_word in ("/difficulty", "/playstyle", "/name")
        saved_actions = []

        if is_ask:
            question = stripped[len(cmd_word):].strip()
            if not question:
                narrative.add_system_event("[dim italic]Usage: /ask <question>[/dim italic]")
                return
            saved_actions = list(self._get_actions().actions) if self._get_actions().actions else []
            compiled = self.compiler.compile_ask(self.state_manager.get_state(), question)
        elif is_config:
            saved_actions = list(self._get_actions().actions) if self._get_actions().actions else []

        if not is_ask and not is_config and cmd_word not in ("/showme", "/settings", "/title", "/facts", "/inventory", "/stories", "/save", "/help", "/"):
            self._get_actions().set_actions([])

        if stripped in ("/", "/help"):
            narrative.add_system_event("[bold]Available commands:[/bold]")
            narrative.add_system_event("  [bold]/equipment[/bold] [dim]— manage gear (equip/unequip)[/dim]")
            narrative.add_system_event("  [bold]/skills[/bold] [dim]— learn or manage skills[/dim]")
            narrative.add_system_event("  [bold]/inventory[/bold] [dim]— list what you are carrying[/dim]")
            narrative.add_system_event("  [bold]/facts[/bold] [dim]— view all remembered journal facts[/dim]")
            narrative.add_system_event("  [bold]/difficulty <level>[/bold] [dim]— easy, normal, hard, hardcore[/dim]")
            narrative.add_system_event("  [bold]/playstyle <style>[/bold] [dim]— immersive_sim, narrative_driven, tactical, speed_run[/dim]")
            narrative.add_system_event("  [bold]/name <name>[/bold] [dim]— rename your character (instant)[/dim]")
            narrative.add_system_event("  [bold]/save [slot][/bold] [dim]— save current story[/dim]")
            narrative.add_system_event("  [bold]/load [slot][/bold] [dim]— load a saved story[/dim]")
            narrative.add_system_event("  [bold]/stories[/bold] [dim]— list saved stories[/dim]")
            narrative.add_system_event("  [bold]/delete [slot][/bold] [dim]— delete a save[/dim]")
            narrative.add_system_event("  [bold]/new[/bold] [dim]— start a new story[/dim]")
            narrative.add_system_event("  [bold]/reroll[/bold] [dim]— take back the last turn and play it again[/dim]")
            narrative.add_system_event("  [bold]/undo[/bold] [dim]— take back the last turn[/dim]")
            narrative.add_system_event("  [bold]/ask [question][/bold] [dim]— ask about your surroundings[/dim]")
            narrative.add_system_event("  [bold]/settings[/bold] [dim]— open LLM provider settings (or F2)[/dim]")
            narrative.add_system_event("  [bold]/title[/bold] [dim]— open the save browser / title screen[/dim]")
            narrative.add_system_event("  [bold]/showme [description][/bold] [dim]— visualize the scene via Lens[/dim]")
            narrative.add_system_event("  [dim]Or just type anything — or press 1–5 to pick a suggested action.[/dim]")
            return

        if cmd_word == "/settings":
            self.push_screen(SettingsScreen())
            return

        if cmd_word == "/title":
            self.push_screen(TitleScreen())
            return

        if cmd_word == "/facts":
            facts = self.state_manager.get_state().world.key_facts
            if facts:
                narrative.add_system_event(f"[bold]Journal ({len(facts)}):[/bold]")
                for fact in facts:
                    narrative.add_system_event(f"  [dim]–[/dim] {escape(fact)}")
            else:
                narrative.add_system_event("[dim]No journal facts recorded yet.[/dim]")
            return

        if cmd_word == "/showme":
            description = stripped[len("/showme"):].strip()
            await self._handle_showme(description)
            return

        if cmd_word == "/equipment":
            command = stripped[len("/equipment"):].strip()
            if not command:
                narrative.add_system_event("[dim italic]Usage: /equipment <action>[/dim italic]")
                return
            try:
                compiled = self.compiler.compile_equipment(self.state_manager.get_state(), command)
            except KeyError:
                narrative.add_system_event("[dim italic]Equipment template error. Try again later.[/dim italic]")
                return
            narrative.add_system_event("[dim]Managing equipment...[/dim]")
        elif cmd_word == "/skills":
            command = stripped[len("/skills"):].strip()
            if not command:
                narrative.add_system_event("[dim italic]Usage: /skills <action>[/dim italic]")
                return
            try:
                compiled = self.compiler.compile_skills(self.state_manager.get_state(), command)
            except KeyError:
                narrative.add_system_event("[dim italic]Skills template error. Try again later.[/dim italic]")
                return
            narrative.add_system_event("[dim]Managing skills...[/dim]")
        elif cmd_word == "/name":
            new_name = stripped[len("/name"):].strip()
            if not new_name:
                narrative.add_system_event("[dim italic]Usage: /name <value>[/dim italic]")
                return
            self.state_manager.get_state().character.name = new_name
            self._update_stats()
            self.state_manager.save(self.current_slot)
            narrative.add_system_event(f"[dim]Renamed character to [bold]{escape(new_name)}[/bold].[/dim]")
            return
        elif cmd_word == "/difficulty":
            raw = stripped[len("/difficulty"):].strip().lower()
            valid = [d.value for d in DifficultyLevel]
            if raw not in valid:
                narrative.add_system_event(
                    f"[dim italic]Usage: /difficulty <{' | '.join(valid)}>[/dim italic]"
                )
                return
            self.state_manager.get_state().config.difficulty = DifficultyLevel(raw)
            self._update_stats()
            self.state_manager.save(self.current_slot)
            narrative.add_system_event(f"[dim]Difficulty set to [bold]{raw}[/bold].[/dim]")
            return
        elif cmd_word == "/playstyle":
            raw = stripped[len("/playstyle"):].strip().lower().replace(" ", "_")
            valid = [p.value for p in Playstyle]
            if raw not in valid:
                narrative.add_system_event(
                    f"[dim italic]Usage: /playstyle <{' | '.join(valid)}>[/dim italic]"
                )
                return
            self.state_manager.get_state().config.playstyle = Playstyle(raw)
            self._update_stats()
            self.state_manager.save(self.current_slot)
            narrative.add_system_event(f"[dim]Playstyle set to [bold]{raw}[/bold].[/dim]")
            return
        elif cmd_word == "/save":
            slot = stripped[len("/save"):].strip()
            try:
                if slot:
                    self.state_manager.save(slot)
                    self.current_slot = slot
                    narrative.add_system_event(
                        f"[dim]Saved as \"{escape(slot)}\" — autosaving here from now on[/dim]")
                else:
                    self.state_manager.save(self.current_slot)
                    narrative.add_system_event(f"[dim]Saved (\"{escape(self.current_slot)}\")[/dim]")
            except (OSError, PermissionError) as e:
                narrative.add_system_event(f"[bold red]Save failed: {escape(str(e))}[/bold red]")
            return
        elif cmd_word == "/load":
            slot = stripped[len("/load"):].strip()
            if not slot:
                narrative.add_system_event(
                    "[dim italic]Usage: /load <slot>. Type /stories to see them.[/dim italic]")
                return
            try:
                self.state_manager.load(slot)
                self.current_slot = slot
                state = self.state_manager.get_state()
                narrative.replay_history(state)
                if state.world.last_actions:
                    self._get_actions().set_actions(state.world.last_actions)
                narrative.add_system_event(f"[dim]Loaded \"{escape(slot)}\" — continuing[/dim]")
                self._update_stats()
            except FileNotFoundError:
                narrative.add_system_event(f"[dim italic]Save \"{escape(slot)}\" not found.[/dim italic]")
            except (json.JSONDecodeError, ValidationError, OSError) as e:
                narrative.add_system_event(f"[bold red]Failed to load \"{escape(slot)}\": {escape(str(e))}[/bold red]")
            return
        elif stripped == "/stories":
            saves = self.state_manager.list_saves()
            if saves:
                narrative.add_system_event("[bold]Saved stories:[/bold]")
                for slot, mtime in saves:
                    marker = "  \u25b6" if slot == self.current_slot else "   "
                    narrative.add_system_event(f"{marker} {escape(slot)}  ({mtime.strftime('%b %d %H:%M')})")
            else:
                narrative.add_system_event("[dim]No saved stories yet.[/dim]")
            return
        elif stripped == "/inventory":
            items = self.state_manager.get_state().character.inventory
            if items:
                narrative.add_system_event("[bold]Carrying:[/bold]")
                for item in items:
                    label = escape(item.name)
                    if item.quantity > 1:
                        label += f" x{item.quantity}"
                    if item.equipped:
                        label += " [dim](equipped)[/dim]"
                    if item.description:
                        label += f" [dim]— {escape(item.description)}[/dim]"
                    narrative.add_system_event(f"  {label}")
            else:
                narrative.add_system_event("[dim]You are carrying nothing.[/dim]")
            return
        elif cmd_word == "/delete":
            slot = stripped[len("/delete"):].strip()
            if not slot:
                narrative.add_system_event(
                    "[dim italic]Usage: /delete <slot>. Type /stories to see them.[/dim italic]")
                return
            if slot == self.current_slot:
                narrative.add_system_event(
                    f"[dim italic]\"{escape(slot)}\" is the story you are playing. "
                    "Load another one first.[/dim italic]")
                return
            try:
                if self.state_manager.delete_save(slot):
                    narrative.add_system_event(f"[dim]Deleted \"{escape(slot)}\"[/dim]")
                else:
                    narrative.add_system_event(
                        f"[dim italic]Save \"{escape(slot)}\" not found.[/dim italic]")
            except OSError as e:
                narrative.add_system_event(f"[bold red]Failed to delete \"{escape(slot)}\": {escape(str(e))}[/bold red]")
            return
        elif stripped == "/new":
            self.current_slot = "autosave"
            self.state_manager.reset()
            narrative.clear()
            narrative.show_init_message()
            self._update_stats()
            narrative.add_system_event("[dim]Started a new story — autosave will overwrite on each turn.[/dim]")
            return
        elif stripped == "/undo":
            taken_back = self.state_manager.rollback()
            if taken_back is None:
                narrative.add_system_event(
                    "[dim italic]Nothing to undo — no turn recorded this session.[/dim italic]")
                return
            self._redraw_after_rollback()
            narrative.add_system_event(f"[dim]Took back: {escape(taken_back)}[/dim]")
            self.state_manager.save(self.current_slot)
            return
        elif stripped == "/reroll":
            taken_back = self.state_manager.rollback()
            if taken_back is None:
                narrative.add_system_event(
                    "[dim italic]Nothing to reroll — no turn recorded this session.[/dim italic]")
                return
            self._redraw_after_rollback()
            narrative.add_system_event(f"[dim]Rerolling: {escape(taken_back)}[/dim]")
            await self._run_input(taken_back)
            return
        elif stripped.startswith("/") and not is_ask:
            command_name = stripped.split()[0]
            narrative.add_system_event(f"[dim italic]Unknown command: {escape(command_name)}. Type /help for available commands.[/dim italic]")
            return
        elif not is_ask:
            try:
                compiled = self.compiler.compile(
                    self.state_manager.get_state(), user_input,
                    self.settings.prompt_profile)
            except KeyError:
                narrative.add_system_event("[dim italic]Prompt template error. Try again later.[/dim italic]")
                return

        no_phrase = is_ask or cmd_word in (
            "/equipment", "/skills", "/difficulty", "/playstyle", "/name"
        )

        if is_ask:
            status_msg = "Answering..."
        elif no_phrase:
            status_msg = "Applying change..."
        else:
            status_msg = "Weaving the story..."

        self._start_query_timer(status_msg)

        thinking_buffer = ""
        error_occurred = False
        current_turn = Turn(user_input=stripped)
        is_story_turn = not is_ask and not no_phrase
        if is_story_turn:
            self.state_manager.checkpoint(stripped)
            self.state_manager.get_state().world.turns.append(current_turn)
        async for event in self.service.execute_turn(compiled):
            if "attempt" in event:
                if not no_phrase:
                    narrative.add_system_event(f"[dim]{random.choice(THINKING_PHRASES)}[/dim]")
            elif "thinking" in event:
                thinking_buffer += event["thinking"]
                narrative.add_thinking(event["thinking"])
            elif "narrative" in event:
                narrative.add_narrative(event["narrative"])
            elif "warning" in event:
                # The prose arrived but some of the turn's state did not.
                # Say so quietly rather than letting the turn look complete.
                narrative.flush_thinking()
                narrative.flush_narrative()
                narrative.add_system_event(
                    f"[dim italic]{escape(str(event['warning']))}.[/dim italic]"
                )
            elif "delta" in event:
                narrative.flush_thinking()
                narrative.flush_narrative()
                delta = event["delta"]
                if is_ask or is_config:
                    delta.actions = []
                current_turn.narrative = delta.narrative
                current_turn.thinking = thinking_buffer
                summary = format_delta_summary(delta) if is_story_turn else ""
                if is_story_turn:
                    current_turn.location = delta.location_change or ""
                    current_turn.summary = summary
                self.state_manager.apply_delta(delta, record_turn=is_story_turn)
                self._update_stats()
                if delta.location_change and not is_ask:
                    narrative.add_location_header(delta.location_change)
                if summary:
                    narrative.add_delta_summary(summary)
                if not is_ask:
                    narrative.add_turn_separator()
                if not is_ask and not is_config:
                    # apply_delta() leaves last_actions alone when the turn
                    # brought none, so a turn whose state failed to parse
                    # keeps the previous turn's moves on offer instead of
                    # blanking the pane with no explanation.
                    self._get_actions().set_actions(
                        self.state_manager.get_state().world.last_actions,
                        placeholder="No suggestions this turn \u2014 type what you do next",
                    )
                self.state_manager.save(self.current_slot)
            elif "retry" in event:
                narrative.discard_partial()
                self._current_query_message = f"Retrying in {event['retry']['delay']}s..."
                narrative.add_system_event(f"[dim italic]{escape(str(event['retry'].get('error', 'Connection failed')))} — retrying in {event['retry']['delay']}s...[/dim italic]")
            elif "error" in event:
                error_occurred = True
                current_turn.thinking = thinking_buffer
                # Remove the failed turn placeholder and its checkpoint so a
                # subsequent turn never inherits a phantom empty entry.
                if is_story_turn:
                    turns = self.state_manager.get_state().world.turns
                    if turns and turns[-1] is current_turn:
                        turns.pop()
                    if self.state_manager.can_rollback():
                        self.state_manager.rollback()
                elapsed = time.monotonic() - self._query_start_time
                self._stop_query_timer()
                self._set_status(f"[bold red]\u2716 Failed after {elapsed:.1f}s[/bold red]")
                narrative.add_system_event(f"[bold red]LLM turn failed after {elapsed:.1f}s.[/bold red]")
                narrative.add_system_event(f"[red]{escape(str(event['error']))}[/red]")
                narrative.add_system_event("[dim italic]Autosave not modified — your progress is preserved. Select Retry or type a new command.[/dim italic]")
                if thinking_buffer:
                    narrative.add_system_event(f"[dim]Partial thought: {escape(thinking_buffer)}[/dim]")
                self._last_failed_input = stripped
                self._get_actions().set_actions(["\u21bb Retry connection"])

        if not error_occurred:
            self._stop_query_timer()
            self._set_status(self.STATUS_IDLE)
        if (is_ask or is_config) and saved_actions:
            self._get_actions().set_actions(saved_actions)
