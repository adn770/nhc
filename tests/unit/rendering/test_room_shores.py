"""Pools in the rooms of a dungeon have shores, not steps."""

from __future__ import annotations

from nhc.dungeon.generator import GenerationParams
from nhc.dungeon.model import Terrain
from nhc.dungeon.pipeline import generate_level
from nhc.rendering.ir._fb.FloorIR import FloorIR, FloorIRT
from nhc.rendering.ir_emitter import CELL, build_floor_ir

from shapely.geometry import Point, Polygon


def shores(level):
    ir = FloorIRT.InitFromObj(
        FloorIR.GetRootAs(bytes(build_floor_ir(level, seed=1)), 0))
    return [Polygon([(v.x / CELL, v.y / CELL) for v in r.outline.vertices])
            for r in ir.regions if r.id.decode().startswith("water.")]


def wet(level):
    return {(x, y) for x, y, tile in level.iter_world()
            if tile.terrain is Terrain.WATER}


def some_floor():
    return next(level for level in (generate_level(GenerationParams(
        width=80, height=40, depth=3, seed=s)) for s in range(40))
        if len(wet(level)) > 30)


def test_a_generated_pool_has_a_shoreline_over_its_squares():
    level = some_floor()
    drawn = shores(level)
    slanted = sum(
        abs(a[0] - b[0]) > 0.01 and abs(a[1] - b[1]) > 0.01
        for p in drawn for a, b in zip(p.exterior.coords,
                                       p.exterior.coords[1:]))
    assert slanted > 40
    water = wet(level)
    under = sum(any(p.buffer(0.05).contains(Point(x + 0.5, y + 0.5))
                    for p in drawn) for x, y in water)
    assert under > 0.85 * len(water)
    # and it does not run out through the wall
    for x, y, tile in level.iter_world():
        if tile.terrain in (Terrain.WALL, Terrain.VOID):
            assert not any(p.contains(Point(x + 0.5, y + 0.5))
                           for p in drawn)


def test_an_authored_one_keeps_to_its_squares():
    level = some_floor()
    level.metadata.soft_shores = False
    assert all(abs(a[0] - b[0]) < 0.01 or abs(a[1] - b[1]) < 0.01
               for p in shores(level) for a, b in zip(
                   p.exterior.coords, p.exterior.coords[1:]))


def test_so_do_the_green_patches():
    level = next(level for level in (generate_level(GenerationParams(
        width=80, height=40, depth=3, seed=s)) for s in range(60))
        if sum(t.terrain is Terrain.GRASS for *_, t in level.iter_world())
        > 20)
    ir = FloorIRT.InitFromObj(
        FloorIR.GetRootAs(bytes(build_floor_ir(level, seed=1)), 0))
    outlines = [[(v.x, v.y) for v in r.outline.vertices]
                for r in ir.regions if r.id.decode().startswith("grass.")]
    assert any(abs(a[0] - b[0]) > 0.3 and abs(a[1] - b[1]) > 0.3
               for p in outlines for a, b in zip(p, p[1:]))
