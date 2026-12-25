"""The rooms of a house have floors that suit what they are for."""

from __future__ import annotations

import random

import pytest
from shapely.geometry import Polygon

from nhc.rendering.ir._fb.FloorIR import FloorIR, FloorIRT
from nhc.rendering.ir._fb.Op import Op
from nhc.rendering.ir_emitter import build_floor_ir
from nhc.rendering.surfaces import FLOORS
from nhc.sites._interiors import (
    _PAVED, GROUND_FLOORS, INTERIORS, UPPER_FLOORS,
)
from nhc.sites._site import assemble_site
from nhc.sites.town import assemble_town

WOODS = {"oak", "pine", "walnut", "weathered-wood", "parquet",
         "herringbone"}


def test_every_kind_of_room_has_a_floor():
    kinds = {k for floors in INTERIORS.values() for f in floors for k in f}
    assert kinds <= set(GROUND_FLOORS)
    for table in (GROUND_FLOORS, UPPER_FLOORS):
        assert {f for row in table.values() for f in row} <= set(FLOORS)


def _houses():
    for seed in range(4):
        yield from assemble_town(
            f"t{seed}", random.Random(seed), size_class="city").buildings


def test_no_room_of_a_stone_house_is_bare():
    seen = set()
    for b in _houses():
        for floor in b.floors:
            if floor.interior_floor != "stone":
                continue
            for room in floor.rooms:
                paved = {floor.tile_at(*s).surface_type
                         for s in room.floor_tiles()} & _PAVED
                assert room.floor or paved, (floor.id, room.id)
                assert not (room.floor and paved), "one over the other"
                seen.add(room.floor)
    assert len(seen) >= 8


def test_upstairs_one_walks_on_boards():
    stone = {"ashlar", "brick"}     # under the retorts of a laboratory
    for b in _houses():
        for floor in b.floors[1:]:
            for room in floor.rooms:
                assert room.floor in WOODS | stone | {""}


@pytest.mark.parametrize("kind", ["keep", "mansion", "tower", "temple"])
def test_other_houses_have_them_too(kind):
    site = assemble_site(kind, "s1", random.Random(1))
    for b in site.buildings:
        for room in b.ground.rooms:
            assert room.floor or any(
                b.ground.tile_at(*s).surface_type in _PAVED
                for s in room.floor_tiles())


def test_the_boards_of_a_house_lie_under_its_other_floors():
    found = 0
    for b in _houses():
        level = b.ground
        rooms = {r.id for r in level.rooms if r.floor}
        if level.interior_floor != "wood" or not rooms:
            continue
        found += 1
        ir = FloorIRT.InitFromObj(FloorIR.GetRootAs(
            bytes(build_floor_ir(level, seed=1)), 0))
        painted = [o.op.regionRef.decode() for o in ir.ops
                   if o.opType == Op.PaintOp]
        assert set(painted[painted.index("dungeon"):]) >= rooms
        if found == 6:
            break
    assert found


def test_the_floor_of_a_round_house_ends_at_its_walls():
    found = 0
    for seed in range(30):
        site = assemble_site("tower", f"t{seed}", random.Random(seed))
        (tower,) = site.buildings
        if tower.base_shape.type_name not in ("circle", "octagon"):
            continue
        found += 1
        r = tower.base_rect
        ir = FloorIRT.InitFromObj(FloorIR.GetRootAs(
            bytes(build_floor_ir(tower.ground, seed=1, site=site)), 0))
        ids = {room.id for room in tower.ground.rooms if room.floor}
        area = 0.0
        for region in ir.regions:
            if region.id.decode() in ids:
                area += Polygon([(v.x, v.y)
                                 for v in region.outline.vertices]).area
        assert area < r.width * r.height * 1024 * 0.9
    assert found


def test_they_are_the_same_each_time():
    def floors():
        return [r.floor for b in assemble_town(
            "t", random.Random(2)).buildings
            for f in b.floors for r in f.rooms]
    assert floors() == floors()
