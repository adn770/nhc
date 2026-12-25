"""What is left on the floors of random dungeons."""

from __future__ import annotations

import pytest

from nhc.dungeon.furnish import (
    AGED, COMMON_ROOMS, FURNISHINGS, WORN, furnish_level,
)
from nhc.dungeon.generator import GenerationParams
from nhc.dungeon.pipeline import generate_level
from nhc.dungeon.model import Level, LevelMetadata, Rect, Room, Terrain, Tile
from nhc.rendering.ir._fb.FloorIR import FloorIR
from nhc.rendering.ir_emitter import build_floor_ir
from nhc.rendering.surfaces import WEAR, usual_wear


def _level(theme: str, tags: list[str], many: int = 40) -> Level:
    level = Level.create_empty("t", "t", 1, 8 * many, 8)
    level.metadata = LevelMetadata(theme=theme)
    for n in range(many):
        rect = Rect(8 * n + 1, 1, 6, 6)
        level.rooms.append(Room(id=f"r{n}", rect=rect, tags=list(tags)))
        for x in range(rect.x, rect.x + 6):
            for y in range(1, 7):
                level.set_tile(x, y, Tile(Terrain.FLOOR))
    return level


def test_every_kind_and_mark_exists():
    assert set(WORN) <= set(FURNISHINGS)
    assert set(COMMON_ROOMS) <= set(AGED)
    for marks in (*WORN.values(), *AGED.values()):
        assert set(marks) <= set(WEAR)


@pytest.mark.parametrize("kind", ["prison", "lair", "garden"])
def test_the_use_of_a_room_shows_on_its_floor(kind):
    level = _level("dungeon", [kind])
    furnish_level(level, 5)
    worn = [r for r in level.rooms if r.wear is not None]
    assert 10 < len(worn) < 32
    for room in worn:
        *usual, mark = room.wear
        assert tuple(usual) == usual_wear(room)
        assert mark in WORN[kind]


def test_what_is_said_of_a_floor_stays():
    level = _level("dungeon", ["prison"], 20)
    for room in level.rooms:
        room.wear = ("blood",)
    furnish_level(level, 5)
    assert all(r.wear == ("blood",) for r in level.rooms)


def test_random_floors_are_worn_and_not_all():
    worn = rooms = 0
    for seed in range(6):
        level = generate_level(GenerationParams(seed=seed, depth=2))
        worn += sum(1 for r in level.rooms if r.wear is not None)
        rooms += len(level.rooms)
    assert 0.15 < worn / rooms < 0.7


def test_a_cave_shows_the_wear_of_its_rooms():
    level = generate_level(GenerationParams(seed=2, depth=10, theme="cave"))
    for room in level.rooms:
        room.wear = None
    bare = bytes(build_floor_ir(level, seed=2))
    level.rooms[0].wear = ("grid", "cracks", "puddles")
    fir = FloorIR.GetRootAs(build_floor_ir(level, seed=2), 0)
    before = FloorIR.GetRootAs(bare, 0)
    assert fir.OpsLength() == before.OpsLength() + 1
