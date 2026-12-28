import aiohttp
from rich.markup import escape
from textual.screen import Screen
from textual.widgets import Static, Input, Select, Button, Label
from textual.containers import Vertical, Horizontal

from rpg_framework.core.backends import LLM_PROVIDER_PRESETS, LLM_MODEL_PRESETS

# "none" stops reasoning being generated; the rest raise it. Leaving the
# select empty omits the field and uses the model's own default.
REASONING_EFFORTS = ("none", "minimal", "low", "medium", "high")

# "lean" states the contract once; "full" spells out every field and adds a
# worked example, for small local models that need it.
PROMPT_PROFILES = ("lean", "full")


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
                [(p, p) for p in ("openrouter", "mlx", "deepseek", "custom")],
                id="provider",
                prompt="Select provider",
            )
            yield Label("Base URL")
            yield Input(placeholder="http://host:port/v1", id="base-url")
            yield Label("API Key")
            yield Input(placeholder="blank = use env var or keychain", id="api-key", password=True)
            yield Static("", id="key-status")
            yield Label("Model")
            yield Input(placeholder="model-name", id="model")
            yield Select(
                [],
                id="model-preset",
                prompt="Custom (type below)",
            )
            yield Label("Temperature")
            yield Input(placeholder="0.0 – 2.0", id="temperature")
            yield Label("Prompt profile")
            yield Select(
                [(p, p) for p in PROMPT_PROFILES],
                id="prompt-profile",
                prompt="lean",
            )
            yield Label("Reasoning (OpenRouter)")
            yield Select(
                [(e, e) for e in REASONING_EFFORTS],
                id="reasoning",
                prompt="model default",
            )
            yield Label("Reasoning budget (0 = use the level above)")
            yield Input(placeholder="0", id="reasoning-max-tokens")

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

            yield Static("", id="test-status")
            with Horizontal(id="settings-buttons"):
                yield Button("Test", id="test")
                yield Button("Save", variant="primary", id="save")
                yield Button("Cancel", id="cancel")

    def _update_key_status(self):
        s = self.app.settings
        source = s.key_source()
        color = "#9c3d32" if source == "missing" else "#5a7a4f"
        self.query_one("#key-status", Static).update(
            f"[dim]Key source:[/dim] [{color}]{escape(source)}[/{color}]"
        )

    def on_mount(self):
        s = self.app.settings
        self.query_one("#provider", Select).value = s.llm_provider
        self.query_one("#base-url", Input).value = s.llm_base_url
        self.query_one("#api-key", Input).value = s.llm_api_key
        self._update_key_status()
        self.query_one("#model", Input).value = s.llm_model
        model_presets = LLM_MODEL_PRESETS.get(s.llm_provider, [])
        model_preset_select = self.query_one("#model-preset", Select)
        model_preset_select.set_options([(m, m) for m in model_presets])
        if s.llm_model in model_presets:
            model_preset_select.value = s.llm_model
        self.query_one("#temperature", Input).value = str(s.llm_temperature)
        if s.llm_reasoning_effort in REASONING_EFFORTS:
            self.query_one("#reasoning", Select).value = s.llm_reasoning_effort
        if s.prompt_profile in PROMPT_PROFILES:
            self.query_one("#prompt-profile", Select).value = s.prompt_profile
        self.query_one("#reasoning-max-tokens", Input).value = str(s.llm_reasoning_max_tokens)
        self.query_one("#lens-url", Input).value = s.lens_base_url
        self.query_one("#lens-width", Input).value = str(s.lens_default_width)
        self.query_one("#lens-height", Input).value = str(s.lens_default_height)
        self.query_one("#lens-steps", Input).value = str(s.lens_default_steps)
        self.query_one("#lens-output-dir", Input).value = s.lens_output_dir
        self._previous_provider = s.llm_provider

    def on_select_changed(self, event: Select.Changed):
        if event.select.id == "model-preset":
            model_presets = LLM_MODEL_PRESETS.get(self._previous_provider, [])
            if event.value in model_presets:
                self.query_one("#model", Input).value = event.value
            return
        if event.select.id != "provider":
            return
        new_provider = event.value
        if new_provider not in LLM_PROVIDER_PRESETS:
            # Select always offers a blank "prompt" option; ignore it so
            # _previous_provider keeps tracking the last real provider.
            return
        old_preset = LLM_PROVIDER_PRESETS.get(self._previous_provider)
        new_preset = LLM_PROVIDER_PRESETS.get(new_provider)
        if old_preset and new_preset:
            field_map = {
                "base-url": "base_url",
                "api-key": "api_key",
                "model": "model",
            }
            for widget_id, preset_key in field_map.items():
                input_widget = self.query_one(f"#{widget_id}", Input)
                if input_widget.value == old_preset[preset_key]:
                    input_widget.value = new_preset[preset_key]
        model_presets = LLM_MODEL_PRESETS.get(new_provider, [])
        model_preset_select = self.query_one("#model-preset", Select)
        model_preset_select.set_options([(m, m) for m in model_presets])
        model_preset_select.value = Select.NULL
        self._previous_provider = new_provider

    async def _test_connection(self):
        status = self.query_one("#test-status", Static)
        base_url = self.query_one("#base-url", Input).value.rstrip("/")
        typed_key = self.query_one("#api-key", Input).value.strip()
        api_key = typed_key or self.app.settings.resolved_api_key()
        if not base_url:
            status.update("[#9c3d32]Enter a Base URL first.[/#9c3d32]")
            return
        status.update("[dim]Testing endpoint...[/dim]")
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as session:
                async with session.get(f"{base_url}/models", headers=headers) as resp:
                    if resp.status < 400:
                        status.update(f"[#5a7a4f]✓ Connected ({resp.status})[/#5a7a4f]")
                    else:
                        status.update(f"[#9c3d32]✗ HTTP {resp.status}[/#9c3d32]")
        except Exception as e:
            status.update(f"[#9c3d32]✗ {escape(str(e)[:80])}[/#9c3d32]")

    async def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "test":
            await self._test_connection()
            return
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
            profile = self.query_one("#prompt-profile", Select).value
            if profile in PROMPT_PROFILES:
                s.prompt_profile = profile
            reasoning = self.query_one("#reasoning", Select).value
            s.llm_reasoning_effort = reasoning if reasoning in REASONING_EFFORTS else ""
            try:
                s.llm_reasoning_max_tokens = max(
                    0, int(self.query_one("#reasoning-max-tokens", Input).value))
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
