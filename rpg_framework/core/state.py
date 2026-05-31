from rpg_framework.core.schema import GameState, InventoryItem, StateDelta


class StateManager:
    """Source of truth for the game session. Handles state mutations via deltas."""

    def __init__(self):
        self.state = GameState()

    def apply_delta(self, delta: StateDelta) -> GameState:
        """Apply a StateDelta returned by the LLM engine to the current state."""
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

        if delta.location_change:
            self.state.world.current_location = delta.location_change
        if delta.location_description:
            self.state.world.location_description = delta.location_description
        if delta.active_encounter:
            self.state.world.active_encounter = delta.active_encounter

        if delta.inventory_added:
            self.state.character.inventory.append(InventoryItem(name=delta.inventory_added))
        if delta.inventory_removed:
            self.state.character.inventory = [
                item for item in self.state.character.inventory if item.name != delta.inventory_removed
            ]
        if delta.status_effect_added:
            self.state.character.status_effects.append(delta.status_effect_added)
        if delta.status_effect_removed:
            self.state.character.status_effects = [
                se for se in self.state.character.status_effects if se.name != delta.status_effect_removed
            ]

        if delta.narrative:
            self.state.world.narrative_history.append(delta.narrative)
        self.state.world.turn_count += 1

        return self.state

    def get_state(self) -> GameState:
        return self.state
