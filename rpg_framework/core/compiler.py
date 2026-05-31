import random
from pathlib import Path

from rpg_framework.core.schema import GameState


def _load_hints() -> list[str]:
    path = Path(__file__).resolve().parent.parent / "assets" / "first_turn_hints.txt"
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text().splitlines() if line.strip() and not line.startswith("#")]


FIRST_TURN_HINTS = _load_hints() or ["a landscape unlike any you have seen before"]


class PromptCompiler:
    """Compiles prompts by injecting state into Gemma's context window."""

    SYSTEM_TEMPLATE = """You are the narrator of a text-based RPG. Every response must advance the story.

Note: If the location is "the unknown", this is the very first turn. Establish the opening scene. Setting hint: {first_turn_hint}

===== CURRENT STATE =====
Character: {character_name}
Level: {level} | XP: {xp}
Health: {health}/{max_health}
Mana: {mana}/{max_mana}
Stamina: {stamina}/{max_stamina}
Location: {location}
{location_description}
Difficulty: {difficulty} | Playstyle: {playstyle}
{encounter_context}
Status Effects: {status_effects}
Inventory: {inventory}
Equipment: {equipment}
Skills: {skills}
Quest: {quest}
=========================

Respond with a JSON object. Include ONLY the fields that change — omit everything else.

FIELD REFERENCE:

--- Narrative ---
"narrative" (string, required): Story text to display. Always include this.

--- Stat Deltas (integers; 0 = no change) ---
"health_change": Negative = damage, positive = healing
"mana_change": Negative = spell cost, positive = restore
"stamina_change": Negative = exertion, positive = rest
"xp_gained": XP rewarded
"level_change": Levels gained
"max_health_change": Permanent max HP increase/decrease
"max_mana_change": Permanent max MP increase/decrease
"max_stamina_change": Permanent max STM increase/decrease

--- Location / Encounter ---
"location_change": New location name (string) or null
"location_description": New description (string) or null
"active_encounter": Encounter name (string) or null

--- Inventory (incremental) ---
"inventory_added": Object with "name", "quantity" (default 1), "equipped" (default false), "description" (default "")
"inventory_removed": Item name to remove (string)

--- Status Effects (incremental) ---
"status_effect_added": Object with "name", "duration" (turns), "description"
"status_effect_removed": Status effect name to remove (string)

--- Full Replacement Lists (omit to leave unchanged) ---
"status_effects": Array of {{"name", "duration", "description"}} — replaces ALL status effects

--- Quest ---
"current_quest": Object with "title", "objective", "completed" (default false) or null to clear

--- Suggested Actions ---
"actions": Array of action strings the player can choose from next turn

EXAMPLE:
{{"narrative": "You swing the rusted sword at the goblin...", "health_change": -5, "xp_gained": 10, "inventory_added": {{"name": "Goblin Ear", "quantity": 1}}, "actions": ["Search the body", "Press deeper into the cave", "Head back to town"]}}

Be generous with consequences. Environmental hazards cause damage, exertion drains stamina, victories grant XP and loot. Keep the narrative tight and consistent with the active difficulty and playstyle."""

    def _fmt_status_effects(self, state: GameState) -> str:
        if not state.character.status_effects:
            return "None"
        return "; ".join(f"{se.name} ({se.duration} turns: {se.description})" for se in state.character.status_effects)

    def _fmt_inventory(self, state: GameState) -> str:
        if not state.character.inventory:
            return "Empty"
        items = []
        for item in state.character.inventory:
            label = item.name
            if item.quantity > 1:
                label += f" x{item.quantity}"
            if item.equipped:
                label += " [equipped]"
            if item.description:
                label += f" ({item.description})"
            items.append(label)
        return "; ".join(items)

    def _fmt_equipment(self, state: GameState) -> str:
        if not state.character.equipment:
            return "None"
        return "; ".join(f"{e.slot}: {e.name}" + (f" ({e.bonuses})" if e.bonuses else "") for e in state.character.equipment)

    def _fmt_skills(self, state: GameState) -> str:
        if not state.character.skills:
            return "None"
        return "; ".join(f"{s.name} (Lv.{s.level})" + (f" — {s.description}" if s.description else "") for s in state.character.skills)

    def _fmt_quest(self, state: GameState) -> str:
        q = state.world.current_quest
        if not q:
            return "None"
        status = "✓ Completed" if q.completed else "○ Active"
        return f"{q.title}: {q.objective} [{status}]"

    EQUIPMENT_TEMPLATE = """===== EQUIPMENT MANAGEMENT =====

Current Equipment:
{equipment}

The player says: "{user_input}"

Respond with a JSON object to update the character's equipment.
Include "equipment" (array of {{"name", "slot", "bonuses"}}) — replaces ALL equipment.
You may also include "narrative" to describe the change, and "actions" for suggested next moves.
Omit everything that does not change."""

    SKILLS_TEMPLATE = """===== SKILLS MANAGEMENT =====

Current Skills:
{skills}

The player says: "{user_input}"

Respond with a JSON object to update the character's skills.
Include "skills" (array of {{"name", "level" (default 1), "description"}}) — replaces ALL skills.
You may also include "narrative" to describe the change, and "actions" for suggested next moves.
Omit everything that does not change."""

    def compile_equipment(self, state: GameState, user_input: str) -> str:
        return self.EQUIPMENT_TEMPLATE.format(
            equipment=self._fmt_equipment(state),
            user_input=user_input,
        )

    def compile_skills(self, state: GameState, user_input: str) -> str:
        return self.SKILLS_TEMPLATE.format(
            skills=self._fmt_skills(state),
            user_input=user_input,
        )

    CONFIG_TEMPLATE = """===== CONFIGURATION =====

Character Name: {character_name}
Difficulty: {difficulty}
Playstyle: {playstyle}

The player says: "{user_input}"

Respond with a JSON object to update configuration.
Include any of these fields that change:
- "character_name": New name (string)
- "difficulty": "easy" | "normal" | "hard" | "hardcore"
- "playstyle": "immersive_sim" | "narrative_driven" | "tactical" | "speed_run"
You may also include "narrative" and "actions".
Omit everything that does not change."""

    def compile_config(self, state: GameState, user_input: str) -> str:
        return self.CONFIG_TEMPLATE.format(
            character_name=state.character.name,
            difficulty=state.config.difficulty.value,
            playstyle=state.config.playstyle.value,
            user_input=user_input,
        )

    ASK_TEMPLATE = """===== QUESTION =====

{state_context}

The player asks: "{user_input}"

Answer in JSON format:
{{"narrative": "Your detailed description here."}}

Do NOT change any stats, inventory, location, or other state.
Do NOT include "actions".
Only include "narrative"."""

    def compile_ask(self, state: GameState, user_input: str) -> str:
        encounter_context = (
            f"Active Encounter: {state.world.active_encounter}"
            if state.world.active_encounter
            else "Active Encounter: None"
        )
        state_context = (
            f"Character: {state.character.name}\n"
            f"Location: {state.world.current_location}\n"
            f"{state.world.location_description}\n"
            f"{encounter_context}"
        )
        return self.ASK_TEMPLATE.format(
            state_context=state_context,
            user_input=user_input,
        )

    def compile(self, state: GameState, user_input: str) -> str:
        encounter_context = (
            f"Active Encounter: {state.world.active_encounter}"
            if state.world.active_encounter
            else "Active Encounter: None"
        )

        first_turn_hint = ""
        if state.world.current_location == "the unknown":
            first_turn_hint = random.choice(FIRST_TURN_HINTS)

        system_prompt = self.SYSTEM_TEMPLATE.format(
            first_turn_hint=first_turn_hint,
            character_name=state.character.name,
            level=state.character.level,
            xp=state.character.xp,
            health=state.character.health,
            max_health=state.character.max_health,
            mana=state.character.mana,
            max_mana=state.character.max_mana,
            stamina=state.character.stamina,
            max_stamina=state.character.max_stamina,
            location=state.world.current_location,
            location_description=state.world.location_description,
            difficulty=state.config.difficulty.value,
            playstyle=state.config.playstyle.value,
            encounter_context=encounter_context,
            status_effects=self._fmt_status_effects(state),
            inventory=self._fmt_inventory(state),
            equipment=self._fmt_equipment(state),
            skills=self._fmt_skills(state),
            quest=self._fmt_quest(state),
        )

        return f"{system_prompt}\n\nPlayer input: {user_input}"
