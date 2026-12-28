import random
from pathlib import Path

from rpg_framework.core.schema import GameState


_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "system_prompts"


def _load(name: str) -> str:
    path = _PROMPTS_DIR / f"{name}.txt"
    return path.read_text(encoding="utf-8")


def _load_hints() -> list[str]:
    path = Path(__file__).resolve().parent.parent / "assets" / "first_turn_hints.txt"
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]


FIRST_TURN_HINTS = _load_hints() or ["a landscape unlike any you have seen before"]


def _trim_excerpt(text: str, limit: int = 1000) -> str:
    """Trim long text at a word boundary instead of mid-word."""
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    cut = cleaned[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut or cleaned[:limit]) + "..."


class PromptCompiler:
    """Compiles prompts by injecting current game state into the LLM prompt."""

    def __init__(self):
        self._templates: dict[str, str] = {}

    def _template(self, name: str) -> str:
        if name not in self._templates:
            self._templates[name] = _load(name)
        return self._templates[name]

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

    def _fmt_key_facts(self, state: GameState) -> str:
        if not state.world.key_facts:
            return "None"
        return "\n".join(f"- {fact}" for fact in state.world.key_facts)

    def _fmt_quest(self, state: GameState) -> str:
        q = state.world.current_quest
        if not q:
            return "None"
        status = "✓ Completed" if q.completed else "○ Active"
        return f"{q.title}: {q.objective} [{status}]"

    def compile_equipment(self, state: GameState, user_input: str) -> str:
        return self._template("equipment").format(
            equipment=self._fmt_equipment(state),
            user_input=user_input,
        )

    def compile_skills(self, state: GameState, user_input: str) -> str:
        return self._template("skills").format(
            skills=self._fmt_skills(state),
            user_input=user_input,
        )

    def compile_config(self, state: GameState, user_input: str) -> str:
        return self._template("config").format(
            character_name=state.character.name,
            difficulty=state.config.difficulty.value,
            playstyle=state.config.playstyle.value,
            user_input=user_input,
        )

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
        return self._template("ask").format(
            state_context=state_context,
            user_input=user_input,
        )

    def _fmt_story_so_far(self, state: GameState) -> str:
        turns = state.world.turns
        if not turns:
            history = state.world.narrative_history
            if not history:
                return ""
            entries = history[-3:]
            lines = ["===== STORY SO FAR (oldest to newest) ====="]
            for entry in entries:
                lines.append(_trim_excerpt(entry, 1000))
                lines.append("---")
            lines.append("=========================")
            return "\n".join(lines)
        recent = turns[-3:]
        lines = ["===== STORY SO FAR (oldest to newest) ====="]
        for turn in recent:
            if turn.user_input:
                lines.append(f"Player: {_trim_excerpt(turn.user_input, 200)}")
            if turn.narrative:
                lines.append(f"  {_trim_excerpt(turn.narrative, 1000)}")
            lines.append("---")
        lines.append("=========================")
        return "\n".join(lines)

    # "full" spells out every field and includes a worked example, which small
    # local models need to hold the two-part contract. "lean" states the same
    # contract once and trusts the model, and drops the instruction to repeat
    # the narrative inside the JSON — the engine records what it streamed, so
    # that copy was duplicated output.
    MAIN_TEMPLATES = {"full": "main", "lean": "main_lean"}

    def compile(self, state: GameState, user_input: str, profile: str = "full") -> str:
        encounter_context = (
            f"Active Encounter: {state.world.active_encounter}"
            if state.world.active_encounter
            else "Active Encounter: None"
        )

        # Only the opening turn gets this. It used to be a fixed line with the
        # hint interpolated, so every later turn still carried "this is the
        # very first turn. Establish the opening scene." followed by an empty
        # "Setting hint:".
        first_turn_note = ""
        if state.world.current_location == "the unknown":
            first_turn_note = (
                "Note: This is the very first turn. Establish the opening scene. "
                f"Setting hint: {random.choice(FIRST_TURN_HINTS)}"
            )

        template = self.MAIN_TEMPLATES.get(profile, "main")
        system_prompt = self._template(template).format(
            first_turn_note=first_turn_note,
            turn_count=state.world.turn_count,
            story_so_far=self._fmt_story_so_far(state),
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
            key_facts=self._fmt_key_facts(state),
            last_actions="; ".join(state.world.last_actions) if state.world.last_actions else "None",
        )

        return f"{system_prompt}\n\nPlayer input: {user_input}"
