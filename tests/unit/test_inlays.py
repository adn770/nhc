"""Inlays, pieces of another floor, and lines on the floor."""

from __future__ import annotations

import subprocess
import sys

import pytest
from shapely.geometry import Point, box

from nhc.authoring.compile import compile_level
from nhc.authoring.place import parse_place
from nhc.authoring.problems import PlaceError
from nhc.dungeon.furnish import MEDALLIONS, inlay_room
from nhc.dungeon.inlays import RUN_KINDS, parse_inlay, parse_runs
from nhc.dungeon.model import (
    CircleShape, Inlay, Level, LevelMetadata, Rect, RectShape, Room, Terrain,
    Tile,
)
from nhc.rendering.ir._fb.FloorIR import FloorIR, FloorIRT
from nhc.rendering.ir_emitter import build_floor_ir
from nhc.rendering.surfaces import FLOORS, RUNS


def level_of(*rooms: Room) -> Level:
    level = Level.create_empty("t", "t", 1, 24, 20)
    level.metadata = LevelMetadata(theme="dungeon")
    for room in rooms:
        level.rooms.append(room)
        for x, y in room.floor_tiles():
            level.set_tile(x, y, Tile(Terrain.FLOOR))
    return level


def ir_of(level: Level) -> FloorIRT:
    return FloorIRT.InitFromObj(
        FloorIR.GetRootAs(bytes(build_floor_ir(level, seed=1)), 0))


def named(ir: FloorIRT, prefix: str) -> list:
    return [r for r in ir.regions if (
        r.id.decode() if isinstance(r.id, bytes) else r.id
    ).startswith(prefix)]


# ── In words ───────────────────────────────────────────────────


def test_an_inlay_is_a_floor_and_a_shape():
    inlay = parse_inlay("mosaic star 5 8 4 at 10:10")
    assert inlay.floor == "mosaic"
    assert inlay.polygon.contains(Point(10, 7))
    many = parse_inlay("oak", ["rect 8x8 at 10:10", "cut circle 4 at 10:10"])
    assert not many.polygon.contains(Point(10, 10))


@pytest.mark.parametrize("text, says", [
    ("mosiac circle 5 at 5:5", 'did you mean "mosaic"'),
    ("mosaic", "an inlay is a floor and a shape"),
    ("mosaic cricle 5 at 5:5", 'did you mean "circle"'),
])
def test_what_is_wrong_with_an_inlay(text, says):
    with pytest.raises(ValueError) as e:
        parse_inlay(text)
    assert says in str(e.value)


def test_a_phrase_may_give_several_lines():
    (pipe,) = parse_runs("pipe 0.4 through 3:4 9:4")
    assert (pipe.kind, pipe.width) == ("pipe", 0.4)
    assert pipe.points == [(3, 4), (9, 4)]
    assert len(parse_runs("root 0.5 through 9:8 9:3 x5 about 9:9")) == 5
    (groove,) = parse_runs("groove along circle 6 at 9:9")
    assert groove.points[0] == groove.points[-1]


@pytest.mark.parametrize("text, says", [
    ("rope through 1:1 2:2", "no run is called"),
    ("pipe 9 through 1:1 2:2", "0.1 to 8"),
])
def test_what_is_wrong_with_a_line(text, says):
    with pytest.raises(ValueError, match=says):
        parse_runs(text)


def test_every_line_can_be_drawn():
    assert set(RUN_KINDS) == set(RUNS)
    for kind in RUN_KINDS:
        level = level_of(Room("1", Rect(3, 3, 15, 12)))
        plain = len(ir_of(level).ops)
        level.runs = parse_runs(f"{kind} curved through 5:5 9:9 14:6")
        assert len(ir_of(level).ops) == plain + 1


# ── On the map ─────────────────────────────────────────────────


def test_an_inlay_is_painted_over_its_room_and_not_past_its_wall():
    level = level_of(Room("1", Rect(3, 3, 9, 9), CircleShape()))
    level.inlays = [Inlay("mosaic", box(0, 6, 20, 9))]
    ir = ir_of(level)
    (region,) = named(ir, "inlay.")
    xs = [v.x / 32 for v in region.outline.vertices]
    assert min(xs) >= 2.9 and max(xs) <= 12.1
    painted = [op.op.regionRef for op in ir.ops
               if getattr(op.op, "regionRef", None)]
    painted = [p.decode() if isinstance(p, bytes) else p for p in painted]
    assert painted.index("inlay.0.0") > painted.index("1")


def test_an_inlay_in_the_rock_is_not_drawn():
    level = level_of(Room("1", Rect(3, 3, 5, 5)))
    level.inlays = [Inlay("mosaic", box(12, 12, 15, 15))]
    assert not named(ir_of(level), "inlay.")


# ── In places of an author ─────────────────────────────────────

HALL = """
place: hall
inlays:
  - mosaic circle 3 at 4:3.5
  - {floor: brick, shape: [rect 7x5 at 4.5:3.5, cut rect 5x3 at 4.5:3.5]}
runs: [groove along circle 3 at 4:3.5]
plan: |
  #########
  #.......#
  #.......#
  #...1...#
  #.......#
  #.......#
  #########
"""


def test_a_plan_can_have_inlays_and_lines():
    level = compile_level(parse_place(HALL, "t.yaml")).level
    assert [i.floor for i in level.inlays] == ["mosaic", "brick"]
    # Moved with the plan into the margin
    x, y = level.inlays[0].polygon.centroid.coords[0]
    (run,) = level.runs
    assert min(p[0] for p in run.points) == pytest.approx(x - 1.5, abs=0.01)
    assert (x, y) == pytest.approx((7, 6.5), abs=0.01)


def test_what_is_wrong_says_where():
    with pytest.raises(PlaceError) as e:
        parse_place(HALL.replace("mosaic circle", "mosaic cricle"), "t.yaml")
    assert "t.yaml:4" in str(e.value) and "circle" in str(e.value)


# ── In ordinary rooms ──────────────────────────────────────────


@pytest.mark.parametrize("kind", MEDALLIONS)
def test_a_medallion_is_in_the_middle_of_its_room(kind):
    room = Room("1", Rect(3, 3, 11, 9), RectShape(), floor="ashlar")
    level = level_of(room)
    for seed in range(12):
        level.inlays, level.runs = [], []
        assert inlay_room(level, room, kind, seed)
        assert level.inlays
        for inlay in level.inlays:
            assert inlay.floor in FLOORS and inlay.floor != room.floor
            assert box(3, 3, 14, 12).covers(inlay.polygon)
            c = inlay.polygon.envelope.centroid
            assert (c.x, c.y) == pytest.approx((8.5, 7.5), abs=0.3)


def test_no_pattern_goes_over_a_pool():
    room = Room("1", Rect(3, 3, 11, 9), RectShape(), floor="ashlar")
    level = level_of(room)
    level.set_tile(8, 7, Tile(Terrain.WATER))
    for seed in range(12):
        level.inlays = []
        inlay_room(level, room, "shrine", seed)
        assert not any(i.polygon.intersects(box(8, 7, 9, 8))
                       for i in level.inlays)


def test_small_rooms_have_none():
    room = Room("1", Rect(3, 3, 4, 8), RectShape(), floor="ashlar")
    level = level_of(room)
    assert not inlay_room(level, room, next(iter(MEDALLIONS)), 1)
    assert not level.inlays


def test_a_medallion_keeps_inside_a_room_that_is_not_square():
    room = Room("1", Rect(3, 3, 11, 11), CircleShape(), floor="ashlar")
    level = level_of(room)
    for seed in range(12):
        level.inlays = []
        inlay_room(level, room, "temple", seed)
        for inlay in level.inlays:
            assert Point(8.5, 8.5).buffer(5.6).covers(inlay.polygon)


@pytest.mark.parametrize("module", [
    "nhc.dungeon.furnish", "nhc.dungeon.inlays", "nhc.rendering.surfaces",
    "nhc.dungeon.special_rooms", "nhc.authoring.place"])
def test_any_of_them_can_be_imported_first(module):
    subprocess.run([sys.executable, "-c", f"import {module}"], check=True)
