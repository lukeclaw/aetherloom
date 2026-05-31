from rpg_framework.core.schema import GameState, StateDelta


class StateManager:
    """Source of truth for the game session. Handles state mutations via deltas."""

    def __init__(self):
        self.state = GameState()

    def apply_delta(self, delta: StateDelta) -> GameState:
        """Apply a StateDelta returned by the LLM engine to the current state."""

        # --- Character name ---
        if delta.character_name is not None:
            self.state.character.name = delta.character_name

        # --- Level & max stat caps ---
        self.state.character.level += delta.level_change
        self.state.character.max_health += delta.max_health_change
        self.state.character.max_mana += delta.max_mana_change
        self.state.character.max_stamina += delta.max_stamina_change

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
        self.state.character.xp += delta.xp_gained

        # --- Location / encounter ---
        if delta.location_change is not None:
            self.state.world.current_location = delta.location_change
        if delta.location_description is not None:
            self.state.world.location_description = delta.location_description
        if delta.active_encounter is not None:
            self.state.world.active_encounter = delta.active_encounter

        # --- Inventory (incremental) ---
        if delta.inventory_added is not None:
            self.state.character.inventory.append(delta.inventory_added)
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

        # --- Quest ---
        if delta.current_quest is not None:
            self.state.world.current_quest = delta.current_quest

        # --- Framework config ---
        if delta.difficulty is not None:
            self.state.config.difficulty = delta.difficulty
        if delta.playstyle is not None:
            self.state.config.playstyle = delta.playstyle

        # --- Narrative history ---
        if delta.narrative:
            self.state.world.narrative_history.append(delta.narrative)
        self.state.world.turn_count += 1

        return self.state

    def get_state(self) -> GameState:
        return self.state
