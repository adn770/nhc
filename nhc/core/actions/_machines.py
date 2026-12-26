"""Engines, screens and gates, and what else waits to be set going.

As in ``_fittings.py``, a work is a function of a :class:`Spot`, by the
``use`` of the things it is for.
"""

from __future__ import annotations

from collections.abc import Callable

from nhc.core.actions._devices import _hurt
from nhc.core.actions._oddments import _or_else
from nhc.core.actions._spot import Outcome, Spot, found, point_out
from nhc.core.actions._traces import BLADES
from nhc.i18n import t
from nhc.utils.rng import d20, get_rng, roll_dice
from nhc.utils.spatial import chebyshev

BY_THE_STARS, BY_WORD = 14, 8       # hexes a chart and a notice reach
GATE_FROM = 6                       # squares a gate takes one, or more
SHUT = ("door_secret", "door_locked")
DIZZY = 6
UNDER_STONE = [("gold", 0.12, "1d6"), ("dagger", 0.03),
               ("gem_garnet", 0.02)]
IN_ASHES = [("nails", 0.3), ("gold", 0.15, "1d6"), ("iron_tongs", 0.15)]
IN_POD = [("healing_bandage", 0.4), ("gold", 0.2, "2d6"), ("lens", 0.15)]
IN_SHUTTLE = [("healing_bandage", 0.5), ("rope", 0.3), ("rations", 0.4),
              ("lens", 0.25), ("gem_topaz", 0.1)]
CAGED = [("gem_sapphire", 0.4), ("glass_piece_4", 0.3), ("lens", 0.5)]
UNDER_PLATE = [("gold", 0.3, "2d6"), ("lens", 0.15), ("nails", 0.3),
               ("healing_bandage", 0.1)]
FAR_LIGHT = 12          # squares that a strip of light shows when it wakes
IN_SEED = [("gem_emerald", 0.25), ("healing_herbs", 0.6)]


def work_bellows(spot: Spot) -> Outcome:
    if d20() <= 4:
        return [t("machines.bellows_spark", damage=_hurt(spot, "1d2"))], True
    return _or_else(spot, IN_ASHES, "bellows", "machines"), True


def roll_stone(spot: Spot) -> Outcome:
    """There may be something under a boulder, dead or alive."""
    roll = d20()
    if roll + spot.stat("strength") < 11 and not spot.carries(
            "crowbar", "pole"):
        return [t("machines.stone_heavy")], False
    if roll == 20 and spot.wake("giant_centipede"):
        return [t("machines.stone_crawls")], True
    return _or_else(spot, UNDER_STONE, "stone", "machines"), True


def read_chart(spot: Spot) -> Outcome:
    """The helm still knows where it is."""
    place = point_out(spot.hex_world, BY_THE_STARS)
    if place is None:
        return [t("machines.helm")], True
    return [t("machines.helm_shows", **place)], True


def read_notices(spot: Spot) -> Outcome:
    place = point_out(spot.hex_world, BY_WORD)
    if place is None:
        return [t("machines.notices")], True
    return [t("machines.notices_place", **place)], True


def watch(spot: Spot) -> Outcome:
    """It goes through all the rooms, one after another."""
    if d20() <= 5:
        return [t("machines.screen_snow")], True
    for _, _, tile in spot.level.iter_world():
        tile.explored = True
    return [t("machines.screen_rooms")], True


def step_through(spot: Spot) -> Outcome:
    """To some other part of the place, and nobody knows which."""
    pos = spot.pos
    busy = {(p.x, p.y) for _, _, p in spot.world.query(
        "BlocksMovement", "Position") if p.level_id == pos.level_id}
    there = sorted(
        (x, y) for x, y, tile in spot.level.iter_world()
        if tile.walkable and not tile.feature and (x, y) not in busy
        and chebyshev(spot.x, spot.y, x, y) >= GATE_FROM)
    if not there:
        return [t("machines.gate_dark")], False
    pos.x, pos.y = get_rng().choice(there)
    return [t("machines.gate")], False


def search_pod(spot: Spot) -> Outcome:
    return _or_else(spot, IN_POD, "pod", "machines"), True


def start(spot: Spot) -> Outcome:
    """Every door of the place hears it, those nobody knew of too."""
    if d20() + spot.stat("intelligence") < 10:
        return [t("machines.engine_steam", damage=_hurt(spot, "1d4"))], False
    opened = 0
    for _, _, tile in spot.level.iter_world():
        if tile.feature in SHUT:
            tile.feature = "door_closed"
            opened += 1
    return [t("machines.engine_doors" if opened else "machines.engine")], True


def turn_fan(spot: Spot) -> Outcome:
    """It blows away whatever was wrong with the air, or with one."""
    if d20() <= 3:
        return [t("machines.fan_bites", damage=_hurt(spot, "1d3"))], True
    status = spot.status()
    if status.confused > 0 or status.blinded > 0:
        status.confused = status.blinded = 0
        return [t("machines.fan_clears")], True
    return [t("machines.fan")], True


def lift_plate(spot: Spot) -> Outcome:
    """What was put below the floor was put there by somebody."""
    if d20() + spot.stat("strength") < 9 and not spot.carries(
            "crowbar", "pole"):
        return [t("machines.plate_stuck")], False
    return _or_else(spot, UNDER_PLATE, "plate", "machines"), True


def wake_strip(spot: Spot) -> Outcome:
    if d20() <= 4:
        return [t("machines.strip_spark", damage=_hurt(spot, "1d2"))], True
    for x, y, tile in spot.level.iter_world():
        if chebyshev(spot.x, spot.y, x, y) <= FAR_LIGHT:
            tile.explored = True
    return [t("machines.strip")], True


def tread(spot: Spot) -> Outcome:
    """It is there for a dart or for a door, and one learns which."""
    if d20() + spot.stat("dexterity") < 9:
        return [t("machines.tread_dart", damage=_hurt(spot, "1d4"))], True
    hidden = min((
        (chebyshev(spot.x, spot.y, x, y), x, y)
        for x, y, tile in spot.level.iter_world()
        if tile.feature == "door_secret"), default=None)
    if hidden:
        spot.level.tile_at(*hidden[1:]).feature = "door_closed"
    return [t("machines.tread_door" if hidden else "machines.tread")], True


def draw_water(spot: Spot) -> Outcome:
    if d20() <= 5:
        return [t("machines.pump_rust")], True
    return [t("machines.pump", hp=spot.heal(roll_dice("1d4")))], True


def search_shuttle(spot: Spot) -> Outcome:
    return found(spot, spot.drop(IN_SHUTTLE)), True


def put_out(spot: Spot) -> Outcome:
    """A cage of light holds something, and it may not be a thing."""
    roll = d20()
    if roll <= 6 and spot.wake("fell_spirit"):
        return [t("machines.cage_wakes")], True
    if roll + spot.stat("intelligence") < 10:
        return [t("machines.cage_burns", damage=_hurt(spot, "1d3"))], False
    return _or_else(spot, CAGED, "cage", "machines"), True


def open_seed(spot: Spot) -> Outcome:
    if not spot.carries(*BLADES):
        return [t("machines.seed_hard")], False
    if d20() <= 5:
        status = spot.status()
        status.confused = max(status.confused, DIZZY)
        return [t("machines.seed_dust")], True
    return _or_else(spot, IN_SEED, "seed", "machines"), True


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "blow": work_bellows, "roll stone": roll_stone, "chart": read_chart,
    "notices": read_notices, "watch": watch, "step through": step_through,
    "open pod": search_pod, "start": start, "draw water": draw_water,
    "shuttle": search_shuttle, "put out": put_out, "seed": open_seed,
    "fan": turn_fan, "lift plate": lift_plate, "light strip": wake_strip,
    "tread": tread,
}
