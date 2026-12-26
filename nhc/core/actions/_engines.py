"""Engines of war that somebody left loaded: one shot each, for whoever
gets to them first."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from nhc.core.actions._death import strike_dead
from nhc.core.actions._helpers import _msg
from nhc.core.actions._spot import Outcome, Spot
from nhc.core.events import MessageEvent
from nhc.i18n import t
from nhc.rules.combat import apply_damage, is_dead
from nhc.utils.rng import d20, roll_dice


@dataclass(frozen=True)
class Engine:
    dice: str
    aim: str            # what one aims it with
    nearest: int        # it cannot hit any closer
    farthest: int
    splash: int = 0     # squares about the target that it reaches too
    needed: int = 8


ENGINES: dict[str, Engine] = {
    "shoot bolt": Engine("3d6", "dexterity", 1, 16),
    "hurl stone": Engine("4d6", "intelligence", 4, 20, splash=1, needed=10),
    "shoot light": Engine("3d8", "intelligence", 1, 12, needed=6),
}
_KEY = {"shoot bolt": "bolt", "hurl stone": "stone", "shoot light": "light"}


def _apart(a, b) -> int:
    return max(abs(a.x - b.x), abs(a.y - b.y))


def _foes(spot: Spot) -> list[tuple[int, object]]:
    """The foes in sight, the nearest first."""
    from nhc.ai.behavior import PEACEFUL_BEHAVIORS

    here = spot.pos
    out = []
    for eid, ai, at in spot.world.query("AI", "Position"):
        tile = spot.level.tile_at(at.x, at.y)
        if (at.level_id == here.level_id and tile is not None
                and tile.visible and not getattr(ai, "bound", False)
                and ai.behavior not in PEACEFUL_BEHAVIORS
                and ai.behavior != "henchman"
                and spot.world.has_component(eid, "Health")):
            out.append((eid, at))
    return sorted(out, key=lambda f: (_apart(f[1], here), f[0]))


def _targets(spot: Spot, use: str) -> list[tuple[int, object]]:
    engine = ENGINES[use]
    return [f for f in _foes(spot)
            if engine.nearest <= _apart(f[1], spot) <= engine.farthest]


def can_fire(use: str) -> Callable[[Spot], bool]:
    return lambda spot: bool(_targets(spot, use))


def fire(use: str) -> Callable[[Spot], Outcome]:
    engine, key = ENGINES[use], _KEY[use]

    def work(spot: Spot) -> Outcome:
        targets = _targets(spot, use)
        if not targets:
            return [t(f"engine.{key}_waits")], False
        said = [t(f"engine.{key}_fires")]
        if d20() + spot.stat(engine.aim) < engine.needed:
            return [*said, t("engine.misses")], True
        middle = targets[0][1]
        struck = [targets[0]] if not engine.splash else [
            f for f in _foes(spot) if _apart(f[1], middle) <= engine.splash]
        for eid, _ in struck:
            health = spot.world.get_component(eid, "Health")
            spot.events.append(MessageEvent(text=_msg(
                "engine.hits", spot.world, target=eid,
                damage=apply_damage(health, roll_dice(engine.dice)))))
            if is_dead(health):
                strike_dead(spot.world, eid, spot.actor, spot.events)
        return said, True

    return work
