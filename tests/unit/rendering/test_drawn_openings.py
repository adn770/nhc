"""Doors and openings drawn on the walls, on request.

The browser paints its own door layer over the floor, so a plain
render leaves the walls closed. ``doors=True`` is for maps that leave
the game: each cut of a wall is opened, and a door is drawn on the
wall's line, whatever square the door tile occupies.
"""

from __future__ import annotations

import io

import nhc_render
import pytest
from PIL import Image

from nhc.dungeon.generators._doors import _compute_door_sides
from nhc.dungeon.model import (
    Level, Rect, Room, SurfaceType, Terrain, Tile, shape_from_type,
)
from nhc.rendering._ir_helpers import CELL, PADDING
from nhc.rendering._outline_helpers import DOOR_STYLES
from nhc.rendering.ir_emitter import build_floor_ir

# The room spans x 2..8 and the passage leaves it at y = 5, so the wall
# between them runs along x = 9.
_WALL = (PADDING + 9 * CELL, PADDING + 5 * CELL + CELL // 2)


def _level(feature: str | None, shape: str = "rect") -> Level:
    level = Level.create_empty("t", "t", 1, 16, 11)
    room = Room(id="r1", rect=Rect(2, 2, 7, 7),
                shape=shape_from_type(shape))
    level.rooms = [room]
    for x, y in room.floor_tiles():
        level.set_tile(x, y, Tile(Terrain.FLOOR))
    for x in range(9, 14):
        level.set_tile(x, 5, Tile(
            Terrain.FLOOR, surface_type=SurfaceType.CORRIDOR))
    level.tile_at(9, 5).feature = feature
    _compute_door_sides(level)
    return level


def _image(level: Level, *, doors: bool, **emit) -> Image.Image:
    ir = bytes(build_floor_ir(level, seed=4, **emit))
    png = nhc_render.ir_to_png(ir, doors=doors)
    return Image.open(io.BytesIO(png)).convert("RGB")


def _changed(a: Image.Image, b: Image.Image) -> set[tuple[int, int]]:
    pa, pb = a.load(), b.load()
    return {(x, y) for x in range(a.width) for y in range(a.height)
            if pa[x, y] != pb[x, y]}


def test_doors_are_not_drawn_unless_asked():
    level = _level("door_closed")
    ir = bytes(build_floor_ir(level, seed=4))
    assert nhc_render.ir_to_png(ir) == nhc_render.ir_to_png(
        ir, doors=False)
    assert nhc_render.ir_to_svg(ir) == nhc_render.ir_to_svg(
        ir, doors=False)
    assert nhc_render.ir_to_svg(ir) != nhc_render.ir_to_svg(
        ir, doors=True)


@pytest.mark.parametrize("shape", ["rect", "octagon", "circle"])
def test_a_door_is_drawn_on_the_wall_line(shape):
    level = _level("door_closed", shape)
    diff = _changed(_image(level, doors=False),
                    _image(level, doors=True))
    assert diff
    xs = [x for x, _ in diff]
    ys = [y for _, y in diff]
    assert abs((min(xs) + max(xs)) / 2 - _WALL[0]) <= 1.5
    assert max(xs) - min(xs) < CELL / 2, "the door fills the passage"
    assert PADDING + 5 * CELL - 4 <= min(ys)
    assert max(ys) <= PADDING + 6 * CELL + 4


def test_an_opening_without_a_door_is_open():
    level = _level(None)
    closed = _image(level, doors=False).getpixel(_WALL)
    opened = _image(level, doors=True).getpixel(_WALL)
    assert sum(closed) < 600 and opened == (255, 255, 255)


def _door_pixels(level: Level) -> bytes:
    x, y = _WALL
    image = _image(level, doors=True, reveal_secrets=True)
    return image.crop((x - 14, y - 18, x + 14, y + 18)).tobytes()


def test_each_style_of_door_looks_different():
    seen = {}
    for style in DOOR_STYLES:
        level = _level("door_closed")
        level.tile_at(9, 5).door_style = style
        crop = _door_pixels(level)
        assert crop not in seen, (style, seen.get(crop))
        seen[crop] = style
    assert _door_pixels(_level("door_secret")) not in seen


def test_the_state_of_a_door_shows_only_when_it_is_open():
    closed = _door_pixels(_level("door_closed"))
    assert _door_pixels(_level("door_locked")) == closed
    assert _door_pixels(_level("door_open")) != closed


def test_secret_doors_stay_hidden_unless_revealed():
    hidden = _image(_level("door_secret"), doors=True)
    shown = _image(_level("door_secret"), doors=True,
                   reveal_secrets=True)
    assert sum(hidden.getpixel(_WALL)) < 600, "a wall, for players"
    assert _changed(hidden, shown)


def test_a_door_between_two_rooms_hangs_on_one_wall():
    level = Level.create_empty("t", "t", 1, 16, 9)
    level.rooms = [Room(id="1", rect=Rect(2, 2, 5, 5)),
                   Room(id="2", rect=Rect(8, 2, 5, 5))]
    for room in level.rooms:
        for x, y in room.floor_tiles():
            level.set_tile(x, y, Tile(Terrain.FLOOR))
    level.set_tile(7, 4, Tile(
        Terrain.FLOOR, surface_type=SurfaceType.CORRIDOR,
        feature="door_closed", door_side="west"))
    image = _image(level, doors=True)
    y = PADDING + 4 * CELL + CELL // 2
    assert image.getpixel((PADDING + 7 * CELL, y)) != (255, 255, 255)
    assert image.getpixel((PADDING + 8 * CELL, y)) == (255, 255, 255)
