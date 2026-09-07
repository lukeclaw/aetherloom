from rich.markup import escape
from textual.widgets import Static

from rpg_framework.core.schema import GameState


class StatPane(Static):
    """Displays character vitals, inventory, and framework metadata.

    A Static rather than a bare Widget so that update() both stores the
    content and requests a repaint. The previous version assigned to an
    attribute and relied on some other event invalidating the screen, and it
    sat directly in the layout with no way to scroll — a populated character
    needs about 28 lines, so most of the pane was cut off and unreachable.
    Its parent is a VerticalScroll; this widget sizes to its content.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._state: GameState | None = None
        self.update("Loading...")

    def update_state(self, state: GameState):
        """Update the displayed stats with current state."""
        self._state = state
        self.update(self._build())

    def _build(self) -> str:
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

        if char.inventory:
            lines.append("━ Inventory ━")
            for item in char.inventory:
                label = escape(item.name)
                if item.quantity > 1:
                    label += f" x{item.quantity}"
                if item.equipped:
                    label += " [dim](equipped)[/dim]"
                lines.append(f"  {label}")
            lines.append("")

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
                *[f"  {escape(se.name)} [dim]({se.duration}t)[/dim]"
                  for se in char.status_effects],
                "",
            ])

        if world.current_quest:
            mark = "✓" if world.current_quest.completed else "○"
            lines.extend([
                "━ Quest ━",
                f"  {mark} {escape(world.current_quest.title)}",
                f"  {escape(world.current_quest.objective)}",
                "",
            ])

        lines.extend([
            "━ Location ━",
            f"  {escape(world.current_location)}",
        ])

        return "\n".join(lines)
