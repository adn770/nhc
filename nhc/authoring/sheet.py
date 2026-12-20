"""The visual index: everything that can be asked for, beside its name.

Drawn by the same painter as any map, so it cannot go out of date.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

import nhc_render
from shapely.geometry import Polygon

from nhc.dungeon.model import (
    Decor, Level, Rect, Room, Run, StairLook, Terrain, Tile, VectorShape,
)
from nhc.rendering._ir_helpers import CELL, PADDING
from nhc.rendering._outline_helpers import DOOR_STYLES
from nhc.rendering.emit.fixture import STAIR_STYLES
from nhc.rendering.ir_emitter import build_floor_ir
from nhc.rendering.surfaces import FLOORS, GROUNDS, RUNS, WALLS
from nhc.rendering.things import GROUPS, THINGS

COLUMNS = 10
STEP_X, STEP_Y = 4, 3       # squares from one sample to the next
TERRAINS = {"water": Terrain.WATER, "lava": Terrain.LAVA,
            "chasm": Terrain.CHASM}

_Text = tuple[float, float, str, str]       # x, y in squares; text; class


def draw_sheet(lang: str = "ca", ink: bool = False) -> str:
    """The index as an SVG."""
    samples: list[tuple[str, list[tuple[str, str]]]] = [
        (title, [(t, THINGS[t].names[lang]) for t in things])
        for title, things in GROUPS.items()]
    samples.append(("Stairs, up and down", [(s, "") for s in STAIR_STYLES]))
    samples.append(("Ground", [
        (t, "") for t in TERRAINS] + [
        (g, names[0 if lang == "ca" else 1] if lang != "en" else "")
        for g, names in GROUNDS.items()]))
    samples.append(("Floors", [
        (f, "") for f in FLOORS if f not in GROUNDS]))
    samples.append(("Walls", [(w, "") for w in WALLS]))
    samples.append(("Doors", [
        (d, "") for d in (*DOOR_STYLES, "secret", "open")]))
    samples.append(("What runs along a line", [(r, "") for r in RUNS]))

    texts: list[_Text] = []
    put: list[tuple[str, str, int, int]] = []
    y = 1
    for title, names in samples:
        texts.append((1.0, y + 0.7, title, "title"))
        y += 2
        for i, (name, other) in enumerate(names):
            if i and i % COLUMNS == 0:
                y += STEP_Y + tall - 1
            if i % COLUMNS == 0:
                # What is bigger than a square makes its row taller.
                tall = 3 if any(
                    _is_big(title, n)
                    for n, _ in names[i:i + COLUMNS]) else 1
            at = (1 + (i % COLUMNS) * STEP_X, y + (tall - 1) // 2)
            put.append((title, name, *at))
            at = (at[0], y + (tall - 1) * 1.15)
            texts.append((at[0] + 1.5, at[1] + 1.4, name, "name"))
            if other:
                texts.append((at[0] + 1.5, at[1] + 1.8, other, "other"))
        y += STEP_Y + tall - 1

    level = Level.create_empty("index", "", 0, COLUMNS * STEP_X + 2, y)
    level.metadata.litter = "none"
    level.metadata.prerevealed = True       # no hatching round the samples
    for title, name, x, top in put:
        _sample(level, title, name, x, top)
    svg = nhc_render.ir_to_svg(
        bytes(build_floor_ir(level, seed=1, reveal_secrets=True)),
        doors=True, ink=ink)
    return svg.replace("</svg>", _writing(texts) + "</svg>")


def _is_big(title: str, name: str) -> bool:
    return title in GROUPS and (
        THINGS[name].span > 1 or THINGS[name].spills)


def _sample(level: Level, title: str, name: str, x: int, y: int) -> None:
    """One sample, on a floor of its own three squares wide."""
    tall = 3 if _is_big(title, name) else 1
    top = y - (tall - 1) // 2
    # (a ladder is a thing and a kind of stairs)
    room = Room(id=f"{title}:{name}", rect=Rect(x, top, 3, tall), wear=())
    if title == "Walls":
        room.walls = name
    elif title == "Doors":
        # Two squares of floor with the door between them.
        left = [(x, top), (x + 1.5, top), (x + 1.5, top + 1), (x, top + 1)]
        gap = (x + 1.5, top, x + 1.5, top + 1,
               "" if name == "open" else name)
        room.rect = Rect(x, top, 2, 1)
        room.shape = VectorShape({(x, top)}, Polygon(left), [gap])
        level.rooms.append(Room(
            id=f"{title}:{name}:2", rect=Rect(x + 2, top, 1, 1), wear=(),
            shape=VectorShape({(x + 2, top)}, Polygon(
                [(u + 1.5, v) for u, v in left]))))
    elif title.startswith("What runs"):
        level.runs.append(Run(name, [(x, top + 0.5), (x + 3, top + 0.5)]))
    if title == "Floors" or title == "Ground" and name in GROUNDS:
        room.floor = name
    ground = (TERRAINS.get(name, Terrain.FLOOR) if title == "Ground"
              else Terrain.FLOOR)
    for i in range(3):
        for j in range(tall):
            level.set_tile(x + i, top + j, Tile(ground))
    level.rooms.append(room)
    if name in THINGS and title in GROUPS:
        thing = THINGS[name]
        level.decor.append(Decor(
            name, x + 1, y, long=3 if thing.grows else 1))
    elif title.startswith("Stairs"):
        for at, feature in ((x, "stairs_up"), (x + 2, "stairs_down")):
            level.tile_at(at, y).feature = feature
            level.stair_looks[at, y] = StairLook(style=name, going="east")


def _writing(texts: list[_Text]) -> str:
    sizes = {"title": 20, "name": 11, "other": 10}
    out = ['<g font-family="Helvetica, Arial, sans-serif">']
    for x, y, text, kind in texts:
        look = {
            "title": 'font-weight="bold"',
            "name": 'text-anchor="middle" font-weight="bold"',
            "other": 'text-anchor="middle" fill="#555555"'}[kind]
        out.append(
            f'<text x="{x * CELL + PADDING:g}" y="{y * CELL + PADDING:g}" '
            f'font-size="{sizes[kind]}" {look}>{escape(text)}</text>')
    out.append("</g>")
    return "".join(out)
