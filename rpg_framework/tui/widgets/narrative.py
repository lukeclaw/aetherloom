from rich.markup import escape
from textual.containers import VerticalScroll
from textual.widgets import Collapsible, Static

from rpg_framework.core.schema import GameState


class NarrativePane(VerticalScroll):
    """Scrolling story log, built from widgets rather than a flat text log.

    This was a RichLog, which could not do two things the game needs. Every
    write was a finished line, so streamed text could only be shown once the
    whole turn had arrived; and a log has no way to fold a region away. Story
    text now streams into a live Static that grows chunk by chunk, and each
    reasoning block is a Collapsible that starts closed, so the model's
    thinking is there to read without competing with the prose.

    Everything the model or the player wrote is escaped before it becomes
    markup. add_system_event() is the exception — its callers style their own
    lines and own escaping what they interpolate.
    """

    DEFAULT_CSS = """
    NarrativePane {
        padding: 0 1;
    }

    NarrativePane > Static {
        height: auto;
        width: 100%;
    }

    NarrativePane > Collapsible {
        height: auto;
        width: 100%;
        border: none;
        padding: 0;
        background: transparent;
    }

    NarrativePane > Collapsible > CollapsibleTitle {
        color: #8a8270;
        text-style: italic;
    }

    NarrativePane .thinking-body {
        height: auto;
        width: 100%;
        color: #6b6355;
        text-style: italic;
    }
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._init_message_shown = False
        self._narrative_buffer = ""
        self._thinking_buffer = ""
        self._live_narrative: Static | None = None
        self._live_thinking_body: Static | None = None
        self._live_thinking_block: Collapsible | None = None
        self._last_narrative: Static | None = None

    def _append(self, widget):
        self.mount(widget)
        self.scroll_end(animate=False)
        return widget

    # --- story text, rendered as it streams -------------------------------

    def add_narrative(self, text: str):
        """Add a streamed chunk, growing the block already on screen."""
        self._narrative_buffer += text
        if self._live_narrative is None:
            self._live_narrative = self._append(Static(escape(self._narrative_buffer)))
        else:
            self._live_narrative.update(escape(self._narrative_buffer))
            self.scroll_end(animate=False)

    def flush_narrative(self):
        """Close the current block. The text is already on screen."""
        if self._live_narrative is not None:
            self._live_narrative.update(escape(self._narrative_buffer))
            self._last_narrative = self._live_narrative
        self._narrative_buffer = ""
        self._live_narrative = None

    # --- reasoning, folded away by default --------------------------------

    def add_thinking(self, text: str):
        self._thinking_buffer += text
        if self._live_thinking_body is None:
            self._live_thinking_body = Static(
                escape(self._thinking_buffer), classes="thinking-body")
            self._live_thinking_block = Collapsible(
                self._live_thinking_body, title="Thinking", collapsed=True)
            self._append(self._live_thinking_block)
        else:
            self._live_thinking_body.update(escape(self._thinking_buffer))

    def flush_thinking(self):
        if self._live_thinking_body is not None:
            self._live_thinking_body.update(escape(self._thinking_buffer))
            self._live_thinking_block.title = self._thinking_title(self._thinking_buffer)
        self._thinking_buffer = ""
        self._live_thinking_body = None
        self._live_thinking_block = None

    @staticmethod
    def _thinking_title(text: str) -> str:
        words = len(text.split())
        return f"Thinking ({words} word{'' if words == 1 else 's'})"

    def discard_partial(self):
        """Drop whatever a turn streamed before it failed and was retried."""
        for widget in (self._live_narrative, self._live_thinking_block):
            if widget is not None:
                widget.remove()
        self._narrative_buffer = ""
        self._thinking_buffer = ""
        self._live_narrative = None
        self._live_thinking_body = None
        self._live_thinking_block = None

    # --- everything else ---------------------------------------------------

    def add_player_input(self, text: str):
        self._append(Static(f"[bold]> {escape(text)}[/bold]"))

    def add_turn_separator(self):
        self._append(Static("[dim]│[/dim]"))

    def add_location_header(self, location: str):
        header = Static(f"[bold cyan]── {escape(location)} ──[/bold cyan]")
        if self._last_narrative is not None and self._last_narrative.parent is self:
            self.mount(header, before=self._last_narrative)
        else:
            self._append(header)

    def add_system_event(self, text: str):
        """Add a system event. `text` is markup; callers escape their own."""
        self._append(Static(f"[dim]•[/dim] {text}"))

    def clear(self):
        self.remove_children()
        self._init_message_shown = False
        self._narrative_buffer = ""
        self._thinking_buffer = ""
        self._live_narrative = None
        self._live_thinking_body = None
        self._live_thinking_block = None
        self._last_narrative = None

    def show_init_message(self):
        if not self._init_message_shown:
            self._append(Static("Welcome to AETHERLOOM"))
            self._append(Static("[dim]Type anything to begin your adventure...[/dim]"))
            self._init_message_shown = True

    def replay_history(self, state: GameState):
        self.clear()
        turns = state.world.turns or []
        if not turns:
            for entry in state.world.narrative_history:
                self._append(Static(escape(entry)))
            return
        for turn in turns:
            if turn.user_input:
                self.add_player_input(turn.user_input)
            if turn.thinking:
                body = Static(escape(turn.thinking), classes="thinking-body")
                self._append(Collapsible(
                    body, title=self._thinking_title(turn.thinking), collapsed=True))
            if turn.narrative:
                self._append(Static(escape(turn.narrative)))
