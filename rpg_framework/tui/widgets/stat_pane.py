from rich.markup import escape
from textual.widget import Widget

from rpg_framework.core.schema import GameState


class StatPane(Widget):
    """Displays character vitals, inventory, and framework metadata."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._state: GameState = None

    def update_state(self, state: GameState):
        """Update the displayed stats with current state."""
        self._state = state

    def render(self) -> str:
        """Render the stat pane content."""
        if not self._state:
            return "Loading..."

        char = self._state.character
        world = self._state.world

        lines = [
            f"[bold]{escape(char.name)}[/bold] • Lv.{char.level}",
            "",
            "━ Vitals ━",
            f"  ❤️  {char.health:3d}/{char.max_health} HP",
            f"  💎 {char.mana:3d}/{char.max_mana} MP",
            f"  ⚡ {char.stamina:3d}/{char.max_stamina} STM",
            f"  ✦ {char.xp} XP",
            "",
        ]

        if char.equipment:
            lines.extend([
                "━ Equipment ━",
                *[f"  {escape(e.slot)}: {escape(e.name)}" for e in char.equipment],
                "",
            ])

        if char.skills:
            lines.extend([
                "━ Skills ━",
                *[f"  {escape(s.name)} (Lvl.{s.level})" for s in char.skills],
                "",
            ])

        if char.status_effects:
            lines.extend([
                "━ Status ━",
                *[f"  {escape(se.name)}" for se in char.status_effects],
                "",
            ])

        if world.current_quest:
            lines.extend([
                "━ Quest ━",
                f"  {escape(world.current_quest.title)}",
                f"  {escape(world.current_quest.objective)}",
                "",
            ])

        lines.extend([
            "━ Location ━",
            f"  {escape(world.current_location)}",
        ])

        return "\n".join(lines)
