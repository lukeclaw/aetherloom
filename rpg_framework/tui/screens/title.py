from datetime import datetime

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
        width: 40;
        height: 16;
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
        width: 40;
        margin-top: 1;
        color: #6b6355;
        text-align: center;
    }
    """

    def compose(self):
        with Vertical(id="title-box"):
            yield Static("AETHERLOOM", id="title")
            yield Static("A Text Adventure Powered by Local AI", id="subtitle")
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
            time_str = autosave_info[1].strftime("%b %d  %H:%M")
            list_view.append(ListItem(Static(f"  \u25b6 autosave  ({time_str})"), classes="autosave-item"))

        if manual_saves:
            self._items.append(("header", None))
            header = ListItem(Static("── Saved Stories ──"), classes=HEADER_CLASS)
            list_view.append(header)

            for slot, mtime in manual_saves:
                self._items.append(("save", slot))
                time_str = mtime.strftime("%b %d  %H:%M")
                list_view.append(ListItem(Static(f"  {slot}  ({time_str})")))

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
            self.app.current_slot = "autosave"
            self.app.state_manager.load("autosave")
            self._start_game()
        elif item_type == "save" and data is not None:
            self.app.current_slot = data
            self.app.state_manager.load(data)
            self._start_game()
        elif item_type == "settings":
            self.app.push_screen(SettingsScreen())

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
