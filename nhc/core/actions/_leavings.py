"""What is taken for part of the place: a torch on its bracket, bars, a
puddle, the props of a mine.

As in ``_fittings.py``, a work is a function of a :class:`Spot`, by the
``use`` of the things it is for.
"""

from __future__ import annotations

from collections.abc import Callable

from nhc.core.actions._death import strike_dead
from nhc.core.actions._devices import _hurt
from nhc.core.actions._engines import _foes
from nhc.core.actions._helpers import _msg
from nhc.core.actions._oddments import _or_else
from nhc.core.actions._outdoors import look_out
from nhc.core.actions._spot import Outcome, Spot, found
from nhc.core.events import MessageEvent
from nhc.dungeon.settle import open_ways
from nhc.i18n import t
from nhc.rules.combat import apply_damage, is_dead
from nhc.utils.rng import d20, roll_dice
from nhc.utils.spatial import chebyshev

LEVERS = ("crowbar", "pole", "saw", "metal_file")
CAVE_IN = 2             # squares about a prop on which the roof falls
REFLECTED = 4           # and about a puddle that one sees upside down
LUCK = 10
OF_LANTERN = [("lamp_oil", 0.7), ("lantern", 0.1)]
IN_FERNS = [("healing_herbs", 0.25), ("berries", 0.3), ("mushroom", 0.2),
            ("egg", 0.1), ("gold", 0.08, "1d6")]
UNDER_PADS = [("gem_opal", 0.06), ("fish", 0.25), ("vial", 0.05)]
FRESH = ("fish", "game_meat")


def take_torch(spot: Spot) -> Outcome:
    return found(spot, spot.drop([("torch", 1.0)])), True


def drain_lantern(spot: Spot) -> Outcome:
    if d20() + spot.stat("dexterity") < 6:
        return [t("leavings.lantern_burns", damage=_hurt(spot, "1d2"))], False
    return _or_else(spot, OF_LANTERN, "lantern", "leavings"), True


def bend_bars(spot: Spot) -> Outcome:
    """Whoever is strong enough, or has something to do it with, leaves
    a gap to go through."""
    help_ = 6 if spot.carries(*LEVERS) else 0
    if d20() + spot.stat("strength") + help_ < 17:
        return [t("leavings.bars_hold")], False
    if spot.decor is not None:
        spot.decor.used = True
        open_ways(spot.level)
    return [t("leavings.bars_bend")], True


def untie(spot: Spot) -> Outcome:
    return found(spot, spot.drop([("rope", 1.0)])), True


def take_ladder(spot: Spot) -> Outcome:
    return found(spot, spot.drop([("ladder", 1.0)])), True


def take_plank(spot: Spot) -> Outcome:
    return found(spot, spot.drop([("plank", 1.0)])), True


def turn_valve(spot: Spot) -> Outcome:
    roll = d20()
    if roll <= 5:
        return [t("leavings.pipe_steam", damage=_hurt(spot, "1d3"))], True
    if roll <= 11:
        return [t("leavings.pipe")], True
    return [t("leavings.pipe_water", hp=spot.heal(roll_dice("1d3")))], True


def part_ferns(spot: Spot) -> Outcome:
    if d20() <= 2 and spot.wake("giant_snake"):
        return [t("leavings.fern_hisses")], True
    return _or_else(spot, IN_FERNS, "fern", "leavings"), True


def scrape_salt(spot: Spot) -> Outcome:
    """Salt keeps meat and fish; there is always more of it."""
    fresh = spot.carried(FRESH)
    if fresh is None:
        return [t("leavings.salt")], False
    name = spot.use_up(fresh[0])
    spot.drop([("dried_meat", 1.0)])
    return [t("leavings.salt_cures", item=name)], False


def look_in_puddle(spot: Spot) -> Outcome:
    """What is hidden from above is not from below."""
    seen = 0
    for x, y, tile in spot.level.iter_world():
        if tile.feature == "door_secret" and chebyshev(
                x, y, spot.x, spot.y) <= REFLECTED:
            tile.feature = "door_closed"
            seen += 1
    return [t("leavings.puddle_door" if seen else "leavings.puddle")], True


def snap_stone(spot: Spot) -> Outcome:
    if d20() + spot.stat("strength") < 12:
        return [t("leavings.stalagmite_holds", damage=_hurt(spot, "1d2"))
                ], False
    return found(spot, spot.drop([("club", 1.0)])), True


def drink_from_channel(spot: Spot) -> Outcome:
    return [t("leavings.channel", hp=spot.heal(roll_dice("1d4")))], True


def look_under_pads(spot: Spot) -> Outcome:
    if d20() <= 3 and spot.wake("giant_frog"):
        return [t("leavings.pads_leap")], True
    return _or_else(spot, UNDER_PADS, "pads", "leavings"), True


def speak_from_dais(spot: Spot) -> Outcome:
    if d20() + spot.stat("charisma") < 12:
        return [t("leavings.dais")], True
    status = spot.status()
    status.blessed = max(status.blessed, LUCK)
    return [t("leavings.dais_echo")], True


def knock_prop(spot: Spot) -> Outcome:
    """The roof comes down on all who are near, whoever knocked too."""
    if d20() + spot.stat("strength") < 9:
        return [t("leavings.prop_holds")], False
    said = [t("leavings.prop_falls")]
    for eid, pos in _foes(spot):
        if chebyshev(pos.x, pos.y, spot.x, spot.y) > CAVE_IN:
            continue
        health = spot.world.get_component(eid, "Health")
        spot.events.append(MessageEvent(text=_msg(
            "leavings.prop_hits", spot.world, target=eid,
            damage=apply_damage(health, roll_dice("2d6")))))
        if is_dead(health):
            strike_dead(spot.world, eid, spot.actor, spot.events)
    if d20() + spot.stat("dexterity") < 11:
        said.append(t("leavings.prop_hurts", damage=_hurt(spot, "1d6")))
    return said, True


def look_through(spot: Spot) -> Outcome:
    """From a window high up one sees the land; from the others, the
    neighbours."""
    if (spot.level.floor_index or 0) > 0 and spot.hex_world is not None:
        return look_out(spot)
    roll = d20()
    word = ("stared" if roll <= 5 else "street" if roll <= 10
            else "weather" if roll <= 15 else "still")
    return [t(f"leavings.window_{word}")], True


def stand_in_light(spot: Spot) -> Outcome:
    return [t("leavings.glass", hp=spot.heal(roll_dice("1d4")))], True


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "take torch": take_torch, "drain lantern": drain_lantern,
    "bend bars": bend_bars, "untie": untie, "ladder": take_ladder,
    "plank": take_plank, "valve": turn_valve,
    "part": part_ferns, "brine": scrape_salt, "reflection": look_in_puddle,
    "snap": snap_stone, "channel": drink_from_channel,
    "pads": look_under_pads, "speak": speak_from_dais,
    "knock": knock_prop, "window": look_through,
    "stained glass": stand_in_light,
}
