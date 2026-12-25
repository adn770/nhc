"""The ponds and patches of wild country have neither sides nor corners."""

import math
import random

import pytest
from shapely.geometry import Point, box
from shapely.ops import unary_union

from nhc.rendering._ir_helpers import CELL
from nhc.rendering.organic import rounded


def pond(seed: int) -> set[tuple[int, int]]:
    rng = random.Random(seed)
    a, b = rng.uniform(2, 5), rng.uniform(2, 5)
    return {(x, y) for x in range(-6, 7) for y in range(-6, 7)
            if (x / a) ** 2 + (y / b) ** 2 <= 1}


def union(squares):
    return unary_union([box(x * CELL, y * CELL, (x + 1) * CELL, (y + 1) * CELL)
                        for x, y in squares])


@pytest.mark.parametrize("seed", range(8))
def test_a_shore_turns_little_by_little(seed) -> None:
    ring = rounded(union(pond(seed)), seed).exterior
    count = int(ring.length / (CELL / 2))
    at = [ring.interpolate(i / count, normalized=True) for i in range(count)]
    ways = [math.atan2(b.y - a.y, b.x - a.x)
            for a, b in zip(at, at[1:] + at[:1])]
    turns = [abs(math.remainder(b - a, math.tau))
             for a, b in zip(ways, ways[1:] + ways[:1])]
    assert max(turns) < math.radians(60)


@pytest.mark.parametrize("seed", range(8))
def test_a_shore_keeps_to_its_squares(seed) -> None:
    squares = pond(seed)
    drawn = rounded(union(squares), seed)
    assert drawn.area == pytest.approx(len(squares) * CELL ** 2, rel=0.15)
    centres = [Point((x + 0.5) * CELL, (y + 0.5) * CELL) for x, y in squares]
    assert sum(drawn.contains(c) for c in centres) >= 0.9 * len(centres)


def test_an_island_stays() -> None:
    squares = {(x, y) for x in range(9) for y in range(9)}
    squares -= {(x, y) for x in (3, 4, 5) for y in (3, 4, 5)}
    assert not rounded(union(squares), 1).contains(
        Point(4.5 * CELL, 4.5 * CELL))
