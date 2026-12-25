"""Pools inside caverns are painted, up to the winding wall."""

from __future__ import annotations

import io

import nhc_render
from PIL import Image, ImageFilter

from nhc.dungeon.generators.cellular import CaveShape
from nhc.dungeon.model import Level, Rect, Room, Terrain, Tile
from nhc.rendering._ir_helpers import CELL, PADDING
from nhc.rendering.ir_emitter import build_floor_ir


def test_a_pool_in_a_cave_is_blue():
    level = Level.create_empty("c", "c", 1, 16, 14)
    tiles = {(x, y) for x in range(3, 13) for y in range(3, 11)}
    for x, y in tiles:
        level.set_tile(x, y, Tile(
            Terrain.WATER if 6 <= x <= 9 and 5 <= y <= 8 or x > 10
            else Terrain.FLOOR))
    level.rooms = [Room(id="1", rect=Rect(3, 3, 10, 8),
                        shape=CaveShape(tiles))]
    level.metadata.theme = "cave"
    image = Image.open(io.BytesIO(nhc_render.ir_to_png(
        bytes(build_floor_ir(level, seed=2))))).convert("RGB")

    def blue(x: float, y: float) -> bool:
        r, _, b = image.getpixel(
            (int(PADDING + x * CELL), int(PADDING + y * CELL)))
        return b > r + 30

    assert blue(8, 7.1) and not blue(4.6, 4.6)
    assert blue(12.3, 7.1), "up to the wall"
    assert not blue(14.5, 7.1), "and not beyond"


def _cave(terrain: Terrain) -> Image.Image:
    """A cave with nooks, all of one terrain."""
    level = Level.create_empty("c", "c", 1, 16, 14)
    tiles = {(x, y) for x in range(3, 13) for y in range(3, 11)
             if (x, y) not in {(3, 3), (7, 3), (8, 3), (12, 10), (3, 7)}}
    for square in tiles:
        level.set_tile(*square, Tile(terrain))
    level.rooms = [Room(id="1", rect=Rect(3, 3, 10, 8),
                        shape=CaveShape(tiles))]
    level.metadata.theme = "cave"
    level.metadata.litter = "stones"
    return Image.open(io.BytesIO(nhc_render.ir_to_png(
        bytes(build_floor_ir(level, seed=2))))).convert("RGB")


def test_water_fills_a_cave_to_its_wall_and_no_further():
    dry, wet = _cave(Terrain.FLOOR), _cave(Terrain.WATER)
    ground = dry.getpixel((PADDING + 6 * CELL + 9, PADDING + 6 * CELL + 9))
    floor = Image.new("L", dry.size)
    floor.putdata([255 * (p == ground) for p in dry.get_flattened_data()])
    # Rock is what has no floor within some pixels: not the lines on it.
    near = floor.filter(ImageFilter.MaxFilter(7)).get_flattened_data()
    now = list(wet.get_flattened_data())
    was = list(floor.get_flattened_data())
    left = sum(1 for f, p in zip(was, now) if f and p == ground)
    assert left < was.count(255) * 0.002, "no dry corners by the wall"
    # (the stones in the rock lie otherwise, but none is so blue)
    spilt = sum(1 for n, p in zip(near, now) if not n and p[2] > p[0] + 30)
    assert spilt < 50, "nor water upon the rock"
