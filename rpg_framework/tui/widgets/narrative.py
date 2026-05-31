from textual.widgets import RichLog

from rpg_framework.core.schema import GameState


class NarrativePane(RichLog):
    """Scrolling log for story text and system events."""

    def __init__(self, **kwargs):
        super().__init__(markup=True, wrap=True, **kwargs)
        self._init_message_shown = False
        self._narrative_buffer = ""
        self._thinking_buffer = ""

    def add_narrative(self, text: str):
        """Buffer narrative text. Call flush_narrative() to render."""
        self._narrative_buffer += text

    def flush_narrative(self):
        """Write buffered narrative as a single line."""
        if self._narrative_buffer:
            self.write(self._narrative_buffer)
            self._narrative_buffer = ""

    def add_thinking(self, text: str):
        """Buffer thinking text. Call flush_thinking() to render."""
        self._thinking_buffer += text

    def flush_thinking(self):
        """Write buffered thinking as a single dimmed line."""
        if self._thinking_buffer:
            self.write(f"[dim italic]{self._thinking_buffer}[/dim italic]")
            self._thinking_buffer = ""

    def add_turn_separator(self):
        self.write("[dim]│[/dim]")

    def add_location_header(self, location: str):
        self.write(f"[bold cyan]── {location} ──[/bold cyan]")

    def add_system_event(self, text: str):
        """Add a system event to the log."""
        self.write(f"[dim]•[/dim] {text}")

    def clear(self):
        super().clear()
        self._init_message_shown = False
        self._narrative_buffer = ""
        self._thinking_buffer = ""

    def show_init_message(self):
        """Show the initial welcome message."""
        if not self._init_message_shown:
            self.write("Welcome to AETHERLOOM")
            self.write("[dim]Type anything to begin your adventure...[/dim]")
            self._init_message_shown = True

    def replay_history(self, state: GameState):
        self.clear()
        turns = state.world.turns or []
        if not turns:
            for entry in state.world.narrative_history:
                self.write(entry)
            return
        for turn in turns:
            if turn.user_input:
                self.write(f"[bold]> {turn.user_input}[/bold]")
            if turn.thinking:
                self.write(f"[dim italic]{turn.thinking}[/dim italic]")
            if turn.narrative:
                self.write(turn.narrative)
