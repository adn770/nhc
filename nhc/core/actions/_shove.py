"""A blow beside a chasm, or molten rock, may send a foe into it.

Kept apart from ``_brink.py``, which is about where one steps oneself.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nhc.core.actions._death import strike_dead
from nhc.core.actions._helpers import _msg, tempered
from nhc.core.actions._slopes import cliffs, push_off
from nhc.core.events import Event, MessageEvent
from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.model import Terrain
from nhc.rules.combat import apply_damage, is_dead
from nhc.utils.rng import d20, roll_dice

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.dungeon.model import Level

FOOTING = 12            # to be beaten by whoever strikes
MOLTEN = "4d6"
# Who has wings, or no body to be pushed.
AIRBORNE = frozenset({
    "banshee", "bat", "cave_locust", "fell_spirit", "gargoyle", "giant_bat",
    "giant_bee", "giant_eagle", "harpy", "ill_omen_bird", "insect_swarm",
    "invisible_stalker", "mechanical_raven", "spectre", "stirge", "wraith",
    "wyvern"})


def _keeps_off_the_ground(world: "World", eid: int) -> bool:
    known = world.get_component(eid, "RegistryId")
    status = world.get_component(eid, "StatusEffect")
    return (known is not None and known.item_id in AIRBORNE
            or status is not None
            and (status.levitating > 0 or status.flying > 0))


def over_the_edge(world: "World", level: "Level", actor: int, target: int,
                  events: list[Event]) -> None:
    """After a hit: what is on the far side of whoever was hit?"""
    if not (world.has_component(actor, "Player")
            or world.has_component(actor, "Henchman")):
        return
    a, b = (world.get_component(e, "Position") for e in (actor, target))
    beyond = (2 * b.x - a.x, 2 * b.y - a.y)
    tile = level.tile_at(*beyond)
    off_a_crag = tile is not None and cliffs(level, b.x, b.y) > cliffs(
        level, *beyond)
    if (tile is None or tile.feature
            or not off_a_crag
            and tile.terrain not in (Terrain.CHASM, Terrain.LAVA)
            or level.interior_edges and 0 in (b.x - a.x, b.y - a.y)
            and edge_blocks_movement(level, (b.x, b.y), beyond)
            or _keeps_off_the_ground(world, target)):
        return
    strength = [getattr(world.get_component(e, "Stats"), "strength", 0)
                for e in (actor, target)]
    if d20() + strength[0] - strength[1] < FOOTING:
        return
    if tile.terrain is Terrain.CHASM:
        # It takes what it had down with it.
        strike_dead(world, target, actor, events, "shove.chasm", trace=False)
        return
    health = world.get_component(target, "Health")
    if tile.terrain is Terrain.LAVA:
        events.append(MessageEvent(text=_msg(
            "shove.lava", world, target=target, damage=apply_damage(
                health, tempered(world, target, roll_dice(MOLTEN), "fire")))))
    elif not push_off(world, level, target, beyond, events):
        return
    if is_dead(health):
        strike_dead(world, target, actor, events)
