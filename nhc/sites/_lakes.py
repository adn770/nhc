"""The still waters of the open country: a lake, a bay of a larger one,
two that meet, a few tarns, or one with something on its island."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import TYPE_CHECKING

from nhc.dungeon.model import Decor
from nhc.dungeon.placing import Square
from nhc.hexcrawl.model import Biome

if TYPE_CHECKING:
    from nhc.sites.wild import Country

FARTHEST = 14           # squares of boards that lead to an island
ON_ISLANDS = (
    ("altar", "rune-stone"), ("grave-mound", "monolith"),
    ("dead-tree", "nest"), ("chest", "skull"), ("statue", "urn"),
)


def _one(c: "Country") -> None:
    side = c.rng.choice((0.15, 0.5, 0.85))
    centre = (round(c.w * side), c.rng.randint(4, c.h // 3))
    c.flood(c.blob(centre, c.w * 0.33, flat=0.8))


def _bay(c: "Country") -> None:
    """The rest of it is off the map."""
    left = c.rng.random() < 0.5
    centre = (0 if left else c.w - 1, round(c.h * c.rng.uniform(0.2, 0.5)))
    c.flood(c.blob(centre, c.w * 0.4, flat=1.1))


def _two(c: "Country") -> None:
    y = c.rng.randint(5, max(6, c.h // 3))
    wet: set[Square] = set()
    for share, reach in ((0.27, 0.2), (0.7, 0.24)):
        wet |= c.blob((round(c.w * share), y), c.w * reach, flat=0.8)
    # The narrows between them.
    wet |= {(x, y + j) for x in range(round(c.w * 0.27), round(c.w * 0.7))
            for j in (-1, 0, 1)}
    c.flood(s for s in wet if c.inside(s))


def _tarns(c: "Country") -> None:
    for _ in range(c.rng.randint(3, 5)):
        reach = c.rng.uniform(3, 6)
        at = c.spot(round(reach))
        if at is not None:
            c.flood(c.blob(at, reach, flat=c.rng.uniform(0.7, 1.0)))


def _island(c: "Country") -> None:
    """Boards lead out to it, for whoever wants to know."""
    centre = (round(c.w * c.rng.uniform(0.35, 0.65)), max(9, c.h // 3))
    lake = c.blob(centre, c.w * 0.36, flat=0.8)
    island = c.blob(centre, 3.6, flat=0.8)
    c.flood(lake - island)
    dry = {s for s in island if s not in c.water}
    x = centre[0]
    boards = []
    y = max((j for i, j in dry if i == x), default=centre[1]) + 1
    while (x, y) in c.water:
        boards.append(y)
        y += 1
    if 0 < len(boards) <= FARTHEST and c.inside((x, y)):
        # One more at each end, on the land.
        first, last = boards[0] - 1, boards[-1] + 1
        while first <= last:
            end = min(last, first + 7)
            middle = (first + end) / 2
            c.surface.decor.append(Decor(
                "duckboard", x, int(middle), facing="east",
                long=end - first + 1, dy=middle - int(middle)))
            first = end + 1
        c.taken |= {(x + i, j) for i in (-1, 0, 1)
                    for j in range(boards[0] - 1, y + 1)}
    here, beside = c.rng.choice(ON_ISLANDS)
    c.surface.decor.append(Decor(
        here, *centre, holds=(
            (("gold", "4d6"), ("potion_healing", ""))
            if here == "chest" else ())))
    for i in (-2, 2):
        if (at := (x + i, centre[1])) in dry:
            c.surface.decor.append(Decor(beside, *at))
    c.taken |= dry


LAKES: tuple[Callable[["Country"], None], ...] = (
    _one, _bay, _two, _tarns, _island, _island)


def _fringe(c: "Country", rng: random.Random) -> None:
    for x, y in sorted(c.water):
        near = sum((x + i, y + j) not in c.water
                   for i in (-1, 0, 1) for j in (-1, 0, 1))
        if near >= 2 and rng.random() < 0.12:
            c.surface.decor.append(Decor("lily-pads", x, y))


def wild_lake(c: "Country", road: bool) -> None:
    """Under a ``road`` it is a plain one: that has to go by it."""
    (_one if road else c.rng.choice(LAKES))(c)
    boards = {(d.x, d.y + j) for d in c.surface.decor
              if d.thing == "duckboard" for j in range(-4, 5)}
    c.reeds(0.3)
    water, c.water = c.water, c.water - boards
    if c.biome is not Biome.ICELANDS:
        _fringe(c, c.rng)
    c.water = water
