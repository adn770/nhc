"""What hinders one from doing as one would.

Whoever is held, asleep or under a charm does nothing; in a web one can
fight, but not walk; and the confused go where their feet take them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nhc.core.actions._base import Action, WaitAction
from nhc.core.actions._movement import BumpAction, MoveAction
from nhc.i18n import t
from nhc.utils.rng import get_rng

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.dungeon.model import Level

WAYS = tuple((dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
             if (dx, dy) != (0, 0))
# In the order they are looked at, and what the hero is told.
HELPLESS = {
    "paralyzed": "combat.paralyzed_turn",
    "sleeping": "combat.sleeping_turn",
    "charmed": "hindered.charmed",
}


def hinder(world: "World", level: "Level", hero: int,
           action: Action) -> tuple[Action, str]:
    """What the hero does instead of what they would, and why."""
    status = world.get_component(hero, "StatusEffect")
    if status is None:
        return action, ""
    for name, said in HELPLESS.items():
        if getattr(status, name) > 0:
            setattr(status, name, getattr(status, name) - 1)
            return WaitAction(actor=hero), t(said)
    if status.webbed > 0 and (
            isinstance(action, MoveAction)
            or isinstance(action, BumpAction)
            and isinstance(action.resolve(world, level), MoveAction)):
        return WaitAction(actor=hero), t("hindered.webbed")
    return stagger(world, hero, action), ""


def stagger(world: "World", who: int, action: Action | None,
            ) -> Action | None:
    """Turn a step aside, if whoever takes it does not know where they
    are going."""
    status = world.get_component(who, "StatusEffect")
    if status is None or not isinstance(action, (BumpAction, MoveAction)):
        return action
    # The hero is shown little when blind, and gropes about unaided.
    lost = status.confused > 0 or (
        status.blinded > 0 and not world.has_component(who, "Player"))
    if lost and get_rng().random() < 0.5:
        action.dx, action.dy = get_rng().choice(WAYS)
    return action


WORDS = tuple(f"hindered.{k}" for k in (
    "charmed", "webbed", "missiles"))
