"""Streets and fields of generated places have no steps nor hard corners,
and yet leave no gap where they meet a house or other paving."""

from __future__ import annotations

from shapely.geometry import Point, Polygon, box

from nhc.rendering._ir_helpers import CELL
from nhc.rendering.organic import field, lane, street

SIZE = (30, 30)
#: A street that goes down by steps.
STEPS = {(x, y) for n in range(8) for x in (4 + n, 5 + n, 6 + n)
         for y in (4 + n, 5 + n)}


def _square(x: int, y: int):
    return box(x * CELL, y * CELL, (x + 1) * CELL, (y + 1) * CELL)


def _along_axes(geom) -> float:
    """How much of the outline runs straight along an axis."""
    pts = list(geom.exterior.coords)
    flat = sum(abs(a[0] - b[0]) + abs(a[1] - b[1])
               for a, b in zip(pts, pts[1:]) if a[0] == b[0] or a[1] == b[1])
    return flat / geom.exterior.length


def test_a_street_has_no_steps() -> None:
    drawn = street(STEPS, set(), set(), 7, *SIZE)
    assert drawn.geom_type == "Polygon"
    assert _along_axes(drawn) < 0.05
    # The squares one walks on are still street.
    middles = [Point((x + .5) * CELL, (y + .5) * CELL) for x, y in STEPS]
    assert sum(drawn.contains(p) for p in middles) >= 0.9 * len(middles)


def test_a_street_reaches_the_houses_beside_it() -> None:
    way = {(x, y) for x in range(5, 20) for y in (10, 11)}
    houses = {(x, y) for x in range(8, 14) for y in range(5, 10)}
    drawn = street(way, set(), houses, 7, *SIZE)
    for x in range(9, 13):
        assert drawn.buffer(0.01).contains(_square(x, 10))


def test_a_yard_runs_in_under_the_street_laid_after_it() -> None:
    yard = {(x, y) for x in range(5, 12) for y in range(10, 14)}
    way = {(x, y) for x in range(12, 18) for y in range(10, 14)}
    both = street(yard, way, set(), 7, *SIZE).union(
        street(way, set(), set(), 8, *SIZE))
    seam = box(11.5 * CELL, 11 * CELL, 12.5 * CELL, 13 * CELL)
    assert seam.difference(both).area < 1.0


def test_long_shallow_steps_go_too() -> None:
    way = {(x, 10 + x // 4 + n) for x in range(4, 28) for n in (0, 1)}
    assert _along_axes(street(way, set(), set(), 7, *SIZE)) < 0.05


def test_a_street_runs_on_off_the_map() -> None:
    way = {(x, y) for x in range(0, 9) for y in (10, 11)}
    drawn = street(way, set(), set(), 7, *SIZE)
    assert drawn.bounds[0] == 0.0
    edge = drawn.intersection(box(0, 0, 1, SIZE[1] * CELL))
    assert edge.area > 1.6 * CELL


def test_a_garden_within_a_street_stays_open() -> None:
    way = {(x, y) for x in range(5, 15) for y in range(5, 15)}
    way -= {(x, y) for x in (9, 10, 11) for y in (9, 10, 11)}
    assert not street(way, set(), set(), 7, *SIZE).contains(
        Point(10.5 * CELL, 10.5 * CELL))


def test_small_gardens_keep_their_shape() -> None:
    way = {(x, y) for x in range(5, 15) for y in range(5, 15)}
    way -= {(9, 9), (10, 9), (9, 10), (10, 10), (9, 11)}
    garden = street(way, set(), set(), 7, *SIZE, step=0.3).interiors[0]
    assert abs(Polygon(garden).area / (5 * CELL * CELL) - 1) < 0.15


def test_a_field_is_a_little_uneven_and_keeps_its_size() -> None:
    geom = box(5 * CELL, 5 * CELL, 13 * CELL, 11 * CELL)
    drawn = field(geom, 7, *SIZE)
    assert _along_axes(drawn) < 0.05
    assert abs(drawn.area / geom.area - 1) < 0.06
    assert drawn.symmetric_difference(geom).area < 0.1 * geom.area


def test_the_places_of_beb_keep_their_streets() -> None:
    from types import SimpleNamespace

    from nhc.rendering.ir_emitter import _settled
    level = object()
    for kind, settled in (("town", True), ("authored", False)):
        site = SimpleNamespace(kind=kind, surface=level, open_country=False)
        builder = SimpleNamespace(site=site, ctx=SimpleNamespace(level=level))
        assert _settled(builder) is settled
    assert not _settled(SimpleNamespace(
        site=None, ctx=SimpleNamespace(level=level)))


def test_a_lane_is_as_wide_at_its_turns_as_between_them() -> None:
    # Six squares along, one down, and so on: long shallow steps.
    path = {(2 + 6 * n + i, 5 + n) for n in range(4) for i in range(7)}
    drawn = lane(path, set(), 7, *SIZE)
    for x in range(4, 25):
        cut = drawn.intersection(box(x * CELL, 0, x * CELL + 1, 30 * CELL))
        assert 0.6 * CELL < cut.area < 1.7 * CELL, x
    assert _along_axes(drawn) < 0.05


def test_a_lane_keeps_to_the_walls_beside_it() -> None:
    houses = {(x, y) for x in range(8, 14) for y in range(6, 10)}
    path = {(x, 5) for x in range(2, 20)} | {(7, y) for y in range(5, 12)}
    drawn = lane(path, houses, 3, *SIZE)
    for x in range(9, 14):
        assert drawn.covers(Point((x + 0.5) * CELL, 6 * CELL - 1))


def test_a_scrap_of_grass_in_a_lane_is_trodden() -> None:
    path = {(x, y) for x in range(3, 14) for y in range(4, 8)}
    path -= {(8, 5), (9, 5)}
    drawn = lane(path, set(), 3, *SIZE)
    assert not drawn.interiors
