from rich.markup import escape
from textual.widgets import RichLog

from rpg_framework.core.schema import GameState


class NarrativePane(RichLog):
    """Scrolling log for story text and system events.

    RichLog renders with markup enabled, so anything in square brackets is
    read as a style tag. Model prose written raw lost text silently — "You
    take the [rusty key] from the table." rendered as "You take the  from the
    table." with no error. Every string the model or the player produced is
    escaped here, at the point it becomes markup.

    add_system_event() is the exception: its callers pass markup on purpose,
    so they are responsible for escaping whatever they interpolate.
    """

    # RichLog defaults min_width to 78 and write() ends with
    # `render_width = max(render_width, self.min_width)`, which undoes the
    # shrink-to-fit it just did. The pane is 70% of the screen, so on anything
    # under ~112 columns lines were laid out at 78 and the overflow was cut
    # off mid-sentence with no wrap and no way to reach it. Keep a small floor
    # so a very narrow terminal still gets sane output.
    MIN_RENDER_WIDTH = 20

    def __init__(self, **kwargs):
        super().__init__(markup=True, wrap=True,
                         min_width=self.MIN_RENDER_WIDTH, **kwargs)
        self._init_message_shown = False
        self._narrative_buffer = ""
        self._thinking_buffer = ""

    def add_narrative(self, text: str):
        """Buffer narrative text. Call flush_narrative() to render."""
        self._narrative_buffer += text

    def flush_narrative(self):
        """Write buffered narrative as a single line.

        Escaping happens here rather than in add_narrative() because a bracket
        can arrive split across two streamed chunks.
        """
        if self._narrative_buffer:
            self.write(escape(self._narrative_buffer))
            self._narrative_buffer = ""

    def add_thinking(self, text: str):
        """Buffer thinking text. Call flush_thinking() to render."""
        self._thinking_buffer += text

    def flush_thinking(self):
        """Write buffered thinking as a single dimmed line."""
        if self._thinking_buffer:
            self.write(f"[dim italic]{escape(self._thinking_buffer)}[/dim italic]")
            self._thinking_buffer = ""

    def add_player_input(self, text: str):
        self.write(f"[bold]> {escape(text)}[/bold]")

    def add_turn_separator(self):
        self.write("[dim]│[/dim]")

    def add_location_header(self, location: str):
        self.write(f"[bold cyan]── {escape(location)} ──[/bold cyan]")

    def add_system_event(self, text: str):
        """Add a system event to the log.

        `text` is treated as markup. Callers must escape any model, player, or
        provider text they interpolate into it.
        """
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
                self.write(escape(entry))
            return
        for turn in turns:
            if turn.user_input:
                self.add_player_input(turn.user_input)
            if turn.thinking:
                self.write(f"[dim italic]{escape(turn.thinking)}[/dim italic]")
            if turn.narrative:
                self.write(escape(turn.narrative))
