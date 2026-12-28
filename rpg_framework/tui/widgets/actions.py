from rich.markup import escape
from textual.widgets import Static
from textual.message import Message
from textual.events import Key


class ActionsPane(Static):
    """Displays suggested action options with keyboard navigation."""

    can_focus = True

    class ActionSelected(Message):
        """Posted when an action is selected via Enter."""
        def __init__(self, action: str) -> None:
            super().__init__()
            self.action = action

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.actions: list[str] = []
        self.placeholder: str = ""
        self.highlighted_index: int | None = None

    def set_actions(self, actions: list[str], placeholder: str = ""):
        """Show `actions`, or `placeholder` when there are none.

        The pane is cleared with no placeholder while a turn is generating;
        a placeholder is passed once the turn lands with nothing to suggest,
        so an empty pane never reads as the game having stalled.
        """
        self.actions = list(actions)
        self.placeholder = placeholder
        self.highlighted_index = None
        self._update_content()

    def _update_content(self):
        if not self.actions:
            if self.placeholder:
                self.update(f"[dim]  {escape(self.placeholder)}[/dim]")
            else:
                self.update("")
            return
        lines = []
        for i, action in enumerate(self.actions):
            label = escape(action)
            badge = f"[{i + 1}]" if i < 9 else " • "
            if i == self.highlighted_index:
                lines.append(f"[reverse] ▸ {badge} {label} [/reverse]")
            else:
                lines.append(f"  [dim]{badge}[/dim] {label}")
        lines.append("")
        count = min(len(self.actions), 9)
        lines.append(f"[dim]  1–{count} quick pick · ↑/↓ navigate · Enter select[/dim]")
        self.update("\n".join(lines))

    def on_key(self, event: Key) -> None:
        if event.key == "down":
            event.stop()
            if not self.actions:
                return
            if self.highlighted_index is None:
                self.highlighted_index = 0
            else:
                self.highlighted_index = (self.highlighted_index + 1) % len(self.actions)
            self._update_content()
        elif event.key == "up":
            event.stop()
            if not self.actions:
                return
            if self.highlighted_index is None:
                self.highlighted_index = len(self.actions) - 1
            else:
                self.highlighted_index = (self.highlighted_index - 1) % len(self.actions)
            self._update_content()
        elif event.key == "enter":
            if self.highlighted_index is not None and 0 <= self.highlighted_index < len(self.actions):
                event.stop()
                self.post_message(self.ActionSelected(self.actions[self.highlighted_index]))
        elif event.key == "escape":
            event.stop()
            self.highlighted_index = None
            self._update_content()
            prompt = self.app.query_one("#prompt")
            if prompt:
                prompt.focus()
