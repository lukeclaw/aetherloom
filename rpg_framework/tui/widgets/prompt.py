from textual.events import Key
from textual.suggester import Suggester
from textual.widgets import Input

COMMANDS = [
    "/equipment",
    "/skills",
    "/inventory",
    "/facts",
    "/difficulty",
    "/playstyle",
    "/name",
    "/save",
    "/load",
    "/stories",
    "/delete",
    "/new",
    "/reroll",
    "/undo",
    "/ask",
    "/settings",
    "/title",
    "/showme",
    "/help",
]


class CommandSuggester(Suggester):
    """Suggests completions for "/" commands as the player types."""

    def __init__(self):
        super().__init__(case_sensitive=True)

    async def get_suggestion(self, value: str) -> str | None:
        if not value.startswith("/"):
            return None
        for command in COMMANDS:
            if command.startswith(value) and command != value:
                return command
        return None


class PromptInput(Input):
    """Command line input with history recall and 1-9 action shortcuts."""

    def __init__(self, **kwargs):
        super().__init__(
            placeholder="Type an action, press 1–5 to pick, or / for commands...",
            suggester=CommandSuggester(),
            **kwargs,
        )
        self._history: list[str] = []
        self._history_index: int | None = None
        self._draft: str = ""

    def record_history(self, value: str) -> None:
        cleaned = value.strip()
        if cleaned and (not self._history or self._history[-1] != cleaned):
            self._history.append(cleaned)
        self._history_index = None
        self._draft = ""

    def on_key(self, event: Key) -> None:
        """Handle key presses."""
        # Single digit on an empty prompt picks that suggested action directly.
        if not self.value and event.character and event.character in "123456789":
            actions_pane = self.app.query_one("#actions")
            idx = int(event.character) - 1
            if hasattr(actions_pane, "actions") and idx < len(actions_pane.actions):
                event.stop()
                event.prevent_default()
                app = self.app
                if hasattr(app, "_process_input"):
                    app.call_later(app._process_input, actions_pane.actions[idx])
                return

        if event.key == "up" and self._history:
            event.stop()
            event.prevent_default()
            if self._history_index is None:
                self._draft = self.value
                self._history_index = len(self._history) - 1
            elif self._history_index > 0:
                self._history_index -= 1
            self.value = self._history[self._history_index]
            self.cursor_position = len(self.value)
        elif event.key == "down":
            if self._history_index is not None:
                event.stop()
                event.prevent_default()
                if self._history_index < len(self._history) - 1:
                    self._history_index += 1
                    self.value = self._history[self._history_index]
                else:
                    self._history_index = None
                    self.value = self._draft
                self.cursor_position = len(self.value)
                return
            actions_pane = self.app.query_one("#actions")
            if hasattr(actions_pane, 'actions') and actions_pane.actions:
                event.stop()
                actions_pane.highlighted_index = 0
                actions_pane._update_content()
                actions_pane.focus()
        elif event.key == "enter":
            app = self.app
            if hasattr(app, "_process_input"):
                self.record_history(self.value)
                self.app.call_later(app._process_input, self.value)
            stop_fn = getattr(event, "stop_propagation", None) or getattr(event, "stop", None)
            if callable(stop_fn):
                stop_fn()
            prevent_fn = getattr(event, "prevent_default", None) or getattr(event, "prevent", None)
            if callable(prevent_fn):
                prevent_fn()
