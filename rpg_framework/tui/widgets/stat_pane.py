from rich.markup import escape
from textual.widgets import Static

from rpg_framework.core.schema import GameState

BAR_WIDTH = 10


def _vital_bar(label: str, current: int, maximum: int, color: str) -> str:
    maximum = max(1, maximum)
    ratio = max(0.0, min(1.0, current / maximum))
    filled = round(ratio * BAR_WIDTH)
    empty = BAR_WIDTH - filled
    bar = f"[{color}]{'█' * filled}[/][#c8beae]{'░' * empty}[/]"
    return f"  {label:<3} {bar} {current:>3d}/{maximum}"


class StatPane(Static):
    """Displays character vitals, inventory, quest, encounter, and key facts."""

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
        cfg = self._state.config

        hp_ratio = char.health / max(1, char.max_health)
        if hp_ratio <= 0.3:
            hp_color = "#9c3d32"  # brick red
        elif hp_ratio <= 0.6:
            hp_color = "#a87028"  # warm amber
        else:
            hp_color = "#5a7a4f"  # sage green

        lines = [
            f"[bold]{escape(char.name)}[/bold] [dim]· Lv.{char.level} · {char.xp} XP[/dim]",
            "",
            "[bold #6e5a3a]Vitals[/]",
            _vital_bar("HP", char.health, char.max_health, hp_color),
            _vital_bar("MP", char.mana, char.max_mana, "#4e6f78"),
            _vital_bar("STM", char.stamina, char.max_stamina, "#9c7838"),
            "",
        ]

        if world.active_encounter:
            lines.extend([
                "[bold #9c3d32]Encounter[/]",
                f"  {escape(world.active_encounter)}",
                "",
            ])

        if world.current_quest:
            mark = "✓" if world.current_quest.completed else "○"
            lines.extend([
                "[bold #6e5a3a]Quest[/]",
                f"  {mark} [bold]{escape(world.current_quest.title)}[/bold]",
                f"  [dim]{escape(world.current_quest.objective)}[/dim]",
                "",
            ])

        if char.inventory:
            lines.append("[bold #6e5a3a]Inventory[/]")
            for item in char.inventory:
                label = escape(item.name)
                if item.quantity > 1:
                    label += f" x{item.quantity}"
                if item.equipped:
                    label += " [dim](eq)[/dim]"
                lines.append(f"  · {label}")
            lines.append("")

        if char.equipment:
            lines.extend([
                "[bold #6e5a3a]Equipment[/]",
                *[f"  [dim]{escape(e.slot)}:[/dim] {escape(e.name)}" for e in char.equipment],
                "",
            ])

        if char.skills:
            lines.extend([
                "[bold #6e5a3a]Skills[/]",
                *[f"  · {escape(s.name)} [dim]Lv.{s.level}[/dim]" for s in char.skills],
                "",
            ])

        if char.status_effects:
            lines.extend([
                "[bold #6e5a3a]Status[/]",
                *[f"  · {escape(se.name)} [dim]({se.duration}t)[/dim]"
                  for se in char.status_effects],
                "",
            ])

        lines.extend([
            "[bold #6e5a3a]Location[/]",
            f"  {escape(world.current_location)}",
            "",
        ])

        if world.key_facts:
            lines.append(f"[bold #6e5a3a]Journal[/] [dim]({len(world.key_facts)})[/dim]")
            shown = world.key_facts[-3:]
            for fact in shown:
                snippet = fact if len(fact) <= 72 else fact[:69].rsplit(" ", 1)[0] + "..."
                lines.append(f"  [dim]– {escape(snippet)}[/dim]")
            if len(world.key_facts) > 3:
                lines.append("  [dim italic]/facts to view all[/dim italic]")
            lines.append("")

        lines.append(
            f"[dim]Turn {world.turn_count} · {cfg.difficulty.value} · {cfg.playstyle.value.replace('_', ' ')}[/dim]"
        )

        return "\n".join(lines)
