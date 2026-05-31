from datetime import datetime

from textual.screen import Screen
from textual.widgets import Static, ListView, ListItem
from textual.containers import Vertical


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
        height: 12;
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
        list_view.append(ListItem(Static("\u2726  New Adventure")))
        saves = self.app.state_manager.list_saves()
        for slot, mtime in saves:
            time_str = mtime.strftime("%b %d  %H:%M")
            list_view.append(ListItem(Static(f"  {slot}  ({time_str})")))
        list_view.focus()

    def on_list_view_selected(self, event: ListView.Selected):
        list_view = self.query_one("#save-list", ListView)
        index = list_view.index
        if index == 0:
            self.app.current_slot = "autosave"
            self.app.state_manager.reset()
            self._start_game()
        else:
            saves = self.app.state_manager.list_saves()
            slot = saves[index - 1][0]
            self.app.current_slot = slot
            self.app.state_manager.load(slot)
            self._start_game()

    def _start_game(self):
        narrative = self.app.query_one("#narrative")
        actions_pane = self.app.query_one("#actions")
        state = self.app.state_manager.get_state()
        if state.world.narrative_history:
            narrative.replay_history(state)
            if state.world.last_actions:
                actions_pane.set_actions(state.world.last_actions)
        else:
            narrative.clear()
            narrative.show_init_message()
        self.app._update_stats()
        self.app.pop_screen()
