import json
from datetime import datetime

from pydantic import ValidationError
from rich.markup import escape

from textual.screen import Screen
from textual.widgets import Static, ListView, ListItem
from textual.containers import Vertical

from rpg_framework.tui.screens.settings import SettingsScreen


HEADER_CLASS = "section-header"


class TitleScreen(Screen):
    """Title screen with save browser and new-game entry point."""

    DEFAULT_CSS = """
    TitleScreen {
        align: center middle;
        background: #f5f0e8;
    }

    #title-box {
        width: 40;
        height: auto;
        margin-bottom: 2;
        content-align: center middle;
    }

    #title {
        text-style: bold;
        color: #3a352a;
        width: 100%;
        text-align: center;
    }

    #subtitle {
        color: #6b6355;
        width: 100%;
        text-align: center;
    }

    #save-list {
        width: 56;
        height: 18;
        border: solid #b8ad9e;
        background: #e8e0d0;
    }

    ListItem {
        padding: 0 1;
        color: #3a352a;
    }

    ListItem > Static {
        color: #3a352a;
        padding: 0 1;
    }

    ListItem:focus {
        background: #d4cbb8;
    }

    ListItem.section-header {
        color: #8a8270;
        padding: 0 1;
    }

    ListItem.section-header > Static {
        color: #8a8270;
        text-style: italic;
    }

    ListItem.autosave-item > Static {
        color: #8a8270;
    }

    #hint {
        width: 56;
        margin-top: 1;
        color: #6b6355;
        text-align: center;
    }
    """

    BINDINGS = [("escape", "dismiss_if_in_game", "Back")]

    def action_dismiss_if_in_game(self) -> None:
        if len(self.app.screen_stack) > 2:
            self.app.pop_screen()

    def _preview_line(self, slot: str, mtime: datetime) -> str:
        time_str = mtime.strftime("%b %d %H:%M")
        path = self.app.state_manager.SAVE_DIR / f"{slot}.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            char = data.get("character", {})
            world = data.get("world", {})
            name = escape(str(char.get("name", "Wanderer")))
            lvl = char.get("level", 1)
            loc = escape(str(world.get("current_location", "the unknown")))
            turns = world.get("turn_count", 0)
            return f"  {escape(slot)} [dim]({time_str})[/dim]\n    [dim]{name} Lv.{lvl} · {loc} · T{turns}[/dim]"
        except Exception:
            return f"  {escape(slot)} [dim]({time_str})[/dim]"

    def compose(self):
        with Vertical(id="title-box"):
            yield Static("AETHERLOOM", id="title")
            yield Static("A Text Adventure Powered by AI", id="subtitle")
        yield ListView(id="save-list")
        yield Static("\u2191/\u2193 navigate  \u00b7 Enter select", id="hint")

    def on_mount(self):
        list_view = self.query_one("#save-list", ListView)
        saves = self.app.state_manager.list_saves()
        manual_saves = self.app.state_manager.list_manual_saves()
        autosave_info = next(((s, t) for s, t in saves if s == "autosave"), None)

        self._items: list[tuple[str, str | None]] = []

        self._items.append(("action", "new"))
        list_view.append(ListItem(Static("\u2726  New Adventure")))

        if autosave_info:
            self._items.append(("header", None))
            header = ListItem(Static("── Resume ──"), classes=HEADER_CLASS)
            list_view.append(header)

            self._items.append(("autosave", None))
            preview = self._preview_line("autosave", autosave_info[1])
            list_view.append(ListItem(Static(f"  \u25b6{preview.lstrip()}"), classes="autosave-item"))

        if manual_saves:
            self._items.append(("header", None))
            header = ListItem(Static("── Saved Stories ──"), classes=HEADER_CLASS)
            list_view.append(header)

            for slot, mtime in manual_saves:
                self._items.append(("save", slot))
                list_view.append(ListItem(Static(self._preview_line(slot, mtime))))

        self._items.append(("header", None))
        list_view.append(ListItem(Static("── Settings ──"), classes=HEADER_CLASS))

        self._items.append(("settings", None))
        list_view.append(ListItem(Static("  \u2699 Configure LLM Provider")))

        list_view.focus()

    def on_list_view_selected(self, event: ListView.Selected):
        list_view = self.query_one("#save-list", ListView)
        index = list_view.index
        if index is None or index >= len(self._items):
            return
        item_type, data = self._items[index]

        if item_type == "header":
            return
        elif item_type == "action" and data == "new":
            self.app.current_slot = "autosave"
            self.app.state_manager.reset()
            self._start_game()
        elif item_type == "autosave":
            self._load_and_start("autosave")
        elif item_type == "save" and data is not None:
            self._load_and_start(data)
        elif item_type == "settings":
            self.app.push_screen(SettingsScreen())

    def _load_and_start(self, slot: str):
        """Open a save, or say why it could not be opened.

        A save that fails to parse used to crash the app here — this screen
        had no handler, so the traceback escaped before the game ever started.
        """
        try:
            self.app.state_manager.load(slot)
        except FileNotFoundError:
            self._show_error(f"Save \"{slot}\" is gone.")
            return
        except (json.JSONDecodeError, ValidationError, OSError) as e:
            self._show_error(f"Cannot open \"{slot}\": {type(e).__name__}")
            return
        self.app.current_slot = slot
        self._start_game()

    def _show_error(self, message: str):
        self.query_one("#hint", Static).update(f"[bold red]{escape(message)}[/bold red]")

    def _start_game(self):
        narrative = self.app.query_one("#narrative")
        actions_pane = self.app.query_one("#actions")
        state = self.app.state_manager.get_state()
        if state.world.turns or state.world.narrative_history:
            narrative.replay_history(state)
            if state.world.last_actions:
                actions_pane.set_actions(state.world.last_actions)
        else:
            narrative.clear()
            narrative.show_init_message()
        self.app._update_stats()
        self.app.pop_screen()
