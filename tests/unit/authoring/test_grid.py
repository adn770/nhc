"""The grid over a plan: only where a party can walk."""
from __future__ import annotations

import io

import nhc_render
import pytest
from PIL import Image

from nhc.authoring.__main__ import main
from nhc.authoring.compile import compile_level
from nhc.authoring.draw import draw_level, walking_ground
from nhc.authoring.place import parse_place
from nhc.rendering._ir_helpers import CELL, PADDING

BLUE = "#4A86E8"
DUNGEON = """
place: p
plan: |
  .....   ~~~~~
  ..1..+#+..2..
  .....   .....
"""
DECK = """
place: nau
deck:
  hull: ellipse 24x14 at 13:8
  bulk: machinery
rooms:
  1: {name: Pont, shape: circle 6 at 8:8}
  2: {name: Sala, shape: circle 6 at 18:8}
"""


def _level(text: str):
    return compile_level(parse_place(text), "")


def _blue(svg: str) -> set[tuple[int, int]]:
    """The squares of the plan with blue in them."""
    image = Image.open(io.BytesIO(nhc_render.svg_to_png(svg))).convert("RGB")
    return {((x - PADDING) // CELL, (y - PADDING) // CELL)
            for x in range(image.width) for y in range(image.height)
            if (p := image.getpixel((x, y)))[2] - p[0] > 25}


def test_the_grid_lies_on_floors_and_passages_only():
    out = _level(DUNGEON)
    ground = walking_ground(out)
    floor = {(x, y) for x, y, t in out.level.iter_world()
             if t.terrain.name == "FLOOR"}
    water = {(x, y) for x, y, t in out.level.iter_world()
             if t.terrain.name == "WATER"}
    assert water and ground.area == pytest.approx(len(floor), rel=.02)
    drawn = _blue(draw_level(out, labels=False, ink=True, grid=BLUE).svg)
    assert drawn <= floor, "over the rock, the hatching or the water"
    assert len(drawn) > .9 * len(floor)


def test_the_grid_of_a_ship_stays_off_its_hull():
    out = _level(DECK)
    ground = walking_ground(out)
    rooms = [r.shape.polygon for r in out.level.rooms]
    assert ground.area < sum(r.area for r in rooms) * 1.05
    plain, lined = (draw_level(out, labels=False, ink=True, grid=g).svg
                    for g in ("", BLUE))
    assert not _blue(plain) and _blue(lined)


def test_it_takes_the_place_of_the_hand_drawn_one():
    """Two grids would be one too many."""
    out = _level(DUNGEON)
    plain, lined = (draw_level(out, labels=False, ink=True, grid=g).svg
                    for g in ("", BLUE))
    assert len(lined) < len(plain)
    assert lined.count('class="grid"') == 1 and "stroke-opacity" in lined


def test_the_command_line_asks_for_a_colour(tmp_path, capsys):
    (tmp_path / "p.yaml").write_text(DUNGEON, encoding="utf-8")
    out = tmp_path / "p.svg"
    assert main(["draw", str(tmp_path / "p.yaml"), "--grid", BLUE,
                 "-o", str(out)]) == 0
    assert BLUE in out.read_text(encoding="utf-8")
