"""Where the buildings of a castle stand within its walls.

A plan is laid out from the north-western corner of the wall and then
seen in a mirror, or in two; so none of them has a right side up.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from nhc.dungeon.model import (
    CircleShape, LShape, OctagonShape, Rect, RectShape, RoomShape,
)

Point = tuple[int, int]
NOTCH_CHANCE = 0.35
_NOTCH = (4, 9)         # how much of a side a missing corner takes


@dataclass
class Hall:
    """A building to be: its walls, and how many storeys it may have."""

    rect: Rect
    shape: RoomShape = field(default_factory=RectShape)
    floors: tuple[int, int] = (1, 2)


@dataclass
class Ward:
    """What a wall goes round: its size, the main buildings, the rest."""

    width: int
    height: int
    main: list[Hall]
    sheds: list[Hall]

    @property
    def halls(self) -> list[Hall]:
        return self.main + self.sheds


def _shed(rng: random.Random) -> tuple[int, int]:
    return rng.randint(3, 5), rng.randint(3, 5)


def _row(rng: random.Random, sheds: int) -> Ward:
    """The main ones wall to wall, the sheds in a row before them."""
    main, x = [], 4
    for _ in range(rng.randint(2, 3)):
        w = rng.randint(7, 9)
        main.append(Hall(Rect(x, 4, w, 9), rng.choice(
            (RectShape(), OctagonShape()))))
        x += w
    small, x = [], 4
    for _ in range(sheds):
        w, h = _shed(rng)
        small.append(Hall(Rect(x, 17, w, h), floors=(1, 1)))
        x += w + 2
    return Ward(36, 26, main, small)


def _great_tower(rng: random.Random, sheds: int) -> Ward:
    """One tower over all the others, by itself in the yard."""
    width, size = rng.randint(32, 36), rng.choice((9, 11))
    height = size + 15
    tower = Hall(Rect((width - size) // 2 + rng.randint(-1, 2),
                      height - 4 - size, size, size),
                 rng.choice((OctagonShape(), CircleShape(), RectShape())),
                 (2, 3))
    main = [tower, Hall(Rect(2, 2, rng.randint(10, 13), 6))]
    if rng.random() < 0.6:
        main.append(Hall(Rect(width - 10, 2, 8, 7), rng.choice(
            (RectShape(), OctagonShape()))))
    small = []
    ends = {True: 11, False: 12}
    for n in range(sheds):
        w, h = _shed(rng)
        west = n % 2 == 0
        if ends[west] + h > height - 2:
            continue
        small.append(Hall(Rect(2 if west else width - 2 - w, ends[west],
                               w, h), floors=(1, 1)))
        ends[west] += h + 2
    return Ward(width, height, main, small)


def _court(rng: random.Random, sheds: int) -> Ward:
    """All of them with their backs to the wall, about an open court."""
    width, height = rng.randint(33, 36), 26
    long = rng.randint(13, 16)
    main = [Hall(Rect(2, 2, long, 7)),
            Hall(Rect(2, 11, 7, rng.randint(8, 11)))]
    if rng.random() < 0.6:
        main.append(Hall(Rect(width - 11, 2, 9, 9), rng.choice(
            (CircleShape(), OctagonShape()))))
    small, x = [], 11
    for _ in range(sheds):
        w, h = _shed(rng)
        if x + w > width - 2:
            break
        small.append(Hall(Rect(x, height - 2 - h, w, h), floors=(1, 1)))
        x += w + 2
    return Ward(width, height, main, small)


def _two_towers(rng: random.Random, sheds: int) -> Ward:
    """A hall in the middle, and a tower in each of two corners."""
    width, height = 36, 24
    shape = rng.choice((CircleShape, OctagonShape))
    main = [Hall(Rect(12, 9, 12, 7), rng.choice(
                (RectShape(), RectShape(),
                 LShape("ne", True), LShape("sw", True)))),
            Hall(Rect(2, 2, 9, 9), shape(), (2, 2)),
            Hall(Rect(width - 11, height - 11, 9, 9), shape(), (2, 2))]
    small = []
    ends = {True: width - 2, False: 2}
    for n in range(sheds):
        w, h = _shed(rng)
        north = n % 2 == 0
        x = ends[north] - w if north else ends[north]
        small.append(Hall(Rect(x, 2 if north else height - 2 - h, w, h),
                          floors=(1, 1)))
        ends[north] += -w - 2 if north else w + 2
    return Ward(width, height, main, small)


PLANS: tuple[Callable[[random.Random, int], Ward], ...] = (
    _row, _great_tower, _court, _two_towers)

_ACROSS = {"nw": "ne", "ne": "nw", "sw": "se", "se": "sw"}
_DOWN = {"nw": "sw", "ne": "se", "sw": "nw", "se": "ne"}


def _mirrored(shape: RoomShape, across: bool, down: bool) -> RoomShape:
    if isinstance(shape, LShape):
        corner = shape.corner
        if across:
            corner = _ACROSS[corner]
        if down:
            corner = _DOWN[corner]
        return LShape(corner, winged=shape.winged)
    return shape


def plan_ward(rng: random.Random, sheds: int, origin: Point,
              room: Point) -> Ward:
    """A plan on the map: in the middle of so much ``room`` from
    ``origin``."""
    ward = rng.choice(PLANS)(rng, sheds)
    across, down = rng.random() < 0.5, rng.random() < 0.5
    ox, oy = corner_of(ward, origin, room)
    for hall in ward.halls:
        r = hall.rect
        hall.rect = Rect(
            ox + (ward.width - r.x2 if across else r.x),
            oy + (ward.height - r.y2 if down else r.y), r.width, r.height)
        hall.shape = _mirrored(hall.shape, across, down)
    return ward


def corner_of(ward: Ward, origin: Point, room: Point) -> Point:
    return (origin[0] + (room[0] - ward.width) // 2,
            origin[1] + (room[1] - ward.height) // 2)


def _clear(rects: Iterable[Rect], x: int, y: int, x2: int, y2: int) -> bool:
    return not any(r.x < x2 and x < r.x2 and r.y < y2 and y < r.y2
                   for r in rects)


def wall_round(rng: random.Random, ward: Ward, at: Point) -> list[Point]:
    """The corners of its wall, clockwise; it may lack some, where there
    is nothing."""
    x0, y0 = at
    x1, y1 = x0 + ward.width, y0 + ward.height
    rects = [h.rect for h in ward.halls]

    def cut(corner: str) -> tuple[int, int]:
        w, h = rng.randint(*_NOTCH), rng.randint(*_NOTCH)
        x = x0 if "w" in corner else x1 - w
        y = y0 if "n" in corner else y1 - h
        # The way along the wall stays free.
        free = _clear(rects, x - 2, y - 2, x + w + 2, y + h + 2)
        return (w, h) if free and rng.random() < NOTCH_CHANCE else (0, 0)

    out: list[Point] = []
    w, h = cut("nw")
    out += [(x0, y0 + h), (x0 + w, y0 + h), (x0 + w, y0)] if w else [(x0, y0)]
    w, h = cut("ne")
    out += [(x1 - w, y0), (x1 - w, y0 + h), (x1, y0 + h)] if w else [(x1, y0)]
    w, h = cut("se")
    out += [(x1, y1 - h), (x1 - w, y1 - h), (x1 - w, y1)] if w else [(x1, y1)]
    w, h = cut("sw")
    out += [(x0 + w, y1), (x0 + w, y1 - h), (x0, y1 - h)] if w else [(x0, y1)]
    return out


def gates_of(rng: random.Random, ward: Ward, polygon: list[Point],
             count: int, long: int) -> list[tuple[int, int, int]]:
    """Near the middle of some of the long sides, where one can walk in."""
    rects = [h.rect for h in ward.halls]
    sides = []
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        long_side = abs(a[0] - b[0]) + abs(a[1] - b[1])
        if long_side < 12:
            continue
        ux, uy = (b[0] > a[0]) - (b[0] < a[0]), (b[1] > a[1]) - (b[1] < a[1])
        for n in sorted(range(5, long_side - 4),
                        key=lambda n: abs(n - long_side // 2)):
            x, y = a[0] + ux * n, a[1] + uy * n
            # Broad along the wall, and as deep to both sides of it.
            if _clear(rects, x - 2, y - 2, x + 3, y + 3):
                sides.append((x, y, long))
                break
    rng.shuffle(sides)
    return sides[:count]


def open_ground(squares: set[Point]) -> set[Point]:
    """The largest rectangle within some squares."""
    best: tuple[int, int, int, int, int] = (0, 0, 0, 0, 0)
    if not squares:
        return set()
    x0, x1 = min(x for x, _ in squares), max(x for x, _ in squares)
    y0, y1 = min(y for _, y in squares), max(y for _, y in squares)
    high = dict.fromkeys(range(x0, x1 + 1), 0)
    for y in range(y0, y1 + 1):
        for x in high:
            high[x] = high[x] + 1 if (x, y) in squares else 0
        for x in high:
            low = high[x]
            for x2 in range(x, x1 + 1):
                low = min(low, high[x2])
                if not low:
                    break
                best = max(best, (low * (x2 - x + 1), x, y - low + 1,
                                  x2, y))
    _, ax, ay, bx, by = best
    return {(x, y) for x in range(ax, bx + 1) for y in range(ay, by + 1)}
