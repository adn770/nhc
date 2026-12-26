"""Building floors draw their partitions and their wooden boards."""

from __future__ import annotations

import io
import random

import nhc_render
from PIL import Image

from nhc.dungeon.model import Level, Rect, Room, Terrain, Tile
from nhc.rendering._ir_helpers import CELL, PADDING
from nhc.rendering.ir_emitter import build_floor_ir
from nhc.sites.mansion import assemble_mansion


def _image(level, **kw) -> Image.Image:
    png = nhc_render.ir_to_png(bytes(build_floor_ir(level, seed=3, **kw)))
    return Image.open(io.BytesIO(png)).convert("RGB")


def test_partitions_are_drawn():
    for seed in range(30):
        site = assemble_mansion("m", random.Random(seed))
        for building in site.buildings:
            level = building.ground
            if not level.interior_edges:
                continue
            drawn = _image(level, site=site)
            level.interior_edges = set()
            assert drawn.tobytes() != _image(level, site=site).tobytes()
            return
    raise AssertionError("no mansion with partitions in thirty seeds")


def test_a_wooden_floor_is_not_white():
    level = Level.create_empty("w", "w", 1, 8, 8)
    for x in range(1, 7):
        for y in range(1, 7):
            level.set_tile(x, y, Tile(Terrain.FLOOR))
    level.rooms = [Room(id="r", rect=Rect(1, 1, 6, 6))]
    level.building_id = "b"
    level.interior_floor = "wood"
    image = _image(level)
    r, g, b = image.getpixel(
        (PADDING + 4 * CELL + 11, PADDING + 4 * CELL + 13))
    assert r > b + 20, f"expected boards, got {(r, g, b)}"
