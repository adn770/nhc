"""Pools inside caverns are painted, up to the winding wall."""

from __future__ import annotations

import io

import nhc_render
from PIL import Image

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
