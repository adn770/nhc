"""What the hero can make with the tools of a trade.

Each is a recipe: so many of one thing make so many of another. They
are works like those of ``_household.py``, by the ``use`` of the thing.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from nhc.core.actions._spot import Outcome, Spot
from nhc.i18n import t


@dataclass(frozen=True)
class Recipe:
    of: str             # the item that is worked
    count: int
    makes: str
    pieces: int = 1


RECIPES: dict[str, Recipe] = {
    "tan": Recipe("hide", 2, "leather_armor"),
    "weave": Recipe("twine", 2, "rope"),
    "cure": Recipe("game_meat", 1, "dried_meat", 2),
}


def _has(spot: Spot, kind: str) -> int:
    pack = spot.world.get_component(spot.actor, "Inventory")
    return sum(
        (known := spot.world.get_component(i, "RegistryId")) is not None
        and known.item_id == kind for i in (pack.slots if pack else ()))


def can_make(use: str) -> Callable[[Spot], bool]:
    recipe = RECIPES[use]
    return lambda spot: _has(spot, recipe.of) >= recipe.count


def make(use: str) -> Callable[[Spot], Outcome]:
    recipe = RECIPES[use]

    def work(spot: Spot) -> Outcome:
        if not can_make(use)(spot):
            return [t(f"craft.{use}_nothing")], False
        for _ in range(recipe.count):
            spot.use_up(spot.carried((recipe.of,))[0])
        spot.drop([(recipe.makes, 1.0)] * recipe.pieces)
        return [t(f"craft.{use}_done")], False

    return work


def knead(spot: Spot) -> Outcome:
    """A loaf a day, for whoever does the work."""
    from nhc.core.actions._household import _done, _rested

    if not _rested(spot, "knead"):
        return [t("craft.knead_enough")], False
    _done(spot, "knead")
    spot.drop([("bread", 1.0)])
    return [t("craft.knead_done")], False
