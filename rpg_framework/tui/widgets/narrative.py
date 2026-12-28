import re

from rich.markup import escape
from textual.containers import VerticalScroll
from textual.widgets import Collapsible, Static

from rpg_framework.core.schema import GameState

# Applied AFTER rich.markup.escape() so literal brackets or markup tags
# from the model or player can never break Rich rendering.
_BOLD_ITALIC_RE = re.compile(r"\*\*\*([^*\n]+?)\*\*\*")
_BOLD_RE = re.compile(r"\*\*([^*\n]+?)\*\*")
_ITALIC_RE = re.compile(r"(?<!\*)\*([^*\n]+?)\*(?!\*)")


def render_inline_markdown(text: str) -> str:
    """Escape Rich markup and render light inline *italic* / **bold** emphasis."""
    safe = escape(text)
    safe = _BOLD_ITALIC_RE.sub(r"[bold italic]\1[/bold italic]", safe)
    safe = _BOLD_RE.sub(r"[bold]\1[/bold]", safe)
    safe = _ITALIC_RE.sub(r"[italic]\1[/italic]", safe)
    return safe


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
        padding: 0 2;
    }

    NarrativePane > Static {
        height: auto;
        width: 100%;
        max-width: 82;
    }

    NarrativePane > .player-input {
        margin-top: 1;
        color: #2f2a20;
    }

    NarrativePane > .location-header {
        margin-top: 1;
        color: #6e5a3a;
        text-style: bold;
    }

    NarrativePane > .delta-summary {
        color: #6b6355;
        margin-top: 1;
    }

    NarrativePane > .turn-sep {
        color: #c8beae;
    }

    NarrativePane > Collapsible {
        height: auto;
        width: 100%;
        max-width: 82;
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
        rendered = render_inline_markdown(self._narrative_buffer)
        if self._live_narrative is None:
            self._live_narrative = self._append(Static(rendered))
        else:
            self._live_narrative.update(rendered)
            self.scroll_end(animate=False)

    def flush_narrative(self):
        """Close the current block. The text is already on screen."""
        if self._live_narrative is not None:
            self._live_narrative.update(render_inline_markdown(self._narrative_buffer))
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
        self._append(Static(f"[bold]> {escape(text)}[/bold]", classes="player-input"))

    def add_delta_summary(self, summary: str):
        if summary:
            self._append(Static(f"[dim italic]{escape(summary)}[/dim italic]", classes="delta-summary"))

    def add_turn_separator(self):
        self._append(Static("─" * 24, classes="turn-sep"))

    def add_location_header(self, location: str):
        header = Static(f"── {escape(location)} ──", classes="location-header")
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
            self._append(Static("[bold]Welcome to AETHERLOOM[/bold]"))
            self._append(Static("[dim italic]Type anything to begin your adventure — or press / for commands.[/dim italic]"))
            self._init_message_shown = True

    def replay_history(self, state: GameState):
        self.clear()
        turns = state.world.turns or []
        if not turns:
            for entry in state.world.narrative_history:
                self._append(Static(render_inline_markdown(entry)))
                self.add_turn_separator()
            return
        for turn in turns:
            if turn.user_input:
                self.add_player_input(turn.user_input)
            if turn.location:
                self._append(Static(f"── {escape(turn.location)} ──", classes="location-header"))
            if turn.thinking:
                body = Static(escape(turn.thinking), classes="thinking-body")
                self._append(Collapsible(
                    body, title=self._thinking_title(turn.thinking), collapsed=True))
            if turn.narrative:
                self._append(Static(render_inline_markdown(turn.narrative)))
            if turn.summary:
                self.add_delta_summary(turn.summary)
            self.add_turn_separator()
