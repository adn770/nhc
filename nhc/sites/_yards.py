"""Back yards: a fenced piece of ground against a house, with what its
people keep there."""

from __future__ import annotations

import random

from nhc.dungeon.building import Building
from nhc.dungeon.model import (
    Decor, GroundPatch, Level, Rect, SurfaceType, Terrain,
)
from nhc.dungeon.placing import OPPOSITE, SIDES, Square, covered
from nhc.sites._ground import beside_doors, fence_round
from nhc.sites._livestock import size_of
from nhc.sites._site import Site

WITHOUT = frozenset({"temple", "stable", "training"})
# Of the houses that have the room for one.
SHARE = 0.8
DEEPEST, SHALLOWEST = 6, 3
WIDEST, NARROWEST = 9, 4
# What stands in a yard: the thing, how likely, and its size.
STANDING: tuple[tuple[str, float, float], ...] = (
    ("privy", 0.7, 1.2), ("garden-shed", 0.4, 1.7), ("clothesline", 0.5, 1.4),
    ("woodpile", 0.4, 1.0), ("beehive", 0.2, 1.0), ("barrel", 0.4, 0.9),
)
# Beasts, and where they sleep.
KEPT = (("chicken-coop", "chicken", 4), ("kennel", "dog", 1),
        ("chicken-coop", "goose", 3))
_SOFT = (SurfaceType.FIELD, SurfaceType.GARDEN)


def _rects(house: Rect, side: str, width: int, deep: int) -> list[Rect]:
    """The places for a yard of a size against a side of a house."""
    if side in ("north", "south"):
        y = house.y - deep if side == "north" else house.y2
        return [Rect(x, y, width, deep)
                for x in range(house.x, house.x2 - width + 1)]
    x = house.x - deep if side == "west" else house.x2
    return [Rect(x, y, deep, width)
            for y in range(house.y, house.y2 - width + 1)]


def _squares(r: Rect) -> set[Square]:
    return {(x, y) for x in range(r.x, r.x2) for y in range(r.y, r.y2)}


def _free(surface: Level, off: set[Square]) -> set[Square]:
    return {
        (x, y) for x, y, tile in surface.iter_world()
        if tile.terrain is Terrain.GRASS and tile.surface_type in _SOFT
        and tile.feature in (None, "tree", "bush", "flower")
        and (x, y) not in off
        and 1 < x < surface.width - 2 and 1 < y < surface.height - 2}


def _against(yard: Rect, side: str, floor: set[Square]) -> bool:
    """Whether the house closes the whole of its side: one in an L does
    not reach every edge of its rectangle."""
    dx, dy = SIDES[OPPOSITE[side]]
    own = _squares(yard)
    return {(x + dx, y + dy) for x, y in own} - own <= set(floor)


def _choose(building: Building, free: set[Square],
            rng: random.Random) -> tuple[Rect, str] | None:
    """The largest yard there is room for, and the side it is on."""
    house = building.base_rect
    floor = building.base_shape.floor_tiles(house)
    sides = list(SIDES)
    rng.shuffle(sides)
    for deep in range(DEEPEST, SHALLOWEST - 1, -1):
        for side in sides:
            along = (house.width if side in ("north", "south")
                     else house.height)
            for width in range(min(along, WIDEST), NARROWEST - 1, -1):
                fit = [r for r in _rects(house, side, width, deep)
                       if _squares(r) <= free and _against(r, side, floor)]
                if fit:
                    return rng.choice(fit), side
    return None


def _fill(surface: Level, yard: Rect, side: str, green: bool,
          rng: random.Random) -> None:
    # The house closes its own side; the way in is on the far one.
    fence_round(surface, yard, gap=side, bare=OPPOSITE[side])
    # The fence stands on the squares at the edge.
    dx, dy = SIDES[OPPOSITE[side]]
    squares = _squares(yard)
    free = {(x, y) for x, y in squares if all(
        (x + i, y + j) in squares or (i, j) == (dx, dy)
        for i, j in SIDES.values())}
    # A way kept clear from the gate to the wall.
    if side in ("north", "south"):
        middle = yard.x + yard.width // 2
        free -= {(middle, y) for y in range(yard.y, yard.y2)}
    else:
        middle = yard.y + yard.height // 2
        free -= {(x, middle) for x in range(yard.x, yard.x2)}
    # Rows of greens along one of the fences.
    if green and rng.random() < 0.6:
        rows = (
            {(x, y) for x, y in free if x < middle}
            if side in ("north", "south") else
            {(x, y) for x, y in free if y < middle})
        if len(rows) >= 3:
            surface.patches.append(GroundPatch(
                "vegetables", rows, upright=side in ("north", "south")))
            free -= rows

    def stand(thing: str, size: float) -> bool:
        spots = sorted(free)
        if not spots:
            return False
        x, y = rng.choice(spots)
        surface.decor.append(Decor(thing, x, y, size=size))
        free.difference_update(
            {(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)}
            if size > 1.1 else {(x, y)})
        return True

    for thing, chance, size in STANDING:
        if rng.random() < chance:
            stand(thing, size)
    if rng.random() < 0.5:
        home, beast, many = rng.choice(KEPT)
        if stand(home, 1.0):
            for _ in range(rng.randint(1, many)):
                stand(beast, size_of(beast))


def fence_yards(site: Site, roles: dict[str, str],
                green: bool = True) -> list[Rect]:
    """Give the houses of a settlement their yards, with grass and greens
    where the land is ``green``. Returns them."""
    surface = site.surface
    rng = random.Random(f"{site.id}:yards")
    # The fence may take the square beyond the yard.
    off = {(x + i, y + j) for x, y in beside_doors(site)
           for i in (-1, 0, 1) for j in (-1, 0, 1)} | {
        (e.x, e.y) for e in surface.entities} | {
        s for d in surface.decor for s in covered(d)} | {
        s for p in surface.patches for s in p.squares}
    yards = []
    for building in site.buildings:
        if roles.get(building.id) in WITHOUT:
            continue
        if rng.random() >= SHARE:
            continue
        # Nor may it go into the house next door.
        others = {(x + i, y + j) for b in site.buildings if b is not building
                  for x, y in b.base_shape.floor_tiles(b.base_rect)
                  for i in (-1, 0, 1) for j in (-1, 0, 1)}
        found = _choose(building, _free(surface, off | others), rng)
        if found is None:
            continue
        yard, side = found
        own = _squares(yard)
        for at in own:
            surface.tile_at(*at).feature = None
        if green:
            surface.patches.append(GroundPatch("grass", own))
        _fill(surface, yard, side, green, rng)
        yards.append(yard)
        off |= {(x + i, y + j) for x, y in own
                for i in (-1, 0, 1) for j in (-1, 0, 1)}
    return yards
