"""The roads of the open country, where there is no water to cross: they
bend, part in two, and have what stands by a road."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from nhc.dungeon.model import Decor, GroundPatch
from nhc.dungeon.placing import Square

if TYPE_CHECKING:
    from nhc.sites.wild import Country

FORK = 0.45
AVENUE = 0.3
STONES = 0.35
OLD_PAVING = 0.25
Point = tuple[float, float]


def _curve(a: Point, by: Point, b: Point) -> list[Square]:
    """The squares of a bend from ``a`` to ``b``, drawn towards ``by``."""
    steps = round(2 * (math.dist(a, by) + math.dist(by, b))) + 1
    out: list[Square] = []
    for n in range(steps + 1):
        t = n / steps
        at = tuple(round((1 - t) ** 2 * p + 2 * t * (1 - t) * q + t * t * r)
                   for p, q, r in zip(a, by, b))
        if not out or out[-1] != at:
            out.append(at)
    return out


def _goal(c: "Country", side: str) -> Point:
    if side == "north":
        return (c.rng.uniform(c.w * 0.2, c.w * 0.8), -1)
    return (-1 if side == "west" else c.w,
            c.rng.uniform(c.h * 0.15, c.h * 0.6))


def _broad(line: list[Square]) -> set[Square]:
    return {(x + i, y + j) for x, y in line for i in (0, 1) for j in (0, 1)}


def wild_road(c: "Country") -> None:
    """From below, where one comes in, off by the top or a side."""
    rng = c.rng
    start = (c.w // 2, c.h)
    sides = rng.sample(("north", "west", "east"), 2)
    ends = _goal(c, sides[0])
    by = (c.w / 2 + rng.uniform(-6, 6), c.h * rng.uniform(0.3, 0.6))
    line = _curve(start, by, ends)
    squares = _broad(line)
    if rng.random() < FORK:
        fork = line[round(len(line) * rng.uniform(0.35, 0.5))]
        to = _goal(c, sides[1])
        by = (fork[0] + (to[0] - fork[0]) * 0.4, fork[1] - 3)
        squares |= _broad(_curve(fork, by, to))
    else:
        fork = None
    squares = {s for s in squares if c.inside(s)}
    c.surface.patches.append(GroundPatch("dirt", squares, soft=True))
    if rng.random() < OLD_PAVING:
        # Somebody paved it once, and not all has gone.
        at = rng.choice(line[len(line) // 4:-len(line) // 4])
        c.surface.patches.append(GroundPatch("cobbled-dirt", {
            s for s in squares if math.dist(s, at) < 4.5}, soft=True))
    c.way |= squares
    c.taken |= squares
    for x, y in squares:
        c.surface.tile_at(x, y).feature = None
    if fork is not None:
        _beside(c, "sign", [fork], 3, size=1.5)
    if rng.random() < AVENUE:
        _avenue(c, line)
    elif rng.random() < STONES:
        _beside(c, rng.choice(("cairn", "gravestone", "monolith")),
                line[5::11], 3)


def _beside(c: "Country", thing: str, points: list[Square],
            reach: int, size: float = 1.0) -> None:
    """One ``thing`` by the road at each of some points of it."""
    for px, py in points:
        free = sorted(
            (math.dist((x, y), (px, py)), x, y)
            for x in range(px - reach, px + reach + 1)
            for y in range(py - reach, py + reach + 1)
            if c.inside((x, y), 1) and (x, y) not in c.taken)
        if free:
            _, x, y = free[0]
            c.surface.decor.append(Decor(thing, x, y, size=size))
            c.taken.add((x, y))


def _avenue(c: "Country", line: list[Square]) -> None:
    """Trees in two rows, that somebody planted."""
    for n in range(3, len(line) - 3, 4):
        (x0, y0), (x1, y1) = line[n - 2], line[n + 2]
        long = math.dist((x0, y0), (x1, y1)) or 1
        dx, dy = (y1 - y0) / long, (x0 - x1) / long
        for side in (-2.6, 2.6):
            at = (round(line[n][0] + .5 + dx * side),
                  round(line[n][1] + .5 + dy * side))
            if c.inside(at, 1) and at not in c.taken:
                c.surface.tile_at(*at).feature = "tree"
                c.taken.add(at)
