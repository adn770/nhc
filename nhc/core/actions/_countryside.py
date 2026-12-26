"""What one walks past in the country: stones, hedges and dry walls, a
shoal near the bank, a mound with somebody inside, the shade under a
bridge.

As in ``_fittings.py``, a work is a function of a :class:`Spot`, by the
``use`` of the things it is for. There are so many of these that they
are only searched when there is nothing better at hand (``_nature.py``).
"""

from __future__ import annotations

from collections.abc import Callable

from nhc.core.actions._devices import _hurt
from nhc.core.actions._oddments import _or_else
from nhc.core.actions._spot import Outcome, Spot, found, point_out
from nhc.dungeon.model import Decor, Level
from nhc.dungeon.placing import covered
from nhc.i18n import t
from nhc.rendering.things import THINGS
from nhc.utils.rng import d20, roll_dice

BESIDES = frozenset({"turn stone", "hedgerow", "dry wall", "tickle fish",
                     "great mound", "under bridge", "jetty", "hop",
                     "lean"})
UNDER_STONE = [("gold", 0.06, "1d6"), ("healing_herbs", 0.04)]
IN_HEDGE = [("berries", 0.25), ("egg", 0.12), ("healing_herbs", 0.06)]
IN_WALL = [("gold", 0.8, "2d6"), ("ring_protection", 0.02),
           ("dagger", 0.15), ("gem_garnet", 0.08)]
UNDER_BRIDGE = [("gold", 0.35, "2d6"), ("rope", 0.12), ("fish", 0.12)]
UNDER_JETTY = [("fish", 0.5), ("rope", 0.15), ("gold", 0.1, "1d6")]
ON_STONES = [("gold", 0.25, "1d6"), ("glass_piece_4", 0.1)]
BY_HEARSAY = 6          # hexes that whoever goes by a fence has come from
FROM_MOUND = [("gold", 1.0, "3d6"), ("gem_garnet", 0.15)]
BLESSED = 40


def beside(level: Level, x: int, y: int) -> Decor | None:
    """The thing of these on a square, if nobody has been at it."""
    return next((d for d in level.decor if not d.used
                 and THINGS[d.thing].use in BESIDES
                 and (x, y) in covered(d)), None)


def turn_stone(spot: Spot) -> Outcome:
    roll = d20()
    if roll == 1:
        return [t("countryside.stone_bites", damage=_hurt(spot, "1d2"))], True
    if roll <= 6:
        return [t("countryside.stone_crawls")], True
    return _or_else(spot, UNDER_STONE, "stone", "countryside"), True


def search_hedge(spot: Spot) -> Outcome:
    if d20() <= 4:
        return [t("countryside.hedge_thorns", damage=_hurt(spot, "1d2"))], True
    return _or_else(spot, IN_HEDGE, "hedge", "countryside"), True


def search_wall(spot: Spot) -> Outcome:
    """Farmers do not trust banks, where there are any."""
    if d20() + spot.stat("wisdom") < 16:
        return [t("countryside.wall")], True
    return [t("countryside.wall_loose")] + found(
        spot, spot.drop(IN_WALL)), True


def tickle_fish(spot: Spot) -> Outcome:
    """With bare hands, as children do. One may try until it is caught."""
    roll = d20() + spot.stat("dexterity")
    if roll < 6:
        return [t("countryside.fish_gone")], True
    if roll < 15:
        return [t("countryside.fish_slips")], False
    spot.drop([("fish", 1.0)])
    return [t("countryside.fish_caught")], True


def listen_to_mound(spot: Spot) -> Outcome:
    roll = d20() + spot.stat("wisdom")
    if roll <= 4 and spot.wake("skeleton"):
        return [t("countryside.mound_wakes")], True
    if roll >= 17:
        return [t("countryside.mound_pays")] + found(
            spot, spot.drop(FROM_MOUND)), True
    if roll >= 13:
        status = spot.status()
        status.blessed = max(status.blessed, BLESSED)
        return [t("countryside.mound_hums")], True
    return [t("countryside.mound")], True


def look_under_bridge(spot: Spot) -> Outcome:
    """Everybody knows who lives under bridges. It is seldom true."""
    roll = d20()
    if roll == 1 and spot.wake("goblin"):
        return [t("countryside.bridge_toll")], True
    if roll >= 18:
        gained = spot.heal(roll_dice("1d4"))
        if gained:
            return [t("countryside.bridge_shade", hp=gained)], True
    return _or_else(spot, UNDER_BRIDGE, "bridge", "countryside"), True


def pull_up_the_pot(spot: Spot) -> Outcome:
    """There is always a line tied to the last post of a jetty."""
    roll = d20()
    if roll == 1:
        return [t("countryside.jetty_nips", damage=_hurt(spot, "1d2"))], True
    if roll >= 17:
        gained = spot.heal(roll_dice("1d4"))
        if gained:
            return [t("countryside.jetty_rest", hp=gained)], True
    return _or_else(spot, UNDER_JETTY, "jetty", "countryside"), True


def hop(spot: Spot) -> Outcome:
    """From stone to stone, for no better reason than that one can."""
    roll = d20() + spot.stat("dexterity")
    if roll < 7:
        return [t("countryside.hop_slips", damage=_hurt(spot, "1d2"))], False
    if roll < 15:
        return [t("countryside.hop")], True
    return _or_else(spot, ON_STONES, "hop_sees", "countryside"), True


def lean(spot: Spot) -> Outcome:
    """Whoever leans on a fence gets talked to, sooner or later."""
    if d20() + spot.stat("charisma") >= 14:
        place = point_out(spot.hex_world, BY_HEARSAY)
        if place is not None:
            return [t("countryside.fence_place", **place)], True
    return [t("countryside.fence")], True


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "turn stone": turn_stone, "hedgerow": search_hedge,
    "dry wall": search_wall, "tickle fish": tickle_fish,
    "great mound": listen_to_mound, "under bridge": look_under_bridge,
    "jetty": pull_up_the_pot, "hop": hop, "lean": lean,
}
