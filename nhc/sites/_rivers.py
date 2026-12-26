"""The rivers of the open country: across it or down one of its sides,
with narrows and broads, islands, streams that come in and old bends
left behind."""

from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

from nhc.dungeon.model import Decor
from nhc.dungeon.placing import Square

if TYPE_CHECKING:
    from nhc.sites.wild import Country

UPRIGHT = 0.4
ISLAND = 0.4
STREAM = 0.35           # only of a river that goes across
OLD_BEND = 0.5
STONES = 0.6
# How far from the middle of the map a stream comes down: the road that
# goes up there has only the river to cross.
ASIDE = 0.27


def _wander(rng: random.Random, long: int, line: float,
            low: float, high: float) -> list[float]:
    out, lean = [], rng.uniform(-0.3, 0.3)
    for _ in range(long):
        lean = max(-0.7, min(0.7, lean + rng.uniform(-0.25, 0.25)))
        line += lean
        if not low <= line <= high:
            line = max(low, min(high, line))
            lean = -lean / 2
        out.append(line)
    return out


def _joined(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Each widened until it overlaps the one before: water that touches
    by a corner only is no river."""
    out = spans[:1]
    for low, high in spans[1:]:
        before = out[-1]
        out.append((min(low, before[1]), max(high, before[0])))
    return out


def _bed(rng: random.Random, course: list[float], wide: int,
         swell: float) -> list[tuple[int, int]]:
    """From where to where there is water, all along a course."""
    at, slow = rng.uniform(0, math.tau), rng.uniform(5, 9)
    spans = []
    for n, line in enumerate(course):
        more = swell * (1 + math.sin(at + n / slow)) / 2
        spans.append((round(line - more / 2),
                      round(line + wide - 1 + more / 2)))
    return _joined(spans)


def _parted(rng: random.Random, spans: list[tuple[int, int]]) -> tuple[
        set[Square], set[Square]]:
    """A river that parts in two for a while, near one of its ends: its
    squares and those of the island, as (along, across)."""
    half = rng.randint(4, 6)
    middle = rng.choice((half + 2, len(spans) - half - 3))
    # Each arm is a river of its own, that never breaks off.
    left, right = list(spans), list(spans)
    island = set()
    for n in range(middle - half, middle + half + 1):
        thick = 3 * math.sqrt(1 - ((n - middle) / half) ** 2)
        low, high = spans[n]
        heart = (low + high) / 2
        if thick < 1:
            continue
        first, last = round(heart - thick / 2), round(heart + thick / 2)
        left[n] = (min(low, first - 2), first - 1)
        right[n] = (last + 1, max(high, last + 2))
        island |= {(n, i) for i in range(first, last + 1)}
    wet = _squares(_joined(left)) | _squares(_joined(right))
    return wet, island - wet


def _squares(spans: list[tuple[int, int]]) -> set[Square]:
    return {(n, i) for n, (low, high) in enumerate(spans)
            for i in range(low, high + 1)}


def _old_bend(c: "Country") -> None:
    """A half-moon of still water, where the river went once."""
    at = c.spot(5)
    if at is None:
        return
    turn, reach = c.rng.uniform(0, math.tau), c.rng.uniform(3.2, 4.2)
    wet = set()
    for x in range(at[0] - 5, at[0] + 6):
        for y in range(at[1] - 5, at[1] + 6):
            far = math.hypot(x - at[0], y - at[1])
            way = math.atan2(y - at[1], x - at[0]) - turn
            if abs(far - reach) <= 1 and math.cos(way) > -0.35 and (
                    c.inside((x, y), 1)):
                wet.add((x, y))
    c.flood(wet)


def wild_river(c: "Country", road: bool) -> None:
    """A river from side to side, or from top to bottom if no ``road``
    is to go over it."""
    rng = c.rng
    upright = not road and rng.random() < UPRIGHT
    wide = rng.choice((2, 3, 3, 4))
    swell = rng.choice((0, 1.5, 2.5))
    if upright:
        # Away from where one comes in, below in the middle.
        low, high = ((3, c.w * 0.26) if rng.random() < 0.5
                     else (c.w * 0.7, c.w - 5 - wide))
        course = _wander(rng, c.h, rng.uniform(low, high), low, high)
    else:
        course = _wander(rng, c.w, rng.uniform(c.h * 0.25, c.h * 0.5),
                         4, c.h - 13 - wide)
    spans = _bed(rng, course, wide, swell)
    wet, dry = (_parted(rng, spans) if rng.random() < ISLAND
                else (_squares(spans), set()))
    if upright:
        wet, dry = ({(y, x) for x, y in some} for some in (wet, dry))
    c.flood(s for s in wet if c.inside(s))
    if not upright and rng.random() < STREAM:
        _stream(c)
    _plant(c, dry)
    # A road has enough with one river to cross.
    if not road and rng.random() < OLD_BEND:
        _old_bend(c)
    c.reeds(rng.uniform(0.1, 0.25))
    if rng.random() < STONES:
        _stones(c, upright)


def _stream(c: "Country") -> None:
    """Comes down from the top of the map into the river."""
    low, high = ((3, c.w * ASIDE) if c.rng.random() < 0.5
                 else (c.w * (1 - ASIDE), c.w - 5))
    course = _wander(c.rng, c.h, c.rng.uniform(low, high), low, high)
    wide = c.rng.choice((1, 2))
    spans = _joined([(round(x), round(x) + wide) for x in course])
    wet: set[Square] = set()
    for y, (left, right) in enumerate(spans):
        row = {(x, y) for x in range(left, right + 1)}
        wet |= row
        if row <= c.water:
            break
    c.flood(wet)


def _plant(c: "Country", island: set[Square]) -> None:
    """Birds nest where nobody walks."""
    dry = sorted(s for s in island if c.inside(s, 1) and s not in c.taken)
    c.rng.shuffle(dry)
    for thing, chance in (("tree", 0.9), ("nest", 0.5), ("heron", 0.5),
                          ("bush", 0.8), ("tree", 0.4)):
        if dry and c.rng.random() < chance:
            x, y = dry.pop()
            if thing in ("tree", "bush"):
                c.surface.tile_at(x, y).feature = thing
            else:
                c.surface.decor.append(Decor(thing, x, y))
    c.taken |= island


def _stones(c: "Country", upright: bool) -> None:
    """To step on from bank to bank, where it is narrow."""
    if not upright:
        c.cross(c.rng.randint(4, c.w - 5), "stepping-stones")
        return
    for y in c.rng.sample(range(4, c.h - 4), c.h - 8):
        row = sorted(x for x, j in c.water if j == y)
        if row and row[-1] - row[0] == len(row) - 1 and len(row) <= 6 and (
                all(c.inside((x, y), 1) for x in (row[0] - 1, row[-1] + 1))):
            middle = (row[0] + row[-1]) / 2
            c.surface.decor.append(Decor(
                "stepping-stones", int(middle), y, long=len(row) + 2,
                dx=middle - int(middle)))
            return
