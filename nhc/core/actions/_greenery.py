"""Trees and bushes, which are everywhere, and other things that nobody
looks at twice: rails, blood, a waterfall, a chest left open.

As in ``_fittings.py``, a work is a function of a :class:`Spot`, by the
``use`` of the things it is for. What grows is only searched when there
is nothing better at hand (``_nature.py``).
"""

from __future__ import annotations

from collections.abc import Callable

from nhc.core.actions._devices import _hurt
from nhc.core.actions._oddments import _or_else
from nhc.core.actions._spot import Outcome, Spot, found
from nhc.core.actions._traces import follow
from nhc.dungeon.model import Level
from nhc.i18n import t
from nhc.rendering.things import BUSHES, THINGS
from nhc.utils.rng import d20

GREEN = frozenset({"shake", "rustle"})
# What falls from a tree is little, as there are so many of them.
FALLS = {
    "tree": [("apple", 0.10), ("egg", 0.05), ("club", 0.05),
             ("gold", 0.01, "1d4")],
    "palm": [("apple", 0.08), ("rope", 0.03)],
    "mangrove": [("egg", 0.05), ("fish", 0.05)],
}
OF_FIR = [("club", 0.08), ("egg", 0.04)]
IN_BUSH = [("berries", 0.10), ("healing_herbs", 0.05), ("egg", 0.04),
           ("arrows", 0.02), ("gold", 0.01, "1d4")]
BEHIND_WATER = [("gold", 0.7, "3d6"), ("gem_sapphire", 0.25),
                ("potion_healing", 0.2), ("ring_elements", 0.03)]
FALSE_BOTTOM = [("gold", 0.8, "2d6"), ("gem_garnet", 0.2),
                ("lockpicks", 0.2), ("scroll_identify", 0.1)]


def grown_at(level: Level, x: int, y: int) -> str:
    """The tree or the bush of a square, as the land has them."""
    tile = level.tile_at(x, y)
    trees = level.metadata.trees if level.metadata else ""
    if tile is not None and tile.feature == "tree":
        return trees or "tree"
    if tile is not None and tile.feature == "bush":
        return BUSHES.get(trees, "bush")
    return next((d.thing for d in level.decor if (d.x, d.y) == (x, y)
                 and THINGS[d.thing].use in GREEN), "")


def shake(spot: Spot) -> Outcome:
    """What a tree lets go of is not always welcome."""
    kind = spot.thing
    if d20() <= 2:
        return [t("greenery.tree_wasps", damage=_hurt(spot, "1d2"))], True
    if kind == "snowy-fir":
        return [t("greenery.tree_snow")], True
    if kind == "palm" and d20() <= 4:
        return [t("greenery.palm_nut", damage=_hurt(spot, "1d3"))], True
    word = "fir" if kind == "fir" else "tree"
    return _or_else(spot, FALLS.get(kind, OF_FIR), word, "greenery"), True


def rustle(spot: Spot) -> Outcome:
    roll = d20()
    if roll == 1 and spot.wake("giant_snake"):
        return [t("greenery.bush_hisses")], True
    if roll <= 5:
        return [t("greenery.bush_hare")], True
    return _or_else(spot, IN_BUSH, "bush", "greenery"), True


def listen_to_rail(spot: Spot) -> Outcome:
    """Iron carries the steps of all who are on the floor; it can be
    listened to again."""
    here = spot.pos
    steps = sum(
        at.level_id == here.level_id and ai.behavior != "henchman"
        for _, ai, at in spot.world.query("AI", "Position"))
    word = ("rail_none" if not steps else "rail_one" if steps == 1
            else "rail_some" if steps <= 5 else "rail_many")
    return [t(f"greenery.{word}")], False


def go_behind(spot: Spot) -> Outcome:
    """There is always something behind a waterfall, or so they say."""
    if d20() + spot.stat("dexterity") < 8:
        return [t("greenery.fall_slips", damage=_hurt(spot, "1d3"))], False
    names = spot.drop(BEHIND_WATER)
    said = [t("greenery.fall")]
    return said + (found(spot, names) if names else []), True


def try_bottom(spot: Spot) -> Outcome:
    if d20() + spot.stat("wisdom") < 15:
        return [t("greenery.chest")], True
    return [t("greenery.chest_false")] + found(
        spot, spot.drop(FALSE_BOTTOM)), True


def tap_pillar(spot: Spot) -> Outcome:
    """Few are hollow, and it takes a good ear."""
    if d20() + spot.stat("intelligence") < 17:
        return [t("greenery.pillar")], True
    return [t("greenery.pillar_hollow")] + found(
        spot, spot.drop([("gold", 1.0, "2d6")])), True


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "shake": shake, "rustle": rustle, "rail": listen_to_rail,
    "blood": follow, "waterfall": go_behind, "false bottom": try_bottom,
    "pillar": tap_pillar,
}
