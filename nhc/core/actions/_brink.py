"""At the edge of a chasm, or of molten rock.

The player walking into either is asked first, or stopped. With
something to climb by one gets down unhurt; a jump is quicker.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from nhc.core.actions._base import Action, HoldAction
from nhc.core.actions._movement import BumpAction, MoveAction
from nhc.core.events import Event, LevelEntered, MessageEvent
from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.model import Terrain
from nhc.i18n import t
from nhc.rules.combat import apply_damage
from nhc.utils.rng import roll_dice

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.dungeon.model import Level

LINES = frozenset({"rope", "rope_ladder", "chain", "grappling_hook"})
FALL = "2d6"


def _has_a_line(world: "World", actor: int) -> bool:
    pack = world.get_component(actor, "Inventory")
    return any(
        (known := world.get_component(item, "RegistryId")) is not None
        and known.item_id in LINES for item in (pack.slots if pack else ()))


class LeapAction(Action):
    """Go down a chasm to the floor below."""

    def __init__(self, actor: int, climb: bool) -> None:
        super().__init__(actor)
        self.climb = climb

    async def validate(self, world: "World", level: "Level") -> bool:
        return True

    async def execute(self, world: "World", level: "Level") -> list[Event]:
        if self.climb:
            text = t("brink.climbed")
        else:
            hurt = roll_dice(FALL)
            health = world.get_component(self.actor, "Health")
            if health is not None:
                apply_damage(health, hurt)
            text = t("brink.jumped", damage=hurt)
        return [
            MessageEvent(text=text),
            LevelEntered(entity=self.actor, level_id=level.id,
                         depth=level.depth + 1, fell=True)]


def at_the_brink(
    world: "World", level: "Level", action: Action,
    prompt_fn: Callable | None,
) -> Action:
    """``action``, unless it is the player's step over an edge."""
    if not isinstance(action, BumpAction) or not world.has_component(
            action.actor, "Player"):
        return action
    pos = world.get_component(action.actor, "Position")
    if pos is None:
        return action
    here, ahead = (pos.x, pos.y), (pos.x + action.dx, pos.y + action.dy)
    tile = level.tile_at(*ahead)
    if (tile is None or tile.terrain not in (Terrain.CHASM, Terrain.LAVA)
            or level.interior_edges
            and edge_blocks_movement(level, here, ahead)
            or not isinstance(action.resolve(world, level), MoveAction)):
        return action
    if tile.terrain is Terrain.LAVA:
        return HoldAction(action.actor, t("brink.lava"))
    if prompt_fn is None:
        return HoldAction(action.actor, t("brink.back"))
    # The safe answer first, for whoever was only walking fast.
    options = [("back", t("brink.step_back"))]
    if _has_a_line(world, action.actor):
        options.append(("climb", t("brink.climb")))
    options.append(("jump", t("brink.jump")))
    choice = prompt_fn(t("brink.title"), options)
    if choice in ("climb", "jump"):
        return LeapAction(action.actor, climb=choice == "climb")
    return HoldAction(action.actor, t("brink.back"))
