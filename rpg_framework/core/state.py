import json
from datetime import datetime
from pathlib import Path

from rpg_framework.core.schema import GameState, StateDelta, Turn


def format_delta_summary(delta: StateDelta) -> str:
    """Build a compact plain-text summary of mechanical changes from a turn."""
    parts: list[str] = []

    def _signed(val: int, label: str):
        if val > 0:
            parts.append(f"+{val} {label}")
        elif val < 0:
            parts.append(f"\u2212{abs(val)} {label}")

    _signed(delta.level_change, "Lv")
    _signed(delta.max_health_change, "Max HP")
    _signed(delta.max_mana_change, "Max MP")
    _signed(delta.max_stamina_change, "Max STM")
    _signed(delta.health_change, "HP")
    _signed(delta.mana_change, "MP")
    _signed(delta.stamina_change, "STM")
    _signed(delta.xp_gained, "XP")

    if delta.inventory_added is not None:
        items = delta.inventory_added if isinstance(delta.inventory_added, list) else [delta.inventory_added]
        for item in items:
            qty = f" x{item.quantity}" if item.quantity > 1 else ""
            parts.append(f"+ {item.name}{qty}")
    if delta.inventory_removed is not None:
        parts.append(f"\u2212 {delta.inventory_removed}")

    if delta.status_effect_added is not None:
        parts.append(f"+ {delta.status_effect_added.name}")
    if delta.status_effect_removed is not None:
        parts.append(f"\u2212 {delta.status_effect_removed}")

    if "current_quest" in delta.model_fields_set:
        if delta.current_quest is None:
            parts.append("Quest cleared")
        elif delta.current_quest.completed:
            parts.append(f"\u2713 {delta.current_quest.title}")
        else:
            parts.append(f"\u25cb {delta.current_quest.title}")

    if delta.key_facts_added is not None:
        facts = delta.key_facts_added if isinstance(delta.key_facts_added, list) else [delta.key_facts_added]
        if len(facts) == 1:
            parts.append("+ Fact noted")
        elif facts:
            parts.append(f"+ {len(facts)} facts noted")

    return " \u00b7 ".join(parts)


class StateManager:
    """Source of truth for the game session. Handles state mutations via deltas."""

    SAVE_DIR = Path.home() / ".aetherloom" / "saves"

    # How many turns can be taken back. Checkpoints are in memory only and do
    # not survive a reload, so this is a session-length undo, not a save
    # history.
    HISTORY_LIMIT = 10

    def __init__(self):
        self.state = GameState()
        self._history: list[tuple[GameState, str]] = []

    def reset(self):
        self.state = GameState()
        self._history = []

    def checkpoint(self, user_input: str):
        """Record the state from before a turn, so it can be taken back.

        Call this before the turn's Turn object is appended and before its
        delta is applied, so rolling back also removes the placeholder a
        failed turn would leave behind.
        """
        self._history.append((self.state.model_copy(deep=True), user_input))
        del self._history[:-self.HISTORY_LIMIT]

    def can_rollback(self) -> bool:
        return bool(self._history)

    def rollback(self) -> str | None:
        """Restore the state from before the last checkpoint.

        Returns the input that produced the discarded turn, or None when there
        is nothing left to take back.
        """
        if not self._history:
            return None
        self.state, user_input = self._history.pop()
        return user_input

    def _clamp_vitals(self):
        """Pull current vitals back inside [0, max] after loading.

        Older saves can hold a current value above its max — apply_delta
        applies max_*_change before clamping, so a max decrease left the
        current value stranded above the new ceiling.
        """
        char = self.state.character
        char.health = max(0, min(char.max_health, char.health))
        char.mana = max(0, min(char.max_mana, char.mana))
        char.stamina = max(0, min(char.max_stamina, char.stamina))

    def _ensure_save_dir(self):
        self.SAVE_DIR.mkdir(parents=True, exist_ok=True)

    def save(self, slot: str) -> Path:
        self._ensure_save_dir()
        path = self.SAVE_DIR / f"{slot}.json"
        path.write_text(self.state.model_dump_json(indent=2), encoding="utf-8")
        return path

    def load(self, slot: str):
        path = self.SAVE_DIR / f"{slot}.json"
        if not path.exists():
            raise FileNotFoundError(f"Save '{slot}' not found")
        data = json.loads(path.read_text(encoding="utf-8"))
        self.state = GameState.model_validate(data)
        self._clamp_vitals()
        if not self.state.world.turns and self.state.world.narrative_history:
            self.state.world.turns = [
                Turn(narrative=entry) for entry in self.state.world.narrative_history
            ]

    def list_saves(self) -> list[tuple[str, datetime]]:
        self._ensure_save_dir()
        saves = []
        for path in sorted(self.SAVE_DIR.glob("*.json")):
            mtime = datetime.fromtimestamp(path.stat().st_mtime)
            saves.append((path.stem, mtime))
        return saves

    def list_manual_saves(self) -> list[tuple[str, datetime]]:
        return [(s, t) for s, t in self.list_saves() if s != "autosave"]

    def delete_save(self, slot: str) -> bool:
        """Delete a save. Returns False if there was nothing to delete."""
        path = self.SAVE_DIR / f"{slot}.json"
        if not path.exists():
            return False
        path.unlink()
        return True

    def apply_delta(self, delta: StateDelta, record_turn: bool = True) -> GameState:
        """Apply a StateDelta returned by the LLM engine to the current state.

        `record_turn` is False for /ask and the config commands. Their prompts
        return a "narrative" field too, so with it True they appended to
        narrative_history and advanced turn_count — three /ask calls reported
        "Turn: 4" to the model after a single played turn. Their real state
        changes (skills, equipment, difficulty, name) still apply.
        """

        # --- Character name ---
        if delta.character_name is not None:
            self.state.character.name = delta.character_name

        # --- Level & max stat caps (clamped to valid schema minimums) ---
        self.state.character.level = max(1, self.state.character.level + delta.level_change)
        self.state.character.max_health = max(1, self.state.character.max_health + delta.max_health_change)
        self.state.character.max_mana = max(1, self.state.character.max_mana + delta.max_mana_change)
        self.state.character.max_stamina = max(1, self.state.character.max_stamina + delta.max_stamina_change)

        # --- Core vitals (clamped to current maxes) ---
        self.state.character.health = max(
            0, min(self.state.character.max_health, self.state.character.health + delta.health_change)
        )
        self.state.character.mana = max(
            0, min(self.state.character.max_mana, self.state.character.mana + delta.mana_change)
        )
        self.state.character.stamina = max(
            0, min(self.state.character.max_stamina, self.state.character.stamina + delta.stamina_change)
        )
        self.state.character.xp = max(0, self.state.character.xp + delta.xp_gained)

        # --- Location / encounter ---
        if delta.location_change is not None:
            self.state.world.current_location = delta.location_change
        if delta.location_description is not None:
            self.state.world.location_description = delta.location_description
        if "active_encounter" in delta.model_fields_set:
            self.state.world.active_encounter = delta.active_encounter

        # --- Inventory (accept single item or list) ---
        if delta.inventory_added is not None:
            added_items = (
                delta.inventory_added
                if isinstance(delta.inventory_added, list)
                else [delta.inventory_added]
            )
            self.state.character.inventory.extend(added_items)
        if delta.inventory_removed is not None:
            self.state.character.inventory = [
                item for item in self.state.character.inventory
                if item.name != delta.inventory_removed
            ]

        # --- Status effects (incremental) ---
        if delta.status_effect_added is not None:
            self.state.character.status_effects.append(delta.status_effect_added)
        if delta.status_effect_removed is not None:
            self.state.character.status_effects = [
                se for se in self.state.character.status_effects
                if se.name != delta.status_effect_removed
            ]

        # --- Full-replacement lists ---
        if delta.equipment is not None:
            self.state.character.equipment = delta.equipment
        if delta.skills is not None:
            self.state.character.skills = delta.skills
        if delta.status_effects is not None:
            self.state.character.status_effects = delta.status_effects

        # --- Quest (use model_fields_set so explicit JSON null clears it) ---
        if "current_quest" in delta.model_fields_set:
            self.state.world.current_quest = delta.current_quest

        # --- Key facts (accept single fact or list) ---
        if delta.key_facts_added is not None:
            added_facts = (
                delta.key_facts_added
                if isinstance(delta.key_facts_added, list)
                else [delta.key_facts_added]
            )
            for fact in added_facts:
                if fact and fact not in self.state.world.key_facts:
                    self.state.world.key_facts.append(fact)
        if delta.key_facts_removed is not None:
            self.state.world.key_facts = [
                fact for fact in self.state.world.key_facts
                if fact != delta.key_facts_removed
            ]

        # --- Framework config ---
        if delta.difficulty is not None:
            self.state.config.difficulty = delta.difficulty
        if delta.playstyle is not None:
            self.state.config.playstyle = delta.playstyle

        # --- Actions ---
        if delta.actions:
            self.state.world.last_actions = list(delta.actions)

        # --- Narrative history ---
        if record_turn:
            if delta.narrative:
                self.state.world.narrative_history.append(delta.narrative)
            self.state.world.turn_count += 1

        return self.state

    def get_state(self) -> GameState:
        return self.state
