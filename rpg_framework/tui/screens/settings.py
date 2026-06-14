from textual.screen import Screen
from textual.widgets import Static, Input, Select, Button, Label
from textual.containers import Vertical, Horizontal


class SettingsScreen(Screen):
    """LLM provider configuration screen."""

    DEFAULT_CSS = """
    SettingsScreen {
        align: center middle;
        background: #f5f0e8;
    }

    #settings-box {
        width: 50;
        height: auto;
        max-height: 95%;
        overflow-y: auto;
        padding: 1;
    }

    #settings-title {
        text-style: bold;
        color: #3a352a;
        width: 100%;
        text-align: center;
        padding-bottom: 1;
    }

    #lens-title {
        text-style: bold;
        color: #3a352a;
        width: 100%;
        text-align: center;
        padding-top: 1;
        padding-bottom: 1;
    }

    Label {
        color: #3a352a;
        margin-top: 1;
    }

    Input, Select {
        width: 100%;
    }

    #settings-buttons {
        width: 100%;
        height: auto;
        margin-top: 2;
        align: center middle;
    }

    Button {
        margin: 0 1;
    }
    """

    def compose(self):
        with Vertical(id="settings-box"):
            yield Static("LLM Provider Configuration", id="settings-title")
            yield Label("Provider")
            yield Select(
                [(p, p) for p in ("mlx",)],
                id="provider",
                prompt="Select provider",
            )
            yield Label("Base URL")
            yield Input(placeholder="http://host:port/v1", id="base-url")
            yield Label("API Key")
            yield Input(placeholder="api-key", id="api-key", password=True)
            yield Label("Model")
            yield Input(placeholder="model-name", id="model")
            yield Label("Temperature")
            yield Input(placeholder="0.0 – 2.0", id="temperature")

            yield Static("Lens Image Server (LAN)", id="lens-title")
            yield Label("Lens Base URL")
            yield Input(placeholder="http://10.0.0.18:8765", id="lens-url")
            yield Label("Default Width")
            yield Input(placeholder="512", id="lens-width")
            yield Label("Default Height")
            yield Input(placeholder="512", id="lens-height")
            yield Label("Default Steps")
            yield Input(placeholder="20", id="lens-steps")
            yield Label("Output Directory")
            yield Input(placeholder="~/.aetherloom/images", id="lens-output-dir")

            with Horizontal(id="settings-buttons"):
                yield Button("Save", variant="primary", id="save")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        s = self.app.settings
        self.query_one("#provider", Select).value = s.llm_provider
        self.query_one("#base-url", Input).value = s.llm_base_url
        self.query_one("#api-key", Input).value = s.llm_api_key
        self.query_one("#model", Input).value = s.llm_model
        self.query_one("#temperature", Input).value = str(s.llm_temperature)
        self.query_one("#lens-url", Input).value = s.lens_base_url
        self.query_one("#lens-width", Input).value = str(s.lens_default_width)
        self.query_one("#lens-height", Input).value = str(s.lens_default_height)
        self.query_one("#lens-steps", Input).value = str(s.lens_default_steps)
        self.query_one("#lens-output-dir", Input).value = s.lens_output_dir

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "save":
            s = self.app.settings
            provider_select = self.query_one("#provider", Select)
            if provider_select.value is not None:
                s.llm_provider = provider_select.value
            s.llm_base_url = self.query_one("#base-url", Input).value
            s.llm_api_key = self.query_one("#api-key", Input).value
            s.llm_model = self.query_one("#model", Input).value
            try:
                s.llm_temperature = float(self.query_one("#temperature", Input).value)
            except ValueError:
                pass
            s.lens_base_url = self.query_one("#lens-url", Input).value
            try:
                s.lens_default_width = int(self.query_one("#lens-width", Input).value)
            except ValueError:
                pass
            try:
                s.lens_default_height = int(self.query_one("#lens-height", Input).value)
            except ValueError:
                pass
            try:
                s.lens_default_steps = int(self.query_one("#lens-steps", Input).value)
            except ValueError:
                pass
            s.lens_output_dir = self.query_one("#lens-output-dir", Input).value
            s.save()
            self.app._reconfigure_engine()
            self.app.pop_screen()
        elif event.button.id == "cancel":
            self.app.settings = self.app.settings.__class__.load(self.app.settings.config_dir)
            self.app._reconfigure_engine()
            self.app.pop_screen()
