"""The gardens of a city have kerbs, and no square corners."""

from __future__ import annotations

import random

from shapely.geometry import LineString, Point, Polygon

from nhc.dungeon.model import SurfaceType
from nhc.rendering.ir_emitter import _up_to_the_kerbs
from nhc.sites.town import assemble_town


def _city(seed=1, size="city"):
    return assemble_town(f"c{seed}", random.Random(seed), size_class=size)


def _kerbs(level):
    """Those of the gardens; the quays of a canal are not closed."""
    return [r for r in level.runs
            if r.kind == "kerb" and not (level.pools and _is_quay(r))]


def _is_quay(run):
    return run.points[0] != run.points[-1]


def test_every_garden_lies_within_a_kerb():
    level = _city().surface
    plots = [Polygon(r.points) for r in _kerbs(level)]
    assert plots
    for x, y, tile in level.iter_world():
        if tile.surface_type is SurfaceType.GARDEN:
            assert any(p.distance(Point(x + 0.5, y + 0.5)) < 0.1
                       for p in plots), (x, y)


def test_a_kerb_stays_on_the_grass_and_goes_all_round():
    level = _city().surface
    for run in _kerbs(level):
        assert run.points[0] == run.points[-1]
        for x, y in run.points:
            near = {level.tile_at(int(x + i), int(y + j)).surface_type
                    for i in (-0.1, 0.1) for j in (-0.1, 0.1)}
            assert SurfaceType.GARDEN in near


def test_hedges_stand_inside_and_leave_a_way_in():
    found = 0
    for seed in range(4):
        level = _city(seed).surface
        plots = [Polygon(r.points) for r in _kerbs(level)]
        for run in level.runs:
            if run.kind != "clipped-hedge":
                continue
            found += 1
            assert any(p.contains(LineString(run.points)) for p in plots)
            assert Point(run.points[0]).distance(Point(run.points[-1])) > 0.6
    assert found


def test_no_kerbs_in_a_village():
    assert not _city(size="village").surface.runs


def test_the_paving_goes_up_to_the_kerb():
    level = _city().surface
    level.runs, level.pools = _kerbs(level)[:1], []
    plot = Polygon(level.runs[0].points)
    x0, y0, x1, y1 = (v * 32 for v in plot.bounds)
    yard = Polygon([(x0 - 64, y0 - 64), (x1 + 64, y0 - 64),
                    (x1 + 64, y1 + 64), (x0 - 64, y1 + 64)],
                   [[(x0, y0), (x1, y0), (x1, y1), (x0, y1)]])
    paved = _up_to_the_kerbs(level, yard)
    assert abs(yard.envelope.area - paved.area - plot.area * 1024) < (
        yard.envelope.area * 0.12)
    assert paved.contains(Point(x0 + 1, y0 + 1)), "the corner is paved"
