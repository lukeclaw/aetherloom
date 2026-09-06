from textual.events import Key
from textual.suggester import Suggester
from textual.widgets import Input

COMMANDS = [
    "/equipment",
    "/skills",
    "/inventory",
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
    """Command line input for player actions."""

    def __init__(self, **kwargs):
        super().__init__(
            placeholder="Type freely or use ↑↓ to choose...",
            suggester=CommandSuggester(),
            **kwargs,
        )

    def on_key(self, event: Key) -> None:
        """Handle key presses."""
        if event.key == "down":
            actions_pane = self.app.query_one("#actions")
            if hasattr(actions_pane, 'actions') and actions_pane.actions:
                event.stop()
                actions_pane.highlighted_index = 0
                actions_pane._update_content()
                actions_pane.focus()
        elif event.key == "enter":
            app = self.app
            if hasattr(app, "_process_input"):
                self.app.call_later(app._process_input, self.value)
            stop_fn = getattr(event, "stop_propagation", None) or getattr(event, "stop", None)
            if callable(stop_fn):
                stop_fn()
            prevent_fn = getattr(event, "prevent_default", None) or getattr(event, "prevent", None)
            if callable(prevent_fn):
                prevent_fn()
