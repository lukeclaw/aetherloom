from rpg_framework.core.schema import GameState


class PromptCompiler:
    """Compiles prompts by injecting state into Gemma's context window."""

    SYSTEM_TEMPLATE = """You are the narrator of a text-based RPG. The player's character is {character_name}.

Current Location: {location}
Location Description: {location_description}
Health: {health}/{max_health} | Mana: {mana}/{max_mana} | Stamina: {stamina}/{max_stamina}
Level: {level} | XP: {xp}
Difficulty: {difficulty}
Playstyle: {playstyle}

Active Status Effects: {status_effects}
Inventory: {inventory}

{encounter_context}

ALWAYS respond with a valid JSON object containing these fields:
- "narrative": The story text to display to the player (required, non-empty string)
- "health_change": Integer change to health (0 if no change; negative for damage, positive for healing)
- "mana_change": Integer change to mana (0 if no change)
- "stamina_change": Integer change to stamina (0 if no change)
- "xp_gained": Integer XP gained (0 if none)
- "location_change": New location name or null
- "location_description": New location description or null
- "active_encounter": Current encounter name or null
- "actions": List of suggested player actions (e.g., ["Attack", "Run", "Investigate"])

Interpret the player's action and determine appropriate state changes. Be generous with consequences—environmental hazards should cause damage, exertion should drain stamina, victories should grant XP.

Keep the narrative engaging and consistent with the active difficulty and playstyle."""

    def compile(self, state: GameState, user_input: str) -> str:
        status_effects = ", ".join(se.name for se in state.character.status_effects) or "None"
        inventory = ", ".join(item.name for item in state.character.inventory) or "Empty"
        encounter_context = (
            f"Active Encounter: {state.world.active_encounter}"
            if state.world.active_encounter
            else "Active Encounter: None"
        )

        system_prompt = self.SYSTEM_TEMPLATE.format(
            character_name=state.character.name,
            location=state.world.current_location,
            location_description=state.world.location_description,
            health=state.character.health,
            max_health=state.character.max_health,
            mana=state.character.mana,
            max_mana=state.character.max_mana,
            stamina=state.character.stamina,
            max_stamina=state.character.max_stamina,
            level=state.character.level,
            xp=state.character.xp,
            difficulty=state.config.difficulty.value,
            playstyle=state.config.playstyle.value,
            status_effects=status_effects,
            inventory=inventory,
            encounter_context=encounter_context,
        )

        return f"{system_prompt}\n\nPlayer input: {user_input}"
