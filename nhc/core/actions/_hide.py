"""Hiding from whoever is after one, in what is large enough.

Nobody can hide with a foe at their heels. Those that lose sight of the
hero go to and fro about the place, and may look in the right one. To do
anything but wait is to come out (``Game._resolve``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nhc.core.actions._base import Action, HoldAction, WaitAction
from nhc.core.actions._helpers import _msg
from nhc.core.events import Event, MessageEvent
from nhc.dungeon.edges import edge_blocks_movement
from nhc.entities.components import StatusEffect
from nhc.i18n import t
from nhc.utils.rng import d20, get_rng
from nhc.utils.spatial import adjacent, chebyshev

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.dungeon.model import Level

HIDEOUTS = frozenset({
    "wardrobe", "locker", "tent", "hayrick", "privy", "garden-shed",
    "covered-wagon", "stilt-hut"})
TURNS = 25              # before one has to come out for air
NOSE = 2                # squares from which a hidden hero may be found
FOUND = 18              # what a die has to reach for that


def is_hidden(world: "World", entity: int) -> bool:
    status = world.get_component(entity, "StatusEffect")
    return status is not None and status.hidden > 0


def _foes(world: "World", level: "Level", actor: int) -> list[int]:
    """How far each foe in sight is."""
    from nhc.ai.behavior import PEACEFUL_BEHAVIORS

    pos = world.get_component(actor, "Position")
    return [chebyshev(pos.x, pos.y, at.x, at.y)
            for _, ai, at in world.query("AI", "Position")
            if at.level_id == pos.level_id
            and (tile := level.tile_at(at.x, at.y)) is not None
            and tile.visible and ai.behavior != "henchman"
            and ai.behavior not in PEACEFUL_BEHAVIORS]


def hide(world: "World", level: "Level", actor: int, thing: str,
         name: str) -> list[Event]:
    """Get into a thing; nothing if it is no place, or no time, for it."""
    if thing not in HIDEOUTS or not world.has_component(actor, "Player"):
        return []
    foes = _foes(world, level, actor)
    if not foes:
        return []
    if min(foes) <= 1:
        return [MessageEvent(text=t("hide.seen", thing=name))]
    status = world.get_component(actor, "StatusEffect")
    if status is None:
        status = StatusEffect()
        world.add_component(actor, "StatusEffect", status)
    status.hidden = TURNS
    return [MessageEvent(text=t("hide.hidden", thing=name))]


def come_out(world: "World", action: Action, player: int) -> list[Event]:
    """Whoever does something is hidden no more."""
    if (action.actor != player or not is_hidden(world, player)
            or isinstance(action, (HoldAction, WaitAction))):
        return []
    world.get_component(player, "StatusEffect").hidden = 0
    return [MessageEvent(text=t("hide.out"), actor=player)]


def look_about(entity: int, world: "World", level: "Level",
               player: int) -> Action | None:
    """What a creature does that has lost sight of the hero."""
    from nhc.core.actions import MeleeAttackAction, MoveAction

    pos = world.get_component(entity, "Position")
    # Those who came with the hero are still there to be fought.
    for eid, hench in world.query("Henchman"):
        at = world.get_component(eid, "Position")
        if hench.hired and at is not None and adjacent(
                pos.x, pos.y, at.x, at.y):
            return MeleeAttackAction(actor=entity, target=eid)
    hero = world.get_component(player, "Position")
    if chebyshev(pos.x, pos.y, hero.x, hero.y) <= NOSE and d20() >= FOUND:
        world.get_component(player, "StatusEffect").hidden = 0
        return HoldAction(actor=entity, message_text=_msg(
            "hide.found", world, actor=entity))
    busy = {(p.x, p.y) for _, _, p in world.query(
        "BlocksMovement", "Position") if p.level_id == pos.level_id}
    busy.add((hero.x, hero.y))
    steps = []
    for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
        there = pos.x + dx, pos.y + dy
        tile = level.tile_at(*there)
        if (tile is not None and tile.walkable and there not in busy
                and "door" not in (tile.feature or "")
                and not edge_blocks_movement(
                    level, (pos.x, pos.y), there)):
            steps.append((dx, dy))
    if not steps:
        return None
    dx, dy = get_rng().choice(steps)
    return MoveAction(actor=entity, dx=dx, dy=dy)
