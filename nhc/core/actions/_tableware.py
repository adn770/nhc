"""What somebody left on a table: the last of a drink, a hand of cards,
an old map, a book open at some page.

As in ``_fittings.py``, a work is a function of a :class:`Spot`, by the
``use`` of the things it is for. While there is something on a table,
that is what is used; after it, the table.
"""

from __future__ import annotations

from collections.abc import Callable

from nhc.core.actions._devices import _hurt
from nhc.core.actions._household import _feed
from nhc.core.actions._spot import Outcome, Spot, found, point_out
from nhc.i18n import t
from nhc.utils.rng import d20, roll_dice

A_BITE = 60             # of hunger
BOLD = 30               # turns
FAR = 5                 # hexes that an old map shows
IN_BOOK = [("scroll_identify", 0.10), ("scroll_sleep", 0.06),
           ("scroll_cure_wounds", 0.06), ("quill_and_ink", 0.1)]
IN_BOTTLES = [("vial", 0.35), ("potion_healing", 0.06),
              ("lamp_oil", 0.2), ("perfume", 0.05)]
IN_FLASKS = [("vial", 0.4), ("potion_healing", 0.12),
             ("potion_acid", 0.08), ("potion_frost", 0.08),
             ("potion_invisibility", 0.05)]
STAKES = [("gold", 1.0, "2d6")]


def drain_mugs(spot: Spot) -> Outcome:
    roll = d20()
    if roll <= 3:
        return [t("tableware.mugs_fly")], True
    if roll >= 16:
        status = spot.status()
        status.blessed = max(status.blessed, BOLD)
        return [t("tableware.mugs_bold")], True
    return [t("tableware.mugs", hp=spot.heal(1))], True


def finish_meal(spot: Spot) -> Outcome:
    if d20() == 1:
        return [t("tableware.meal_bad", damage=_hurt(spot, "1d2"))], True
    _feed(spot, A_BITE)
    return [t("tableware.meal", hp=spot.heal(roll_dice("1d2")))], True


def take_candle(spot: Spot) -> Outcome:
    return found(spot, spot.drop([("candles", 1.0)])), True


def cut_cards(spot: Spot) -> Outcome:
    """The stakes are still there, for whoever draws well; and some
    draw what they would rather not."""
    roll = d20()
    if roll == 1:
        return [t("tableware.cards_death", damage=_hurt(spot, "1d4"))], True
    if roll >= 14:
        return [t("tableware.cards_win")] + found(
            spot, spot.drop(STAKES)), True
    return [t("tableware.cards")], True


def read_map(spot: Spot) -> Outcome:
    place = point_out(spot.hex_world, FAR)
    if place is None:
        return [t("tableware.map")], True
    return [t("tableware.map_place", **place)], True


def eat_fruit(spot: Spot) -> Outcome:
    return found(spot, spot.drop(
        [("apple", 1.0), ("apple", 0.5), ("berries", 0.3)])), True


def take_loaf(spot: Spot) -> Outcome:
    return found(spot, spot.drop([("bread", 1.0), ("cheese", 0.6)])), True


def try_bottles(spot: Spot) -> Outcome:
    names = spot.drop(IN_BOTTLES)
    return (found(spot, names) if names else [t("tableware.bottles")]), True


def read_page(spot: Spot) -> Outcome:
    """Something may be kept between the pages."""
    names = spot.drop(IN_BOOK)
    if names:
        return [t("tableware.book_mark")] + found(spot, names), True
    return [t(f"tableware.book_{1 + d20() % 5}")], True


def try_flasks(spot: Spot) -> Outcome:
    if d20() + spot.stat("intelligence") < 6:
        return [t("tableware.flasks_burst", damage=_hurt(spot, "1d4"))], True
    names = spot.drop(IN_FLASKS)
    return (found(spot, names) if names else [t("tableware.flasks")]), True


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "mugs": drain_mugs, "meal": finish_meal, "candle": take_candle,
    "cards": cut_cards, "treasure map": read_map, "fruit": eat_fruit,
    "loaf": take_loaf, "bottles": try_bottles, "book": read_page,
    "flasks": try_flasks,
}
