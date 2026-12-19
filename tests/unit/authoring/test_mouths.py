"""Caves that open to the outside."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from nhc.authoring import PlaceError, compile_level, parse_place
from nhc.authoring.draw import draw_level, to_png
from nhc.authoring.freeze import freeze

CAVE = """
place: cova
walls: cave
plan: |
   .@@.
   ....
  ..1...
  ......@
   ....
"""


def build(text: str):
    return compile_level(parse_place(text, "t.yaml"))


def _drawn(compiled) -> Image.Image:
    return Image.open(io.BytesIO(to_png(
        draw_level(compiled, labels=False, ink=True)))).convert("L")


def test_a_mouth_opens_away_from_the_cave():
    out = build(CAVE)
    assert sorted(side for _, _, side in out.level.mouths) == [
        "east", "north", "north"]
    assert "" in out.exits["1"], "it leads out"


def test_the_wall_is_open_at_a_mouth():
    opened = build(CAVE)
    closed = build(CAVE.replace("@", "."))
    with_, without = _drawn(opened), _drawn(closed)
    assert with_.size == without.size
    x, y, _ = next(m for m in opened.level.mouths if m[2] == "north")
    # A strip across the wall line, two squares wide.
    strip = ((x + 1.5) * 32, (y + 1 - 0.8) * 32,
             (x + 2.5) * 32, (y + 1 + 0.6) * 32)

    def ink(image):
        return sum(v < 90 for v in image.crop(
            tuple(map(int, strip))).getdata())
    assert ink(without) > 100 and ink(with_) < 15


def test_freezing_keeps_the_mouths():
    level = build(CAVE).level
    again = build(freeze(level, "x", 1)).level
    assert sorted(again.mouths) == sorted(level.mouths)


@pytest.mark.parametrize("plan, says", [
    ('"1..@"', "walls: cave"),
    ("|\n  1...\n  .@@.\n  .@..\n  ....", None),
])
def test_mouths_that_cannot_be(plan, says):
    walls = "" if says else "walls: cave\n"
    with pytest.raises(PlaceError) as e:
        build(f"place: t\n{walls}plan: {plan}")
    assert (says or "in a line at the edge") in str(e.value)
