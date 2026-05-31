from textual.events import Key
from textual.widgets import Input


class PromptInput(Input):
    """Command line input for player actions."""

    def __init__(self, **kwargs):
        super().__init__(placeholder="Type freely or use ↑↓ to choose...", **kwargs)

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
