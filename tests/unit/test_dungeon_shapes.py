"""The shapes that only special rooms have a use for."""

from __future__ import annotations

import math

import pytest
from shapely.geometry import Point

from nhc.dungeon.shapes import parse_shapes


def test_a_gear_has_teeth_between_two_circles():
    gear = parse_shapes(["gear 8 10 7 at 6:6"])
    assert math.pi * 3.5 ** 2 < gear.area < math.pi * 5 ** 2
    out = [math.dist(p, (6, 6)) for p in gear.exterior.coords]
    assert max(out) == pytest.approx(5, abs=0.01)
    assert min(out) == pytest.approx(3.5, abs=0.15)
    # A tooth to the north, and a gap half a step from it.
    assert gear.contains(Point(6, 1.4))
    a = math.radians(360 / 16)
    assert not gear.contains(
        Point(6 + 4.6 * math.sin(a), 6 - 4.6 * math.cos(a)))


def test_a_flower_has_round_petals():
    flower = parse_shapes(["flower 4 12 at 7:7"])
    assert flower.geom_type == "Polygon" and not flower.interiors
    assert flower.bounds == pytest.approx((1, 1, 13, 13), abs=0.05)
    assert flower.contains(Point(7, 7))
    assert not flower.contains(Point(2.3, 2.3)), "nothing between petals"


def test_a_spiral_winds_in_without_touching_itself():
    spiral = parse_shapes(["spiral 2 15 2 at 8:8"])
    assert spiral.geom_type == "Polygon" and not spiral.interiors
    assert spiral.contains(Point(8, 8))
    x0, y0, x1, y1 = spiral.bounds
    assert max(x1 - x0, y1 - y0) <= 15.01
    # Out from the middle one goes through a wall, twice at least.
    inside = [spiral.contains(Point(8, 8 - r / 10)) for r in range(75)]
    assert sum(a != b for a, b in zip(inside, inside[1:])) >= 3


def test_a_crescent_is_a_circle_without_another():
    moon = parse_shapes(["crescent 10 at 6:6"])
    assert moon.geom_type == "Polygon"
    assert moon.contains(Point(1.8, 6)) and not moon.contains(Point(9, 6))


@pytest.mark.parametrize("text, says", [
    ("gear 8 5 7 at 6:6", "outer width comes first"),
    ("gear 2 9 7 at 6:6", "three teeth or more"),
    ("flower 2 9 at 6:6", "three petals or more"),
    ("spiral 3 9 3 at 6:6", "no room for"),
])
def test_what_is_wrong_with_them(text, says):
    with pytest.raises(ValueError, match=says):
        parse_shapes([text])
