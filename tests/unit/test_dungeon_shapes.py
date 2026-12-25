"""The shapes that only special rooms have a use for."""

from __future__ import annotations

import math

import pytest
from shapely.geometry import Point

from nhc.dungeon.shapes import parse_lines, parse_shapes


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


@pytest.mark.parametrize("petals", range(3, 13))
def test_a_flower_has_no_holes(petals):
    assert not parse_shapes([f"flower {petals} 9 at 7:7"]).interiors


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


# ── More of them ───────────────────────────────────────────────


def shape(*texts):
    return parse_shapes(texts)


@pytest.mark.parametrize("text, wide, high", [
    ("triangle 8 at 10:10", 8, 6.93),
    ("cross 9 3 at 10:10", 9, 9),
    ("arch 6x9 at 10:10", 6, 9),
    ("lens 12x5 at 10:10", 12, 5),
    ("heart 9 at 10:10", 9, 9),
    ("drop 6 at 10:10", 6, 9),
])
def test_the_new_kinds_are_as_big_as_they_say(text, wide, high):
    x0, y0, x1, y1 = shape(text).bounds
    assert (x1 - x0, y1 - y0) == pytest.approx((wide, high), abs=0.35)
    assert ((x0 + x1) / 2, (y0 + y1) / 2) == pytest.approx((10, 10), abs=0.35)
    assert shape(text).is_valid


def test_a_cross_has_arms_and_no_corners():
    cross = shape("cross 9 3 at 10:10")
    assert cross.area == pytest.approx(9 * 3 * 2 - 9)
    assert not cross.contains(Point(13, 13))


def test_an_arch_is_round_to_the_north_only():
    arch = shape("arch 6x9 at 10:10")
    assert not arch.contains(Point(7.3, 5.8))
    assert arch.contains(Point(7.3, 14.2))


def test_a_shape_is_repeated_about_a_point():
    round_ = shape("circle 2 at 10:4 x6 about 10:10")
    assert len(round_.geoms) == 6
    assert round_.centroid.distance(Point(10, 10)) < 1e-6
    # They turn as they go: a slab to the north lies flat in the east.
    slabs = shape("rect 1x4 at 10:4 x4 about 10:10")
    assert slabs.contains(Point(14.5, 10)) and slabs.contains(Point(16, 10))
    assert not slabs.contains(Point(16, 11))


def test_a_shape_is_repeated_in_a_row():
    row = shape("circle 1 at 2:5 x4 by 3:0")
    assert [round(g.centroid.x) for g in row.geoms] == [2, 5, 8, 11]
    back = shape("circle 1 at 9:9 x2 by -3:-2")
    assert back.contains(Point(6, 7))


def test_a_hollow_shape_is_only_its_rim():
    rim = shape("rect 10x6 at 10:10 hollow 1")
    assert rim.area == pytest.approx(60 - 8 * 4)
    assert not rim.contains(Point(10, 10))
    # Too small to be hollow, it stays whole.
    assert shape("circle 2 at 5:5 hollow 3").contains(Point(5, 5))


def test_keep_leaves_what_two_shapes_share():
    both = shape("circle 10 at 10:10", "keep rect 20x4 at 10:10")
    assert both.bounds[1::2] == pytest.approx((8, 12))
    assert both.contains(Point(6, 10)) and not both.contains(Point(10, 13))


def test_lines_go_through_points_or_along_a_shape():
    (line,) = parse_lines("through 1:1 5:1")
    assert list(line.coords) == [(1, 1), (5, 1)]
    (edge,) = parse_lines("along circle 6 at 5:5")
    assert edge.is_ring and edge.length == pytest.approx(6 * math.pi, rel=.01)
    assert len(parse_lines("along ring 8 4 at 5:5")) == 2
    spokes = parse_lines("through 10:8 10:4 x8 about 10:10")
    assert len(spokes) == 8
    assert all(s.length == pytest.approx(4) for s in spokes)
    assert len(parse_lines("curved through 1:1 3:4 1:8 mirrored 10")) == 2


@pytest.mark.parametrize("text, says", [
    ("cross 3 9 at 5:5", "wider than its arms"),
    ("circle 3 at 5:5 x1 about 9:9", "two or more"),
    ("lens 4x9 at 5:5", "wider than"),
    ("arch 6x2 at 5:5", "as high as half"),
])
def test_what_is_wrong_with_the_new_ones(text, says):
    with pytest.raises(ValueError, match=says):
        parse_shapes([text])


def test_a_line_cannot_go_along_a_cut():
    with pytest.raises(ValueError, match="along"):
        parse_lines("along cut circle 5 at 5:5")
