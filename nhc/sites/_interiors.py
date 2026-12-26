"""Furniture for the buildings of a site, by what they are for.

Each floor has a list of rooms it should have, the most important
first; its rooms take them by size. As everywhere, furniture is scenery
with an rng of its own.
"""

from __future__ import annotations

import random

from nhc.dungeon.building import Building
from nhc.dungeon.furnish import furnish_room
from nhc.dungeon.model import (
    CrossShape, Decor, Level, Room, SurfaceType,
)
from nhc.dungeon.placing import covered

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
    "shop": (("shop", "workshop", "cellar"), ("bedroom", "study")),
    "stable": (("stable",), ("granary",)),
    "temple": (("temple", "study"), ("bedroom",)),
    "tower": (("guardroom", "kitchen", "cellar"), ("bedroom", "armory"),
              ("study", "library")),
    "training": (("training", "armory"), ("barracks",)),
}

# What those who live in a house may work at, in its workshop.
TRADES = ("workshop", "bakery", "butchery", "pottery", "tannery", "weaving")

# The floors of a house: on the ground, and on boards above it.
GROUND_FLOORS: dict[str, tuple[str, ...]] = {
    "armory": ("setts", "flagstone"), "barracks": ("flagstone", "pine"),
    "bedroom": ("oak", "pine"), "cellar": ("cobblestone", "dirt"),
    "cottage": ("pine", "flagstone"), "granary": ("pine",),
    "guardroom": ("flagstone", "setts"),
    "hall": ("pinwheel", "hopscotch", "opus-romano"),
    "kitchen": ("brick", "opus-spicatum", "flagstone"),
    "laboratory": ("ashlar", "opus-reticulatum"),
    "library": ("parquet", "herringbone"), "ruin": ("crazy-paving",),
    "shop": ("oak", "pine", "flagstone"),
    "stable": ("cobbled-dirt", "cobblestone"),
    "study": ("parquet", "herringbone", "walnut"),
    "tavern": ("oak", "flagstone", "weathered-wood"),
    "temple": ("mosaic", "opus-romano"),
    "training": ("sand", "dirt"), "workshop": ("brick", "pine"),
    "bakery": ("brick", "flagstone"), "butchery": ("flagstone", "setts"),
    "pottery": ("brick", "cobblestone"), "tannery": ("cobblestone", "dirt"),
    "weaving": ("pine", "oak"),
}
UPPER_FLOORS: dict[str, tuple[str, ...]] = {
    "bedroom": ("oak", "herringbone", "walnut"),
    "study": ("parquet", "walnut"), "library": ("parquet", "herringbone"),
    "granary": ("weathered-wood", "pine"),
    "laboratory": ("brick", "ashlar"),
}
_BOARDS = ("oak", "pine")
# Houses of earth and of wood have few floors but their own.
_PLAIN_HOUSES = {"wood": ("bedroom", "granary"), "earth": ()}

# What the builder of a house has paved already.
_PAVED = frozenset({
    SurfaceType.PAVEMENT, SurfaceType.PAVED, SurfaceType.BRICK,
    SurfaceType.FLAGSTONE, SurfaceType.OPUS_ROMANO,
})

# Less than this is a closet.
SMALLEST = 9


def furnish_building(building: Building, use: str) -> None:
    """Furnish the rooms of each floor, once."""
    floors = INTERIORS[use]
    trade = random.Random(f"{building.id}:trade").choice(TRADES)
    for index, floor in enumerate(building.floors):
        if floor.decor:
            continue
        kinds = floors[min(index, len(floors) - 1)]
        rooms = sorted(
            floor.rooms, key=lambda r: -r.rect.width * r.rect.height)
        if use == "residential" and not index and len(rooms) < 3:
            # A small house: with no floor above, they sleep below.
            live = "cottage" if len(building.floors) == 1 else "kitchen"
            kinds = (live, "workshop")
        for i, room in enumerate(rooms):
            kind = kinds[i % len(kinds)]
            if kind == "workshop":
                kind = trade
            _lay_floor(building, floor, index, room, kind)
            if room.rect.width * room.rect.height < SMALLEST:
                continue
            furnish_room(floor, room, kind, random.Random(
                f"{building.id}:{index}:{i}:furniture"))
            if kind == "temple" and isinstance(room.shape, CrossShape):
                _fill_cross(floor, room)


def _fill_cross(floor: Level, room: Room) -> None:
    """Benches on both sides of the nave of a temple that is a cross,
    before its altar, and a chapel at the end of each arm."""
    own = room.floor_tiles()
    r = room.rect
    # Those of any temple would stand in the crossing.
    floor.decor = [d for d in floor.decor if d.thing != "bench"]
    middle = [y for y in range(r.y, r.y2) if (r.x, y) in own]
    nave = [x for x in range(r.x, r.x2) if (x, r.y) in own]
    kept = {(x + i, y + j) for x, y, tile in floor.iter_world()
            if tile.feature for i in (-1, 0, 1) for j in (-1, 0, 1)}
    kept |= {s for d in floor.decor for s in covered(d)}

    def put(thing: str, x: int, y: int, **kw: object) -> None:
        new = Decor(thing, x, y, **kw)
        squares = covered(new)
        if squares <= own - kept:
            floor.decor.append(new)
            kept.update(squares)

    each = (len(nave) - 1) // 2     # with an aisle between them
    for y in range(middle[-1] + 1, r.y2 - 1, 2):
        for i in range(each):
            put("bench", nave[i], y, facing="north")
            put("bench", nave[-1 - i], y, facing="north")
    at = middle[len(middle) // 2]
    for x, facing, inward in ((r.x, "east", 1), (r.x2 - 1, "west", -1)):
        put("statue", x, at, facing=facing)
        put("candelabrum", x, at - 1)
        put("candelabrum", x, at + 1)
        put("cushions", x + 2 * inward, at)
    put("round-rug", nave[len(nave) // 2], at, size=min(
        len(nave), len(middle)) * 0.7)


def _lay_floor(
    building: Building, floor: Level, index: int, room: Room, kind: str,
) -> None:
    """Pave a room, or lay boards, by what it is for. Rooms of a kind on
    the same floor of a house have the same."""
    if room.floor or any(
            floor.tile_at(*s).surface_type in _PAVED
            for s in room.floor_tiles() if floor.tile_at(*s) is not None):
        return
    luck = random.Random(f"{building.id}:{index}:{kind}:floor")
    if index:
        choice = UPPER_FLOORS.get(kind, _BOARDS)
    else:
        choice = GROUND_FLOORS[kind]
    own = _PLAIN_HOUSES.get(floor.interior_floor)
    if own is not None and (index or kind in own or not own):
        return
    if building.wall_material == "brick":
        # Not to lose the walls in the floor.
        choice = tuple(f for f in choice if f != "brick") or choice
    room.floor = luck.choice(choice)


def use_of(kind: str, building: Building) -> str:
    """What a building of a site is for."""
    if building.id.endswith("_barn"):
        return "barn"
    if "_keep_sparse_" in building.id:
        return "keep-yard"
    if kind == "mage_residence":
        return "mage"
    return kind if kind in INTERIORS else "residential"
