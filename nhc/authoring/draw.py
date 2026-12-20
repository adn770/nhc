"""A level as a map for a book.

The painter is the game's own; this adds what paper needs: doors on the
walls, the referee's secrets or their absence, and the room numbers.
"""

from __future__ import annotations

import copy
import io
from dataclasses import dataclass
from xml.sax.saxutils import escape

import nhc_render

from nhc.authoring.compile import CompiledLevel, Label
from nhc.authoring.plan import DOWN, UP, neighbours
from nhc.dungeon.model import Level, Terrain, Tile, edge_between
from nhc.dungeon.placing import SIDES
from nhc.rendering._ir_helpers import CELL, PADDING
from nhc.rendering.ir_emitter import build_floor_ir

AUDIENCES = ("dm", "players")
LABEL_SIZE = 17.0       # px at scale 1, a little over half a square


@dataclass
class Drawing:
    """An SVG, and where its labels go, in its own units."""

    svg: str
    width: float
    height: float
    square: float
    labels: list[Label]


def draw_level(
    compiled: CompiledLevel, *, audience: str = "dm", seed: int | None = None,
    labels: bool = True, scale: float = 1.0, ink: bool = False,
) -> Drawing:
    """Draw a level for the referee or for the players.

    ``ink`` prints it in black and white. With ``labels=False`` the numbers are left to the caller, who finds
    them in ``Drawing.labels`` and can set them in the book's type.
    """
    if audience not in AUDIENCES:
        raise ValueError(f"audience is one of {', '.join(AUDIENCES)}")
    referee = audience == "dm"
    level = compiled.level if referee else _what_players_see(compiled)
    site = None
    if compiled.spec.outdoors is not None:
        site = copy.copy(compiled.site)
        site.surface = level
    ir = bytes(build_floor_ir(
        level, seed=seed if seed is not None else len(level.rooms),
        reveal_secrets=referee, site=site))
    svg = nhc_render.ir_to_svg(ir, scale, doors=True, ink=ink)
    spots = [
        Label(l.text, (l.x * CELL + PADDING) * scale,
              (l.y * CELL + PADDING) * scale, l.name)
        for l in compiled.labels] if referee else []
    if labels and spots:
        svg = svg.replace(
            "</svg>", _label_layer(spots, scale) + "</svg>")
    return Drawing(
        svg, (level.width * CELL + 2 * PADDING) * scale,
        (level.height * CELL + 2 * PADDING) * scale, CELL * scale, spots)


def _what_players_see(compiled: CompiledLevel) -> Level:
    """The level without its secrets, as a copy.

    Hidden things go, and so does whatever lies behind a secret door:
    a passage to nowhere would tell as much as the door. What a party
    can walk to starts at the stairs up, or else at the first room.
    """
    level = copy.copy(compiled.level)
    unseen = {id(d) for d in compiled.hidden}
    if compiled.spec.outdoors is not None:
        level.decor = [d for d in level.decor if id(d) not in unseen]
        return level
    ways_in = compiled.stairs.get(UP) or compiled.stairs.get(DOWN) or [
        min(r.floor_tiles(), key=lambda s: (s[1], s[0]))
        for r in level.rooms[:1]]
    # Inside a building the walls are edges, open where a door shows.
    def walled(a, b) -> bool:
        if edge_between(a, b) not in level.interior_edges:
            return False
        for s, t in ((a, b), (b, a)):
            tile = level.tile_at(*s)
            side = SIDES.get(tile.door_side or "")
            if side and "door" in (tile.feature or "") and (
                    tile.feature != "door_secret") and (
                    s[0] + side[0], s[1] + side[1]) == t:
                return False
        return True

    seen = set(ways_in)
    todo = list(ways_in)
    while todo:
        x, y = todo.pop()
        for near in neighbours((x, y)):
            tile = level.tile_at(*near)
            if (near in seen or tile is None
                    or tile.terrain in (Terrain.VOID, Terrain.WALL)
                    or tile.feature == "door_secret" and not (
                        tile.door_side and level.interior_edges)
                    or walled((x, y), near)):
                continue
            seen.add(near)
            todo.append(near)
    level._tiles = [
        [tile if (x, y) in seen or tile.terrain is Terrain.WALL
         else Tile.empty() for x, tile in enumerate(row)]
        for y, row in enumerate(compiled.level._tiles)]
    level.rooms = [r for r in level.rooms if r.floor_tiles() & seen]
    level.decor = [d for d in level.decor
                   if id(d) not in unseen and (d.x, d.y) in seen]
    return level


def _label_layer(labels: list[Label], scale: float) -> str:
    size = LABEL_SIZE * scale
    out = ['<g class="labels" text-anchor="middle" font-weight="bold" '
           f'font-family="Oswald, sans-serif" font-size="{size:g}">']
    for l in labels:
        half = size * (0.32 + 0.28 * len(l.text))
        out.append(
            f'<ellipse cx="{l.x:g}" cy="{l.y:g}" rx="{half:g}" '
            f'ry="{size * 0.62:g}" fill="#FFFFFF" fill-opacity="0.88"/>'
            f'<text x="{l.x:g}" y="{l.y + size * 0.36:g}">'
            f"{escape(l.text)}</text>")
    out.append("</g>")
    return "".join(out)


def to_png(drawing: Drawing) -> bytes:
    """Rasterise a drawing made with ``labels=False``, numbers added.

    The rasteriser has no fonts, so Pillow writes them.
    """
    from PIL import Image, ImageDraw, ImageFont

    image = Image.open(io.BytesIO(
        nhc_render.svg_to_png(drawing.svg))).convert("RGB")
    pen = ImageDraw.Draw(image)
    size = LABEL_SIZE * drawing.square / CELL
    font = ImageFont.load_default(size * 1.15)
    for l in drawing.labels:
        half = size * (0.32 + 0.28 * len(l.text))
        pen.ellipse((l.x - half, l.y - size * 0.62,
                     l.x + half, l.y + size * 0.62), fill="white")
        pen.text((l.x, l.y), l.text, fill="black", font=font, anchor="mm",
                 stroke_width=max(1, round(size / 28)), stroke_fill="black")
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()
