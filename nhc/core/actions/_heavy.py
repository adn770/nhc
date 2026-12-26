"""Heavy things can be pushed about, once there is nothing in them.

What is pushed goes on being in the way wherever it ends, of beasts as
well: a crate before a door keeps it shut. What can go no further is
dragged past instead, so that nobody is ever walled in by a barrel.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nhc.core.events import Event, FurnitureMoved, MessageEvent
from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.model import Decor, Terrain
from nhc.dungeon.placing import covered
from nhc.i18n import t
from nhc.rendering.things import THINGS
from nhc.utils.rng import d20

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.dungeon.model import Level

# What can be pushed, and what a die and one's strength have to reach.
WEIGHTS = {
    "barrel": 5, "mine-cart": 5, "round-table": 7, "hay-bale": 7,
    "sack-pile": 8, "crate": 8, "table": 8, "training-dummy": 8,
    "cage": 9, "cask": 10, "pedestal": 13, "anvil": 14,
    "stone-sphere": 11, "boulder": 14, "black-cube": 15, "statue": 16,
}


def can_be_pushed(decor: Decor) -> bool:
    return (decor.thing in WEIGHTS
            and covered(decor) == {(decor.x, decor.y)})


def _has_room(world: "World", level: "Level", level_id: str,
              here: tuple[int, int], there: tuple[int, int]) -> bool:
    tile = level.tile_at(*there)
    return (tile is not None and tile.walkable and not tile.feature
            and tile.terrain in (Terrain.FLOOR, Terrain.GRASS)
            and not edge_blocks_movement(level, here, there)
            and not any(
                (p.x, p.y) == there and p.level_id == level_id
                for _, _, p in world.query("BlocksMovement", "Position")))


def _put(level: "Level", decor: Decor, there: tuple[int, int]) -> None:
    """Move a thing, and what is laid on it."""
    here = decor.x, decor.y
    level.tile_at(*here).blocked = False
    level.tile_at(*there).blocked = True
    for other in level.decor:
        if other is decor or THINGS[other.thing].laid and (
                other.x, other.y) == here:
            other.x, other.y = there
    decor.shoved += 1


def push(world: "World", level: "Level", actor: int,
         decor: Decor, name: str) -> list[Event]:
    """Lean on a thing; nothing if it is not one to be moved."""
    pos = world.get_component(actor, "Position")
    here = decor.x, decor.y
    step = here[0] - pos.x, here[1] - pos.y
    tile = level.tile_at(*here)
    if not can_be_pushed(decor) or 0 not in step or not tile.blocked:
        return []
    stats = world.get_component(actor, "Stats")
    if d20() + getattr(stats, "strength", 0) < WEIGHTS[decor.thing]:
        return [MessageEvent(text=t("heavy.stuck", thing=name))]
    there = here[0] + step[0], here[1] + step[1]
    if _has_room(world, level, pos.level_id, here, there):
        _put(level, decor, there)
        said = "heavy.pushed"
    elif level.tile_at(pos.x, pos.y).feature:
        # Not onto the stairs, nor into a doorway.
        return [MessageEvent(text=t("heavy.no_room", thing=name))]
    else:
        there = pos.x, pos.y
        _put(level, decor, there)
        pos.x, pos.y = here
        said = "heavy.dragged"
    return [MessageEvent(text=t(said, thing=name)),
            FurnitureMoved(entity=actor, x=there[0], y=there[1])]
