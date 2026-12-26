"""What the scenes of the landmarks share: see ``landmarks.py``."""

from __future__ import annotations

import math

from nhc.dungeon.model import GroundPatch
from nhc.sites.places import ring
from nhc.sites.wild import Country, Square

SIDES = ("north", "south", "east", "west")


def some_of(c: Country, at: Square, reach: float,
          *things: tuple[str, float, dict]) -> None:
    """Each thing by its chance, on a square of its own round another."""
    spots = ring(c, at, reach, 9)
    c.rng.shuffle(spots)
    for (thing, chance, how), spot in zip(things, spots):
        if c.rng.random() < chance and c.inside(spot, 1):
            c.put(thing, *spot, **how)


def any_side(c: Country) -> str:
    return c.rng.choice(SIDES)


def field_near(c: Country, at: Square, kind: str) -> None:
    """A tilled field near a place, if there is room for it."""
    w, h = c.rng.randint(6, 10), c.rng.randint(4, 7)
    free = [(x, y) for x in range(2, c.w - w - 2)
            for y in range(2, c.h - h - 6)
            if not any((x + i, y + j) in c.taken
                       for i in range(w) for j in range(h))]
    if not free:
        return
    x, y = min(c.rng.sample(free, min(12, len(free))),
               key=lambda s: math.dist((s[0] + w / 2, s[1] + h / 2), at))
    own = {(x + i, y + j) for i in range(w) for j in range(h)}
    for patch in c.surface.patches:
        patch.squares -= own
    c.surface.patches.append(GroundPatch(kind, own, upright=h > w))
    c.taken |= own


def one_of(c: Country, *some: tuple[str, str]) -> tuple[tuple[str, str], ...]:
    return (c.rng.choice(some),)


def bed_of(c: Country, at: Square) -> tuple[int, int]:
    """The first and the last wet square of a column, about one."""
    x, top = at
    bottom = top
    while (x, top - 1) in c.water:
        top -= 1
    while (x, bottom + 1) in c.water:
        bottom += 1
    return top, bottom


def nearest_water(c: Country, at: Square) -> Square:
    free = [s for s in c.water if not c.by_bridge(*s, 4)]
    return min(sorted(free or c.water), key=lambda s: math.dist(s, at))


def raise_shape(c: Country, relief: str, squares: set[Square],
                heart: Square | None = None, kind: str = "gravel",
                ) -> set[Square]:
    """Ground of a given shape, that nothing is on but the ``heart``."""
    squares = c.whole({
        s for s in squares
        if c.inside(s) and s not in c.water | c.way | c.high})
    if len(squares) < 12:
        return set()
    c.surface.patches.append(GroundPatch(
        kind, squares, soft=True, relief=relief))
    for square in squares - {heart}:
        c.surface.tile_at(*square).feature = None
    c.surface.decor = [d for d in c.surface.decor
                       if (d.x, d.y) not in squares]
    edge = {(x, y) for x, y in squares if any(
        s not in squares
        for s in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))}
    c.slopes |= edge
    c.high |= squares
    c.taken |= edge
    return squares


def open_land(c: Country, at: Square, reach: int) -> bool:
    """Whether so much about it is level and dry; if so, trees are cut."""
    about = {(at[0] + i, at[1] + j) for i in range(-reach, reach + 1)
             for j in range(-reach, reach + 1)
             if math.hypot(i, j) <= reach}
    if (not all(c.inside(s, 1) for s in about)
            or about & (c.water | c.way | c.high | c.slopes)):
        return False
    fell(c, about)
    return True


def fell(c: Country, squares: set[Square]) -> None:
    for square in squares:
        tile = c.surface.tile_at(*square)
        if tile and tile.feature in ("tree", "bush"):
            tile.feature = None
            c.taken.discard(square)
