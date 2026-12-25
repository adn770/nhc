"""A level as a map for a book.

The painter is the game's own; this adds what paper needs: doors on the
walls, the referee's secrets or their absence, and the room numbers.
"""

from __future__ import annotations

import copy
import io
import math
from dataclasses import dataclass
from xml.sax.saxutils import escape

import nhc_render
from shapely import make_valid
from shapely.geometry import LineString, MultiLineString, Point, Polygon
from shapely.ops import unary_union

from nhc.authoring.compile import CompiledLevel, Label
from nhc.authoring.plan import DOWN, UP, neighbours
from nhc.dungeon.model import Level, Terrain, Tile, edge_between
from nhc.dungeon.placing import SIDES
from nhc.rendering._ir_helpers import CELL, PADDING
from nhc.rendering.emit.stamp import BIT_GRID_LINES
from nhc.rendering.ir._fb.FloorIR import FloorIRT
from nhc.rendering.ir._fb.Op import Op
from nhc.rendering.ir_emitter import build_floor_ir, pack_floor_ir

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
    grid: str = "",
) -> Drawing:
    """Draw a level for the referee or for the players.

    ``ink`` prints it in black and white. With ``labels=False`` the numbers are left to the caller, who finds
    them in ``Drawing.labels`` and can set them in the book's type.
    ``grid`` is a colour: thin see-through lines over whatever a party can
    walk on, in place of the broken ones of the painter.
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
    ground = None
    if grid and compiled.spec.outdoors is None:
        ground = _ground(ir, {r.id for r in level.rooms})
        ir = _without_its_grid(ir)
    svg = nhc_render.ir_to_svg(ir, scale, doors=True, ink=ink)
    if ground is not None:
        svg = svg.replace("</svg>", _grid_layer(ground, grid, scale) + "</svg>")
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


# ── the grid ─────────────────────────────────────────────────

GRID_WIDTH = 1.4        # px at scale 1
GRID_OPACITY = 0.5
OFF_THE_WALL = 2.0      # px: no line runs along the foot of a wall
NO_FOOTING = ("water", "lava", "chasm")


def _ground(ir: bytes, rooms: set[str]):
    """What a party can walk on, in pixels from the first square, as the
    painter outlines it.

    Rooms, passages and caves, with their true curves; not the hull of a
    ship, the rock about a dungeon nor what would swallow the party.
    """
    floor, holes = [], []
    for region in FloorIRT.InitFromPackedBuf(ir).regions:
        name = region.id.decode() if region.id else ""
        kind = name.split(".")[0]
        into = (holes if kind in NO_FOOTING else floor
                if name in rooms or kind in ("corridor", "cave") else None)
        if into is None or region.outline is None:
            continue
        into.append(_shape(region.outline))
    return unary_union(floor).difference(unary_union(holes))


def _shape(outline) -> Polygon:
    """A region of the drawing as a polygon, with its holes."""
    points = [(v.x, v.y) for v in outline.vertices or []]
    if not points:
        return Point(outline.cx, outline.cy).buffer(outline.rx or 0)
    rings = [(points[r.start:r.start + r.count], r.isHole)
             for r in outline.rings or []] or [(points, False)]
    solid = unary_union([make_valid(Polygon(r)) for r, hole in rings
                         if not hole])
    return solid.difference(unary_union(
        [make_valid(Polygon(r)) for r, hole in rings if hole]))


def walking_ground(compiled: CompiledLevel):
    """The ground a party can walk on, in squares of the level."""
    from shapely.affinity import affine_transform

    level = compiled.level
    ir = bytes(build_floor_ir(level, reveal_secrets=True))
    px = _ground(ir, {r.id for r in level.rooms})
    return affine_transform(
        px, [1 / CELL, 0, 0, 1 / CELL, 0, 0])


def _without_its_grid(ir: bytes) -> bytes:
    fir = FloorIRT.InitFromPackedBuf(ir)
    for entry in fir.ops:
        if entry.opType == Op.StampOp:
            entry.op.decoratorMask &= ~BIT_GRID_LINES
    fir.ops = [e for e in fir.ops
               if e.opType != Op.StampOp or e.op.decoratorMask]
    return pack_floor_ir(fir)


def _grid_layer(ground, colour: str, scale: float) -> str:
    inner = ground.buffer(-OFF_THE_WALL)
    if inner.is_empty:
        return ""
    x0, y0, x1, y1 = inner.bounds
    lines = [LineString([(x, y0 - 1), (x, y1 + 1)]) for x in _pitch(x0, x1)]
    lines += [LineString([(x0 - 1, y), (x1 + 1, y)]) for y in _pitch(y0, y1)]
    cut = MultiLineString(lines).intersection(inner)
    path = "".join(
        "ML"[i] + ",".join(f"{(v + PADDING) * scale:.1f}" for v in end)
        for line in getattr(cut, "geoms", [cut])
        if isinstance(line, LineString) and not line.is_empty
        for i, end in enumerate((line.coords[0], line.coords[-1])))
    return (f'<path class="grid" d="{path}" fill="none" stroke="{colour}" '
            f'stroke-width="{GRID_WIDTH * scale:g}" '
            f'stroke-opacity="{GRID_OPACITY}"/>')


def _pitch(low: float, high: float) -> list[float]:
    """The sides of the squares between two points of an axis."""
    first = int(low // CELL) + 1
    last = int(high // CELL)
    return [i * CELL for i in range(first, last + 1)]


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
    # (one that goes by unseen rooms as well as seen ones is told whole)
    level.runs = [r for r in level.runs if any(
        (math.floor(x), math.floor(y)) in seen for x, y in _along(r.points))]
    return level


def _along(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Points of a line no farther than half a square from each other."""
    out = [points[0]]
    for (a, b), (c, d) in zip(points, points[1:]):
        n = max(1, math.ceil(math.hypot(c - a, d - b) * 2))
        out += [(a + (c - a) * i / n, b + (d - b) * i / n)
                for i in range(1, n + 1)]
    return out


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
