"""Draw the special rooms of dungeons on one sheet.

Every row is a kind of room and every column a floor it was put in::

    .venv/bin/python scripts/room_sheet.py
    .venv/bin/python scripts/room_sheet.py rotunda spiral --many 4

The rooms are the ones the game would build, with their doors, bridges
and things.
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import nhc_render
from PIL import Image, ImageDraw

from nhc.dungeon.generator import GenerationParams
from nhc.dungeon.generators import _special
from nhc.dungeon.pipeline import generate_level
from nhc.dungeon.special_rooms import SPECIAL_ROOMS
from nhc.rendering.ir_emitter import build_floor_ir

# A square of the floor in pixels, and the squares shown of it.
CELL, SHOWN = 32, 23
TRIES = 40


def draw(level, room) -> Image.Image:
    """A floor about one of its rooms."""
    ir = bytes(build_floor_ir(level, seed=3, reveal_secrets=True))
    floor = Image.open(io.BytesIO(
        nhc_render.ir_to_png(ir, 1.0, doors=True))).convert("RGB")
    b, half = room.rect, SHOWN * CELL // 2
    x = int((b.x + b.width / 2 + 1) * CELL)
    y = int((b.y + b.height / 2 + 1) * CELL)
    # On paper: a room may lie near the edge of its floor.
    out = Image.new("RGB", (2 * half, 2 * half), floor.getpixel((0, 0)))
    out.paste(floor, (half - x, half - y))
    return out


def rooms(name: str, many: int) -> list[Image.Image]:
    """The first floors that have room for one of a kind."""
    out: list[Image.Image] = []
    with mock.patch.object(_special, "kinds_for", lambda *_: {name: 1.0}):
        for seed in range(1, TRIES):
            level = generate_level(GenerationParams(
                width=120, height=40, depth=6, seed=seed, shape_variety=0.4,
                special_rooms=1.0))
            room = next((r for r in level.rooms if name in r.tags), None)
            if room is not None:
                out.append(draw(level, room))
            if len(out) == many:
                break
    return out


def sheet(names: list[str], many: int, side: int = 460) -> Image.Image:
    for name in names:
        if name not in SPECIAL_ROOMS:
            raise ValueError(f"unknown room {name!r}; expected one of "
                             f"{', '.join(sorted(SPECIAL_ROOMS))}")
    out = Image.new(
        "RGB", (many * (side + 6), len(names) * (side + 18)), "white")
    pen = ImageDraw.Draw(out)
    for row, name in enumerate(names):
        top = row * (side + 18)
        pen.text((2, top), name, fill="black")
        for column, picture in enumerate(rooms(name, many)):
            out.paste(picture.resize((side, side)),
                      (column * (side + 6), top + 12))
    return out


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="room_sheet", description=__doc__.split("\n")[0])
    parser.add_argument("names", nargs="*", help="default all of them")
    parser.add_argument("--many", type=int, default=3)
    parser.add_argument("--side", type=int, default=460)
    parser.add_argument("-o", "--output", default="debug/sheets/rooms.png")
    args = parser.parse_args(argv)
    try:
        out = sheet(args.names or list(SPECIAL_ROOMS), args.many, args.side)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.save(path)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
