"""Stairs lead out of the room: into the wall, not back to the floor."""

from __future__ import annotations

import io

import nhc_render
import pytest
from PIL import Image

from nhc.dungeon.model import Level, Rect, Room, StairLook, Terrain, Tile
from nhc.rendering._ir_helpers import CELL, PADDING
from nhc.rendering.emit.fixture import stair_heading
from nhc.rendering.ir_emitter import build_floor_ir

# Where the stairs stand in a 7x7 room, by the way they go.
AT = {"east": (7, 4), "west": (1, 4), "north": (4, 1), "south": (4, 7)}


def _room(at, feature="stairs_down") -> Level:
    level = Level.create_empty("t", "t", 1, 9, 9)
    for x in range(1, 8):
        for y in range(1, 8):
            level.set_tile(x, y, Tile(Terrain.FLOOR))
    level.rooms = [Room(id="r", rect=Rect(1, 1, 7, 7))]
    level.tile_at(*at).feature = feature
    return level


def _ink(level: Level, at) -> Image.Image:
    png = nhc_render.ir_to_png(bytes(build_floor_ir(level, seed=5)))
    x, y = (c * CELL + PADDING for c in at)
    return Image.open(io.BytesIO(png)).convert("L").crop(
        (x + 1, y + 1, x + CELL - 1, y + CELL - 1))


def _wide_end(level: Level, at) -> str:
    """The side of the square where the steps are widest."""
    image = _ink(level, at).point(lambda v: 255 if v < 110 else 0)
    n = image.width
    third = n // 3
    ends = {
        "west": (0, 0, third, n), "east": (n - third, 0, n, n),
        "north": (0, 0, n, third), "south": (0, n - third, n, n)}

    def spread(side):
        box = image.crop(ends[side]).getbbox()
        if box is None:
            return 0
        return (box[3] - box[1] if side in ("west", "east")
                else box[2] - box[0])
    axis = (("west", "east") if at[1] == 4 else ("north", "south"))
    return max(axis, key=spread)


OPPOSITE = {"north": "south", "south": "north",
            "west": "east", "east": "west"}


@pytest.mark.parametrize("side", AT)
def test_stairs_go_into_the_wall_they_stand_at(side):
    level = _room(AT[side])
    assert stair_heading(level, *AT[side]) == side
    # Wide is high: stairs down start wide, at the room.
    assert _wide_end(level, AT[side]) == OPPOSITE[side]
    up = _room(AT[side], "stairs_up")
    assert _wide_end(up, AT[side]) == side


def test_stairs_at_the_end_of_a_passage_go_on():
    level = Level.create_empty("t", "t", 1, 9, 9)
    for y in range(2, 7):
        level.set_tile(4, y, Tile(Terrain.FLOOR))
    level.tile_at(4, 6).feature = "stairs_down"
    assert stair_heading(level, 4, 6) == "south"


def test_a_partition_is_a_wall_too():
    level = _room((4, 4))
    level.interior_edges = {(4, 4, "north")}
    assert stair_heading(level, 4, 4) == "north"


def test_what_the_author_says_goes_first():
    level = _room(AT["west"])
    level.stair_looks[AT["west"]] = StairLook(going="north")
    assert stair_heading(level, *AT["west"]) == "north"


def test_every_kind_of_stairs_has_a_look_for_each_way():
    seen = {}
    for style in ("straight", "spiral", "ladder", "trapdoor", "shaft"):
        for feature in ("stairs_up", "stairs_down"):
            level = _room((4, 4), feature)
            level.stair_looks[4, 4] = StairLook(style=style)
            seen[style, feature] = _ink(level, (4, 4)).tobytes()
    blank = _room((4, 4))
    blank.tile_at(4, 4).feature = None
    assert _ink(blank, (4, 4)).tobytes() not in seen.values()
    # (a ladder looks the same from both ends, and is what hangs
    # under a trapdoor)
    assert len(set(seen.values())) == 8


def test_big_stairs_cover_more_squares():
    level = _room((4, 4))
    level.stair_looks[4, 4] = StairLook(style="spiral", size=2)
    small = _room((4, 4))
    small.stair_looks[4, 4] = StairLook(style="spiral")
    assert _ink(level, (3, 4)).tobytes() != _ink(small, (3, 4)).tobytes()


def test_a_spiral_turns_the_same_way_on_both_floors():
    """Down is up in a mirror: the same stair, entered from its top."""
    def ink(feature):
        level = _room((4, 4), feature)
        level.stair_looks[4, 4] = StairLook(style="spiral", going="east")
        image = _ink(level, (4, 4)).point(lambda v: 255 if v < 110 else 0)
        n = image.width // 2
        return [sum(image.crop(box).getdata()) // 255 for box in (
            (0, 0, 2 * n, n), (0, n, 2 * n, 2 * n))]
    above, below = ink("stairs_up")
    assert below > above, "clockwise from the west, and growing"
    above, below = ink("stairs_down")
    assert above != below and below > above
