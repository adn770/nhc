"""Furniture for the buildings of a site, by what they are for.

Each floor has a list of rooms it should have, the most important
first; its rooms take them by size. As everywhere, furniture is scenery
with an rng of its own.
"""

from __future__ import annotations

import random

from nhc.dungeon.building import Building
from nhc.dungeon.furnish import furnish_room

# Use of a building → rooms of the ground floor, the next, and so on;
# the last line serves for whatever floors remain.
INTERIORS: dict[str, tuple[tuple[str, ...], ...]] = {
    "barn": (("stable", "granary"), ("granary",)),
    "cottage": (("cottage",), ("bedroom",)),
    "farm": (("kitchen", "bedroom"), ("bedroom", "granary")),
    "inn": (("tavern", "kitchen", "cellar"), ("bedroom",)),
    "keep": (("hall", "guardroom", "armory", "kitchen"),
             ("study", "bedroom", "library")),
    "keep-yard": (("barracks", "armory"),),
    "mage": (("study", "library"), ("laboratory", "bedroom")),
    "mansion": (("hall", "kitchen", "study"),
                ("bedroom", "library", "study")),
    "residential": (("kitchen", "bedroom", "workshop"),
                    ("bedroom", "study")),
    "ruin": (("ruin",),),
    "shop": (("shop", "cellar"), ("bedroom", "study")),
    "stable": (("stable",), ("granary",)),
    "temple": (("temple", "study"), ("bedroom",)),
    "tower": (("guardroom", "kitchen", "cellar"), ("bedroom", "armory"),
              ("study", "library")),
    "training": (("training", "armory"), ("barracks",)),
}

# Less than this is a closet.
SMALLEST = 9


def furnish_building(building: Building, use: str) -> None:
    """Furnish the rooms of each floor, once."""
    floors = INTERIORS[use]
    for index, floor in enumerate(building.floors):
        if floor.decor:
            continue
        kinds = floors[min(index, len(floors) - 1)]
        rooms = sorted(
            floor.rooms, key=lambda r: -r.rect.width * r.rect.height)
        for i, room in enumerate(rooms):
            if room.rect.width * room.rect.height < SMALLEST:
                continue
            furnish_room(floor, room, kinds[i % len(kinds)], random.Random(
                f"{building.id}:{index}:{i}:furniture"))


def use_of(kind: str, building: Building) -> str:
    """What a building of a site is for."""
    if building.id.endswith("_barn"):
        return "barn"
    if "_keep_sparse_" in building.id:
        return "keep-yard"
    if kind == "mage_residence":
        return "mage"
    return kind if kind in INTERIORS else "residential"
