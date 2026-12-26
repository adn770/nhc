"""At the edge of a chasm, or of molten rock.

The player walking into either is asked first, or stopped. With
something to climb by one gets down unhurt; a jump is quicker. A plank
makes a way over either, if the far side is near enough.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from nhc.core.actions._base import Action, HoldAction
from nhc.core.actions._movement import BumpAction, MoveAction
from nhc.core.events import (
    Event, FurnitureUsed, LevelEntered, MessageEvent,
)
from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.model import Decor, Terrain
from nhc.i18n import t
from nhc.rules.combat import apply_damage
from nhc.utils.rng import roll_dice

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.dungeon.model import Level

LINES = frozenset({"rope", "rope_ladder", "chain", "grappling_hook"})
FALL = "2d6"
PLANK = 2               # squares that a plank reaches over


def _carried(world: "World", actor: int, *kinds: str) -> int | None:
    """The first thing in the pack that is of some kinds."""
    pack = world.get_component(actor, "Inventory")
    return next((
        item for item in (pack.slots if pack else ())
        if (known := world.get_component(item, "RegistryId")) is not None
        and known.item_id in kinds), None)


def _has_a_line(world: "World", actor: int) -> bool:
    return _carried(world, actor, *LINES) is not None


def gap(level: "Level", here: tuple[int, int],
        step: tuple[int, int]) -> list[tuple[int, int]]:
    """The squares from an edge to the far side, if a plank is as long
    as that, and there is something there for it to lie on."""
    if 0 not in step:
        return []
    way: list[tuple[int, int]] = []
    at = (here[0] + step[0], here[1] + step[1])
    while (tile := level.tile_at(*at)) is not None and (
            tile.is_hole) and len(way) < PLANK:
        if edge_blocks_movement(level, (at[0] - step[0], at[1] - step[1]),
                                at):
            return []
        way.append(at)
        at = (at[0] + step[0], at[1] + step[1])
    solid = tile is not None and not tile.is_hole and tile.terrain not in (
        Terrain.WALL, Terrain.VOID, Terrain.WATER)
    return way if solid else []


class LayPlankAction(Action):
    """Make a way over a gap with a plank from the pack. It stays."""

    def __init__(self, actor: int, way: list[tuple[int, int]],
                 along: bool) -> None:
        super().__init__(actor)
        self.way = sorted(way)
        self.along = along      # from west to east

    async def validate(self, world: "World", level: "Level") -> bool:
        return bool(self.way) and _carried(
            world, self.actor, "plank") is not None

    async def execute(self, world: "World", level: "Level") -> list[Event]:
        plank = _carried(world, self.actor, "plank")
        world.get_component(self.actor, "Inventory").slots.remove(plank)
        world.destroy_entity(plank)
        for at in self.way:
            level.tile_at(*at).boarded = True
        x, y = self.way[0]
        off = (len(self.way) - 1) / 2
        level.decor.append(Decor(
            "duckboard", x, y, facing="south" if self.along else "east",
            dx=off if self.along else 0.0, dy=0.0 if self.along else off,
            long=len(self.way), used=True))
        return [MessageEvent(text=t("brink.laid")),
                FurnitureUsed(entity=self.actor, x=x, y=y)]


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
    if (tile is None or not tile.is_hole
            or edge_blocks_movement(level, here, ahead)
            or not isinstance(action.resolve(world, level), MoveAction)):
        return action
    lava = tile.terrain is Terrain.LAVA
    way = (gap(level, here, (action.dx, action.dy))
           if _carried(world, action.actor, "plank") is not None else [])
    if lava and (prompt_fn is None or not way):
        return HoldAction(action.actor, t("brink.lava"))
    if prompt_fn is None:
        return HoldAction(action.actor, t("brink.back"))
    # The safe answer first, for whoever was only walking fast.
    options = [("back", t("brink.step_back"))]
    if way:
        options.append(("lay", t("brink.lay")))
    if not lava:
        if _has_a_line(world, action.actor):
            options.append(("climb", t("brink.climb")))
        options.append(("jump", t("brink.jump")))
    choice = prompt_fn(t("brink.title_lava" if lava else "brink.title"),
                       options)
    if choice == "lay" and way:
        return LayPlankAction(action.actor, way, along=bool(action.dx))
    if choice in ("climb", "jump"):
        return LeapAction(action.actor, climb=choice == "climb")
    return HoldAction(action.actor, t("brink.back"))
