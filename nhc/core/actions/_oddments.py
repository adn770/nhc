"""Things that stand about and look as if they did nothing: a plough in
a field, a curtain, a kennel, a machine that somebody left switched on.

As in ``_fittings.py``, a work is a function of a :class:`Spot`, by the
``use`` of the things it is for.
"""

from __future__ import annotations

from collections.abc import Callable

from nhc.core.actions._devices import _hurt
from nhc.core.actions._spot import Outcome, Spot, found, point_out
from nhc.core.actions._traces import BLADES
from nhc.i18n import t
from nhc.utils.rng import d20, roll_dice

IN_PLINTH = [("gem_opal", 0.3), ("scroll_identify", 0.3),
             ("gold", 0.8, "4d6")]
IN_CRADLE = [("bell", 0.4), ("holy_symbol", 0.15), ("apple", 0.2)]
IN_FURROW = [("gold", 0.35, "2d6"), ("egg", 0.05), ("dagger", 0.08),
             ("helmet", 0.05), ("gem_garnet", 0.05)]
IN_KENNEL = [("dried_meat", 0.4), ("game_meat", 0.2), ("gold", 0.1, "1d6")]
BEHIND = [("gold", 0.25, "2d6"), ("dagger", 0.12), ("perfume", 0.1),
          ("candles", 0.15)]
UNDER_MILLSTONE = [("sack", 0.3), ("gold", 0.6, "3d6"), ("bread", 0.1)]
OF_RAFT = [("rope", 0.7), ("twine", 0.5)]
OF_ANCHOR = [("chain", 0.6), ("rope", 0.4)]
OF_DEAD_WOOD = [("torch", 0.8), ("wooden_stakes", 0.15)]
IN_CRACK = [("gold", 0.35, "1d8"), ("gem_topaz", 0.08), ("vial", 0.1)]
IN_VENT = [("vial", 0.2), ("lens", 0.2), ("gold", 0.2, "2d6")]
OF_DRONE = [("lens", 0.5), ("metal_file", 0.2), ("nails", 0.3)]
HANDED = [("iron_tongs", 0.3), ("drill", 0.3), ("lens", 0.3),
          ("healing_bandage", 0.4)]
HEARD = 8       # hexes from which a dish hears of a place


def _or_else(spot: Spot, table: list[tuple], word: str,
             of: str = "oddments") -> list[str]:
    """What there is, or how there is nothing."""
    names = spot.drop(table)
    return found(spot, names) if names else [t(f"{of}.{word}")]


def turn_plinth(spot: Spot) -> Outcome:
    """Its top turns, for whoever sees which way."""
    roll = d20()
    if roll + spot.stat("intelligence") >= 13:
        return [t("oddments.plinth_turns")] + found(
            spot, spot.drop(IN_PLINTH)), True
    if roll <= 4:
        return [t("oddments.plinth_dart", damage=_hurt(spot, "1d4"))], True
    return [t("oddments.plinth")], False


def rock_cradle(spot: Spot) -> Outcome:
    if d20() <= 2 and spot.wake("fell_spirit"):
        return [t("oddments.cradle_wakes")], True
    return _or_else(spot, IN_CRADLE, "cradle"), True


def push_plough(spot: Spot) -> Outcome:
    if d20() + spot.stat("strength") < 9:
        return [t("oddments.plough_stuck")], False
    return _or_else(spot, IN_FURROW, "plough"), True


def look_in_kennel(spot: Spot) -> Outcome:
    if d20() <= 4 and spot.wake("wolf"):
        return [t("oddments.kennel_growls")], True
    return _or_else(spot, IN_KENNEL, "kennel"), True


def look_behind(spot: Spot) -> Outcome:
    if d20() <= 2 and spot.wake("bandit"):
        return [t("oddments.behind_somebody")], True
    return _or_else(spot, BEHIND, "behind"), True


def lift_millstone(spot: Spot) -> Outcome:
    if d20() + spot.stat("strength") < 14 and not spot.carries("crowbar"):
        return [t("oddments.millstone_heavy")], False
    return _or_else(spot, UNDER_MILLSTONE, "millstone"), True


def undo_raft(spot: Spot) -> Outcome:
    if not spot.carries(*BLADES):
        return [t("oddments.raft_knots")], False
    return _or_else(spot, OF_RAFT, "raft"), True


def strip_anchor(spot: Spot) -> Outcome:
    return _or_else(spot, OF_ANCHOR, "anchor"), True


def open_cactus(spot: Spot) -> Outcome:
    """There is water in it, for who does not go at it by hand."""
    if not spot.carries(*BLADES):
        return [t("oddments.cactus_pricks", damage=_hurt(spot, "1d2"))], False
    return [t("oddments.cactus", hp=spot.heal(roll_dice("1d3")))], True


def break_branches(spot: Spot) -> Outcome:
    if d20() == 1 and spot.wake("ill_omen_bird"):
        return [t("oddments.wood_bird")], True
    return _or_else(spot, OF_DEAD_WOOD, "wood"), True


def reach_into_crack(spot: Spot) -> Outcome:
    if d20() + spot.stat("dexterity") < 6:
        return [t("oddments.crack_bites", damage=_hurt(spot, "1d3"))], True
    return _or_else(spot, IN_CRACK, "crack"), True


def look_in_vent(spot: Spot) -> Outcome:
    if d20() <= 4 and spot.wake("giant_centipede"):
        return [t("oddments.vent_crawls")], True
    return _or_else(spot, IN_VENT, "vent"), True


def open_drone(spot: Spot) -> Outcome:
    if d20() + spot.stat("intelligence") < 8:
        return [t("oddments.drone_sparks", damage=_hurt(spot, "1d3"))], True
    return _or_else(spot, OF_DRONE, "drone"), True


def shake_hands(spot: Spot) -> Outcome:
    """The arm still wants to help."""
    if d20() <= 5:
        return [t("oddments.arm_grips", damage=_hurt(spot, "1d4"))], True
    names = spot.drop(HANDED)
    if not names:
        return [t("oddments.arm")], True
    return [t("oddments.arm_gives", items=", ".join(names))], True


def listen_to_dish(spot: Spot) -> Outcome:
    place = point_out(spot.hex_world, HEARD)
    if place is None:
        return [t("oddments.dish")], True
    return [t("oddments.dish_hears", **place)], True


def drink_from_tank(spot: Spot) -> Outcome:
    roll = d20()
    if roll <= 6:
        return [t("oddments.tank_burns", damage=_hurt(spot, "1d4"))], True
    if roll <= 12:
        return [t("oddments.tank")], True
    return [t("oddments.tank_heals", hp=spot.heal(roll_dice("2d4")))], True


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "plinth": turn_plinth, "cradle": rock_cradle, "plough": push_plough,
    "kennel": look_in_kennel, "behind": look_behind,
    "millstone": lift_millstone, "raft": undo_raft, "anchor": strip_anchor,
    "cactus": open_cactus, "dead wood": break_branches,
    "crack": reach_into_crack, "vent": look_in_vent, "drone": open_drone,
    "robot arm": shake_hands, "dish": listen_to_dish,
    "tank": drink_from_tank,
}
