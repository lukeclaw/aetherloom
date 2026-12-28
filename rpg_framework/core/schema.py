from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class DifficultyLevel(str, Enum):
    EASY = "easy"
    NORMAL = "normal"
    HARD = "hard"
    HARDCORE = "hardcore"


class Playstyle(str, Enum):
    IMMERSIVE_SIM = "immersive_sim"
    NARRATIVE_DRIVEN = "narrative_driven"
    TACTICAL = "tactical"
    SPEED_RUN = "speed_run"


class StatusEffect(BaseModel):
    name: str
    duration: int = Field(description="Number of turns remaining")
    description: str


class InventoryItem(BaseModel):
    name: str
    quantity: int = 1
    equipped: bool = False
    description: str = ""


class Skill(BaseModel):
    name: str
    level: int = 1
    description: str = ""


class Equipment(BaseModel):
    name: str
    slot: str = Field(description="e.g., 'weapon', 'armor', 'accessory'")
    bonuses: str = ""


class CharacterSheet(BaseModel):
    name: str = "Wanderer"
    # Current vitals have no fixed ceiling: their real bound is the matching
    # max_*, which levelling raises. A literal `le=100` here made every save
    # written after a max_health increase fail to load, because Pydantic does
    # not validate on assignment but does validate on model_validate().
    # StateManager.apply_delta() is what enforces 0 <= value <= max.
    health: int = Field(default=100, ge=0)
    max_health: int = Field(default=100, ge=1)
    mana: int = Field(default=50, ge=0)
    max_mana: int = Field(default=50, ge=1)
    stamina: int = Field(default=75, ge=0)
    max_stamina: int = Field(default=75, ge=1)
    level: int = Field(default=1, ge=1)
    xp: int = Field(default=0, ge=0)
    status_effects: list[StatusEffect] = []
    inventory: list[InventoryItem] = []
    equipment: list[Equipment] = []
    skills: list[Skill] = []


class Turn(BaseModel):
    user_input: str = ""
    narrative: str = ""
    thinking: str = ""
    location: str = ""
    summary: str = ""


class Quest(BaseModel):
    title: str
    objective: str
    completed: bool = False


class WorldState(BaseModel):
    current_location: str = "the unknown"
    location_description: str = "Your story has yet to be written..."
    active_encounter: Optional[str] = None
    turn_count: int = Field(default=0, ge=0)
    narrative_history: list[str] = Field(default_factory=list)
    current_quest: Optional[Quest] = None
    last_actions: list[str] = []
    turns: list[Turn] = Field(default_factory=list)
    key_facts: list[str] = Field(default_factory=list)


class FrameworkConfig(BaseModel):
    difficulty: DifficultyLevel = DifficultyLevel.NORMAL
    playstyle: Playstyle = Playstyle.IMMERSIVE_SIM
    context_token_usage: int = Field(default=0, ge=0)
    max_context_tokens: int = Field(default=2048, ge=1)


class GameState(BaseModel):
    character: CharacterSheet = Field(default_factory=CharacterSheet)
    world: WorldState = Field(default_factory=WorldState)
    config: FrameworkConfig = Field(default_factory=FrameworkConfig)


class StateDelta(BaseModel):
    """Represents changes returned by the LLM engine to update state.
    Every field is optional — only include what the narrative changes.
    """
    # Core stat deltas
    health_change: int = 0
    mana_change: int = 0
    stamina_change: int = 0
    xp_gained: int = 0
    level_change: int = 0
    max_health_change: int = 0
    max_mana_change: int = 0
    max_stamina_change: int = 0

    # Character mutations
    character_name: Optional[str] = None

    # Location / encounter
    location_change: Optional[str] = None
    location_description: Optional[str] = None
    active_encounter: Optional[str] = None

    # Inventory (single item or list of items added in one turn)
    inventory_added: Optional[InventoryItem | list[InventoryItem]] = None
    inventory_removed: Optional[str] = None

    # Status effects (incremental)
    status_effect_added: Optional[StatusEffect] = None
    status_effect_removed: Optional[str] = None

    # Full-replacement lists (omit to leave unchanged)
    equipment: Optional[list[Equipment]] = None
    skills: Optional[list[Skill]] = None
    status_effects: Optional[list[StatusEffect]] = None

    # Quest
    current_quest: Optional[Quest] = None

    # Key facts (single fact or list of facts added in one turn)
    key_facts_added: Optional[str | list[str]] = None
    key_facts_removed: Optional[str] = None

    # Framework config
    difficulty: Optional[DifficultyLevel] = None
    playstyle: Optional[Playstyle] = None

    # Narrative
    narrative: str = ""
    actions: list[str] = []
