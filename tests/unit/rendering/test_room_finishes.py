"""Rooms that say what their floor, walls and wear are."""

from __future__ import annotations

import io

import nhc_render
import pytest
from PIL import Image

from nhc.dungeon.model import (
    Level, PolygonShape, Rect, Room, SurfaceType, Terrain, Tile,
)
from nhc.rendering._ir_helpers import CELL, PADDING
from nhc.rendering.ir_emitter import build_floor_ir
from nhc.rendering.surfaces import FLOORS, WALLS, WEAR


def _two_rooms() -> Level:
    level = Level.create_empty("t", "t", 1, 18, 10)
    level.rooms = [Room(id="1", rect=Rect(2, 2, 6, 6)),
                   Room(id="2", rect=Rect(10, 2, 6, 6))]
    for room in level.rooms:
        for x, y in room.floor_tiles():
            level.set_tile(x, y, Tile(Terrain.FLOOR))
    return level


def _image(level: Level, seed: int = 5, **kw) -> Image.Image:
    png = nhc_render.ir_to_png(
        bytes(build_floor_ir(level, seed=seed)), **kw)
    return Image.open(io.BytesIO(png)).convert("RGB")


def _room(image: Image.Image, room: Room) -> bytes:
    r = room.rect
    return image.crop((
        PADDING + r.x * CELL + 6, PADDING + r.y * CELL + 6,
        PADDING + r.x2 * CELL - 6, PADDING + r.y2 * CELL - 6,
    )).tobytes()


@pytest.mark.parametrize("floor", [f for f in FLOORS if f != "plain"])
def test_a_floor_belongs_to_its_room(floor):
    level = _two_rooms()
    level.rooms[0].floor = "plain"
    before = _image(level)
    level.rooms[0].floor = floor
    after = _image(level)
    first, second = level.rooms
    assert _room(after, first) != _room(before, first)
    assert _room(after, second) == _room(before, second)


@pytest.mark.parametrize("wear", [
    w for w in WEAR if w not in ("ripples", "lava-cracks")])
def test_wear_belongs_to_its_room(wear):
    """What a room is said to have is there to see, whatever the seed."""
    for seed in range(3):
        level = _two_rooms()
        level.rooms[0].wear = ()
        clean = _image(level, seed)
        level.rooms[0].wear = (wear,)
        worn = _image(level, seed)
        first, second = level.rooms
        assert _room(worn, first) != _room(clean, first)
        assert _room(worn, second) == _room(clean, second)


def test_a_floor_without_wear_is_bare():
    level = _two_rooms()
    level.rooms[0].wear = ()
    for room in level.rooms:
        room.tags = []
    level.metadata.theme = "dungeon"
    pixels = _room(_image(level), level.rooms[0])
    white = pixels.count(b"\xff") / len(pixels)
    assert white > 0.97, "only the scattered stones remain"


@pytest.mark.parametrize("walls", [w for w in WALLS if w != "plain"])
def test_walls_belong_to_their_room(walls):
    level = _two_rooms()
    plain = _image(level)
    level.rooms[0].walls = walls
    assert _image(level).tobytes() != plain.tobytes()


def test_every_wear_has_its_own_bit():
    assert len(set(WEAR.values())) == len(WEAR) == 18


def test_an_irregular_room_has_straight_walls():
    tiles = {(x, y) for x in range(2, 10) for y in range(2, 5)}
    tiles |= {(x, y) for x in range(5, 8) for y in range(5, 9)}
    level = Level.create_empty("t", "t", 1, 14, 12)
    for x, y in tiles:
        level.set_tile(x, y, Tile(Terrain.FLOOR))
    level.set_tile(8, 7, Tile(
        Terrain.FLOOR, surface_type=SurfaceType.CORRIDOR))
    level.rooms = [Room(id="1", rect=Rect(2, 2, 8, 7),
                        shape=PolygonShape(tiles))]
    assert level.rooms[0].floor_tiles() == tiles
    image = _image(level, doors=True)

    def at(x: float, y: float) -> int:
        return sum(image.getpixel(
            (int(PADDING + x * CELL), int(PADDING + y * CELL))))

    assert at(6, 2) < 600 and at(5, 6.5) < 600, "its walls"
    assert at(8, 6.5) < 600 and at(8, 7.5) > 740, "and its opening"


@pytest.mark.parametrize("wear", ["footprints", "stains", "sand"])
def test_nothing_lies_upon_the_water(wear):
    def pool(marks):
        level = _two_rooms()
        room = level.rooms[0]
        room.wear = marks
        wet = [(x, y) for x, y in room.floor_tiles()
               if x < room.rect.x + room.rect.width // 2]
        for square in wet:
            level.set_tile(*square, Tile(Terrain.WATER))
        return level, _image(level), room

    level, clean, room = pool(())
    _, worn, _ = pool((wear,))
    assert _room(worn, room) != _room(clean, room)
    left = Room(id="wet", rect=Rect(
        room.rect.x, room.rect.y, room.rect.width // 2 - 1,
        room.rect.height))
    assert _room(worn, left) == _room(clean, left)
