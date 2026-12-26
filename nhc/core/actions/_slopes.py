"""High ground: what it is to stand on it, climb it and fall off it.

Knolls and crags are patches of the ground with a ``relief``. Whoever
is higher strikes and shoots better. Only a crag has to be climbed, and
only the hero, who is not at home there, may slip.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nhc.core.actions._helpers import _msg
from nhc.core.events import Event, MessageEvent
from nhc.i18n import t
from nhc.rules.combat import apply_damage
from nhc.utils.rng import d20, roll_dice

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.dungeon.model import Level

STEPS = {"knoll": 1, "crag": 1, "hollow": -1, "crater": -1}
HOLD = 7                # to be reached with a die and one's dexterity
TUMBLE = "1d4"
PUSHED = "1d6"


def height(level: "Level", x: int, y: int) -> int:
    return sum(STEPS[p.relief] for p in level.patches
               if p.relief and (x, y) in p.squares)


def cliffs(level: "Level", x: int, y: int) -> int:
    """How many faces of rock are below a square."""
    return sum(p.relief == "crag" and (x, y) in p.squares
               for p in level.patches)


def from_above(world: "World", level: "Level", one: int, other: int) -> int:
    """What the ground adds to a blow or a shot: one if ``one`` stands
    higher than ``other``, and minus one if it is lower."""
    a, b = (world.get_component(e, "Position") for e in (one, other))
    if a is None or b is None or not level.patches:
        return 0
    up = height(level, a.x, a.y) - height(level, b.x, b.y)
    return (up > 0) - (up < 0)


def _holds_on(world: "World", actor: int) -> bool:
    from nhc.core.actions._brink import _carried, _has_a_line
    status = world.get_component(actor, "StatusEffect")
    if status is not None and (status.levitating > 0 or status.flying > 0):
        return True
    stats = world.get_component(actor, "Stats")
    return (_has_a_line(world, actor) or _carried(world, actor, "ladder")
            or d20() + getattr(stats, "dexterity", 0) >= HOLD)


def climb(world: "World", level: "Level", actor: int,
          here: tuple[int, int], there: tuple[int, int],
          ) -> tuple[bool, list[Event]]:
    """Whether the hero gets from one square to the next, and what is
    said of it."""
    if not level.patches or not world.has_component(actor, "Player"):
        return True, []
    up = cliffs(level, *there) - cliffs(level, *here)
    if not up:
        return True, []
    held = _holds_on(world, actor)
    if up > 0:
        return held, [MessageEvent(text=t(
            "slopes.up" if held else "slopes.slip"))]
    if held:
        return True, [MessageEvent(text=t("slopes.down"))]
    health = world.get_component(actor, "Health")
    hurt = 0
    if health is not None:
        # A tumble hurts, but nobody dies of it.
        hurt = min(roll_dice(TUMBLE), max(0, health.current - 1))
        apply_damage(health, hurt)
    return True, [MessageEvent(text=t("slopes.fall", damage=hurt))]


def push_off(world: "World", level: "Level", target: int,
             beyond: tuple[int, int], events: list[Event]) -> bool:
    """Send someone over the edge of a crag. False if there is none, or
    no room below."""
    at = world.get_component(target, "Position")
    tile = level.tile_at(*beyond)
    if (cliffs(level, at.x, at.y) <= cliffs(level, *beyond)
            or not tile.walkable
            or any((p.x, p.y) == beyond and p.level_id == at.level_id
                   for _, _, p in world.query("Health", "Position"))):
        return False
    at.x, at.y = beyond
    events.append(MessageEvent(text=_msg(
        "shove.crag", world, target=target, damage=apply_damage(
            world.get_component(target, "Health"), roll_dice(PUSHED)))))
    return True
