"""Pits, trapdoors and holes in the ceiling: what is in them, and where
they lead.

One leads to another floor only where there is one: a dungeon with
stairs that way. In a house it is a place to keep things in.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from nhc.core.actions._brink import LINES
from nhc.core.actions._devices import _hurt
from nhc.core.actions._oddments import _or_else
from nhc.core.actions._spot import Outcome, Spot
from nhc.core.events import LevelEntered
from nhc.i18n import t
from nhc.utils.rng import d20

if TYPE_CHECKING:
    from nhc.dungeon.model import Level

STUCK = 9               # to be reached with a die and one's strength
REACH = 12              # the same, with one's dexterity
CLIMBERS = ("ladder", "rope_ladder", "grappling_hook")
UNDER_A_TRAPDOOR = [
    ("gold", 0.5, "2d6"), ("bread", 0.2), ("lamp_oil", 0.2), ("sack", 0.15),
    ("dagger", 0.1), ("potion_healing", 0.05)]
IN_A_PIT = [
    ("gold", 0.35, "2d6"), ("torch", 0.2), ("rope", 0.15), ("dagger", 0.1),
    ("lockpicks", 0.05)]
AMONG_SPIKES = [
    ("gold", 0.6, "3d6"), ("dagger", 0.15), ("shield", 0.1),
    ("potion_healing", 0.1), ("ring_protection", 0.01)]


def leads(level: "Level", down: bool) -> bool:
    """Whether there is a floor under this one, or over it."""
    if level.building_id is not None or not down and level.depth < 2:
        return False
    stairs = "stairs_down" if down else "stairs_up"
    return any(tile.feature == stairs for tile in level.iter_tiles())


def _seen_before(spot: Spot) -> bool:
    """Whether this one was looked at already. The first look only says
    where it goes, so that nobody leaves by accident."""
    mark = f"{spot.thing}:{spot.x}:{spot.y}"
    if mark in spot.level.told:
        return True
    spot.level.told.add(mark)
    return False


def _go(spot: Spot, step: int) -> None:
    spot.events.append(LevelEntered(
        entity=spot.actor, level_id=spot.level.id,
        depth=spot.level.depth + step, fell=True))


def lift_trapdoor(spot: Spot) -> Outcome:
    mark = f"open:{spot.x}:{spot.y}"
    if mark not in spot.level.told:
        if not spot.carries("crowbar") and (
                d20() + spot.stat("strength") < STUCK):
            return [t("holes.stuck")], False
        spot.level.told.add(mark)
        if not leads(spot.level, down=True):
            return _or_else(spot, UNDER_A_TRAPDOOR, "nothing_under",
                            "holes"), True
        return [t("holes.dark_below")], False
    _go(spot, 1)
    return [t("holes.down")], False


def climb_out(spot: Spot) -> Outcome:
    if not leads(spot.level, down=False):
        return [t("holes.sky")], True
    if not _seen_before(spot) or not spot.carries(*CLIMBERS):
        return [t("holes.room_above" if spot.carries(*CLIMBERS)
                  else "holes.too_high")], False
    _go(spot, -1)
    return [t("holes.up")], False


def search_pit(spot: Spot) -> Outcome:
    """Down with a rope, or down and up again by the nails."""
    said = []
    if not spot.carries("ladder", *LINES) and (
            d20() + spot.stat("dexterity") < REACH):
        said = [t("holes.slip", damage=_hurt(spot, "1d3"))]
    return said + _or_else(spot, IN_A_PIT, "empty_pit", "holes"), True


def search_spikes(spot: Spot) -> Outcome:
    """Somebody fell in, and what they had is still there."""
    said = []
    if d20() + spot.stat("dexterity") + (
            6 if spot.carries("ladder", "pole", *LINES) else 0) < REACH:
        said = [t("holes.spiked", damage=_hurt(spot, "1d6"))]
    return said + _or_else(spot, AMONG_SPIKES, "only_bones", "holes"), True


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "trapdoor": lift_trapdoor, "climb out": climb_out,
    "pit": search_pit, "spikes": search_spikes,
}
