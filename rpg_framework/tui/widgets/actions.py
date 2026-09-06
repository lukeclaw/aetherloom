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
        self.highlighted_index: int | None = None

    def set_actions(self, actions: list[str]):
        self.actions = list(actions)
        self.highlighted_index = None
        self._update_content()

    def _update_content(self):
        if not self.actions:
            self.update("")
            return
        lines = []
        for i, action in enumerate(self.actions):
            label = escape(action)
            if i == self.highlighted_index:
                lines.append(f"[reverse]  \u25b8 {label}[/reverse]")
            else:
                lines.append(f"    {label}")
        lines.append("")
        lines.append("[dim]  \u2191/\u2193 navigate \u00b7 Enter select[/dim]")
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
