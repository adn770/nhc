"""Decks: an outer wall, and rooms of any shape inside it.

``indoors.py`` lays floors whose walls run along the squares. Here the
walls are curves, drawn as they are, and the squares only follow them:
each belongs to the room that has its centre, and the game is told of
the edges between squares of different rooms, as in any building.

Rooms are laid in the order they are written, and each keeps off the
ones before, so that neighbours share a wall. What no room takes is the
``bulk`` of the ship. Rooms ``outside`` are the rock or whatever is
about the hull.

A hull of stone, brick or wood makes a house of the same freedom: a round
tower with round rooms, a chapel with an apse.
"""

from __future__ import annotations

import math
import random
import re
from collections import deque
from dataclasses import dataclass, field

from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import linemerge, polylabel, substring, unary_union
from shapely.prepared import prep
from shapely import affinity

from nhc.authoring.indoors import _set_stairs
from nhc.authoring.plan import PlanRoom
from nhc.authoring.shapes import parse_path, parse_shapes
from nhc.dungeon.model import (
    Hull, Level, Rect, Room, Run, SurfaceType, Terrain, Tile, VectorShape,
    edge_between,
)
from nhc.dungeon.placing import SIDES, PlacingError
from nhc.rendering._outline_helpers import DOOR_STYLES
from nhc.utils.words import did_you_mean

Square = tuple[int, int]

RUNS = ("pipe", "cable", "duct", "stripe", "track")
DOOR = "sliding"            # what a way is if it does not say
OUT = "out"
WINDOW = "window"
_SPECK = 0.3                # squares of area: scraps of a cut, let go


@dataclass
class DeckWay:
    """An opening between two rooms, or from one to what is outside."""

    room: str
    to: str
    style: str = DOOR       # a door style, "open" or "secret"
    at: tuple[float, float] | None = None
    wide: float = 1.0


@dataclass
class DeckSpec:
    hull: object                            # polygon, in squares
    bulk: str = "machinery"
    skin: float = 0.5                       # from the hull to its rooms
    walls: str = "hull"
    buried: bool = True
    shapes: dict[str, object] = field(default_factory=dict)
    outside: set[str] = field(default_factory=set)
    numbers: dict[str, tuple[float, float]] = field(default_factory=dict)
    ways: list[DeckWay] = field(default_factory=list)
    runs: list[Run] = field(default_factory=list)

    def size(self) -> tuple[int, int]:
        everything = unary_union([self.hull, *self.shapes.values()])
        _, _, x, y = everything.bounds
        return math.ceil(x), math.ceil(y)


_N = r"\d+(?:\.\d+)?"
_WAY = re.compile(
    rf"^(\w+)\s*-\s*(\w+)(?:\s+([a-z][a-z-]*?))?(?:\s+wide ({_N}))?"
    rf"(?:\s+at ({_N}):({_N}))?$")


def parse_deck_way(text: str) -> DeckWay:
    """``1-2``, ``1-2 iris at 12:7``, ``3-out open wide 2``."""
    words = " ".join(text.split())
    match = _WAY.match(words)
    if match is None:
        raise ValueError(
            'a way joins two rooms: "1-2", "1-2 iris at 12:7", '
            '"3-out open wide 2"')
    style = match[3] or DOOR
    if style == WINDOW and match[2] != OUT:
        raise ValueError('a window looks out: "4-out window wide 5"')
    known = (*DOOR_STYLES, "open", "secret")
    if style not in known:
        raise ValueError(f'no door is called "{style}"'
                         f"{did_you_mean(style, known)}: {', '.join(known)}")
    return DeckWay(
        match[1], match[2], style,
        (float(match[5]), float(match[6])) if match[5] else None,
        float(match[4] or 1))


def parse_run(text: str) -> Run:
    """``pipe 0.4 through 3:4 9:4``, ``cable curved through ...``."""
    words = text.split()
    kind = words[0] if words else ""
    if kind not in RUNS:
        raise ValueError(f'no run is called "{kind}"'
                         f"{did_you_mean(kind, RUNS)}: {', '.join(RUNS)}")
    width = 0.0
    if len(words) > 1 and re.fullmatch(_N, words[1]):
        width = float(words.pop(1))
        if not 0.1 <= width <= 8:
            raise ValueError("a run is 0.1 to 8 squares wide")
    line = parse_path(" ".join(words[1:]))
    return Run(kind, [tuple(p) for p in line.coords], width)


def build_deck(
    level: Level, spec, margin: int, rng: random.Random,
) -> list[PlanRoom]:
    """Lay a deck; returns its rooms, as a plan would give them."""
    deck: DeckSpec = spec.deck
    hull = _shift(deck.hull, margin)
    if hull.geom_type != "Polygon":
        raise PlacingError("the hull is in several pieces")
    inside = hull.buffer(-deck.skin) if deck.skin else hull
    shapes: dict[str, Polygon] = {}
    taken = Polygon()
    for number, shape in deck.shapes.items():
        own = _shift(shape, margin)
        own = (own.difference(hull) if number in deck.outside
               else own.intersection(inside))
        own = _whole(own.difference(taken), number,
                     "outside the hull" if number in deck.outside
                     else "in the hull")
        shapes[number] = own
        taken = unary_union([taken, own])

    cuts: dict[str, list] = {number: [] for number in shapes}
    hull_cuts: list = []
    ways: list[tuple[DeckWay, Point]] = []
    for way in deck.ways:
        for number in (way.room, way.to):
            if number not in shapes and number != OUT:
                raise PlacingError(f"there is no room {number}")
        ways.append((way, _open(
            way, shapes, deck.outside, hull, cuts, hull_cuts, margin)))

    owner = _lay_squares(level, shapes, hull)
    rooms = []
    for number, shape in shapes.items():
        squares = {s for s, n in owner.items() if n == number}
        if not squares:
            raise PlacingError(f"room {number} is too small to stand in")
        xs, ys = [x for x, _ in squares], [y for _, y in squares]
        rect = Rect(min(xs), min(ys), max(xs) - min(xs) + 1,
                    max(ys) - min(ys) + 1)
        rooms.append(Room(
            number, rect, VectorShape(squares, orient(shape), cuts[number])))
    level.rooms = rooms
    level.hull = Hull(
        orient(hull), deck.bulk, deck.walls, deck.buried, hull_cuts)
    level.runs = [
        Run(r.kind, [(x + margin, y + margin) for x, y in r.points], r.width)
        for r in deck.runs]
    for square, number in owner.items():
        for near in ((square[0] - 1, square[1]), (square[0], square[1] - 1)):
            if near in owner and owner[near] != number:
                level.interior_edges.add(edge_between(near, square))
    for way, place in ways:
        _walk_through(level, way, place, owner)

    walls = set(owner)
    if spec.stairs:
        _set_stairs(level, walls, spec.stairs, rng, origin=margin)
    planned = []
    for room in rooms:
        at = deck.numbers.get(room.id)
        if at is not None:
            x, y = at[0] + margin, at[1] + margin
        else:
            spot = polylabel(room.shape.polygon, 0.1)
            x, y = spot.x, spot.y
        here = (math.floor(x), math.floor(y))
        planned.append(PlanRoom(
            room.id,
            {(i - margin, j - margin) for i, j in room.floor_tiles()},
            (x - margin - 0.5, y - margin - 0.5),
            numbered=room.id.isdigit(),
            # (without a place of its own it goes where the things leave it)
            number=frozenset({(here[0] - margin, here[1] - margin)})
            if at is not None else frozenset()))
    return planned


def _shift(shape, by: float):
    return affinity.translate(shape, by, by)


def _whole(shape, number: str, where: str) -> Polygon:
    """The shape in one piece, without the scraps of cutting it."""
    parts = [p for p in getattr(shape, "geoms", (shape,))
             if p.geom_type == "Polygon" and p.area > _SPECK]
    if not parts:
        raise PlacingError(f"room {number} is not {where}, or the rooms "
                           "before it leave it nothing")
    if len(parts) > 1:
        raise PlacingError(f"room {number} is cut into {len(parts)} pieces "
                           "by the rooms before it")
    return parts[0]


def _pieces(line) -> list[LineString]:
    if line.geom_type == "MultiLineString" or line.geom_type == (
            "GeometryCollection"):
        lines = [g for g in line.geoms if g.length > 1e-6
                 and g.geom_type in ("LineString", "LinearRing")]
        line = linemerge(lines) if lines else LineString()
    return [g for g in getattr(line, "geoms", (line,)) if g.length > 1e-6]


def _open(way: DeckWay, shapes, outside, hull, cuts, hull_cuts,
          margin: int) -> Point:
    """Cut a way through a wall; returns the middle of it."""
    style = "" if way.style == "open" else way.style
    at = Point(way.at[0] + margin, way.at[1] + margin) if way.at else None
    a, b = way.room, way.to
    if a in outside:
        a, b = b, a
    if b == OUT or (b in outside and a not in outside):
        # Through the skin: the room reaches out to the hull first.
        line = hull.boundary
        if b != OUT:
            line = line.intersection(shapes[b].buffer(0.05))
            if not _pieces(line):
                raise PlacingError(
                    f"rooms {way.room} and {way.to} share no wall")
        near = at or shapes[a]
        _, spot = _nearest(near, line)
        if way.style == WINDOW:
            return _glaze(way, _pieces(line), spot, shapes, hull, hull_cuts)
        cut, middle = _chord(_pieces(line), spot, way)
        inner, _ = _nearest(shapes[a], middle)
        throat = LineString([
            _beyond(middle, inner, 0.6), middle]).buffer(
                way.wide / 2, cap_style="flat")
        others = unary_union([s for n, s in shapes.items() if n != a])
        throat = throat.intersection(hull).difference(others)
        shapes[a] = _whole(unary_union([
            shapes[a], throat.buffer(0.01).intersection(hull).difference(
                others)]), a, "in the hull")
        hull_cuts.append((*cut, style))
        if b in outside:
            cuts[b].append((*cut, ""))
        return middle
    line = shapes[a].boundary.intersection(shapes[b].buffer(0.02))
    pieces = _pieces(line)
    if not pieces or max(p.length for p in pieces) < way.wide * 0.8:
        raise PlacingError(f"rooms {way.room} and {way.to} share no wall"
                           if not pieces else
                           f"the wall between rooms {way.room} and {way.to} "
                           f"is too short for a way {way.wide:g} wide")
    if at is None:
        longest = max(pieces, key=lambda p: p.length)
        spot = longest.interpolate(0.5, normalized=True)
    else:
        _, spot = _nearest(at, unary_union(pieces))
    cut, middle = _chord(pieces, spot, way)
    cuts[a].append((*cut, style))
    return middle


def _glaze(way: DeckWay, pieces, spot: Point, shapes, hull,
           hull_cuts) -> Point:
    """Panes side by side along the hull, and the room up to them."""
    piece = min(pieces, key=lambda p: p.distance(spot))
    wide = min(way.wide, piece.length)
    s = min(max(piece.project(spot), wide / 2), piece.length - wide / 2)
    panes = max(1, round(wide / 1.4))
    ends = [piece.interpolate(s - wide / 2 + wide * i / panes)
            for i in range(panes + 1)]
    for a, b in zip(ends, ends[1:]):
        hull_cuts.append((a.x, a.y, b.x, b.y, WINDOW))
    others = unary_union([n for k, n in shapes.items() if k != way.room])
    gap = shapes[way.room].distance(piece.interpolate(s)) + 0.1
    reach = substring(piece, s - wide / 2, s + wide / 2).buffer(
        gap, cap_style="flat").intersection(hull).difference(others)
    shapes[way.room] = _whole(
        unary_union([shapes[way.room], reach]), way.room, "in the hull")
    return piece.interpolate(s)


def _nearest(a, b) -> tuple[Point, Point]:
    from shapely.ops import nearest_points
    return nearest_points(a, b)


def _beyond(a: Point, b: Point, by: float) -> tuple[float, float]:
    """On the line from a to b, a little past b."""
    far = a.distance(b) or 1.0
    return (b.x + (b.x - a.x) / far * by, b.y + (b.y - a.y) / far * by)


def _chord(pieces: list[LineString], spot: Point, way: DeckWay):
    """Both ends of an opening along a wall, and its middle."""
    piece = min(pieces, key=lambda p: p.distance(spot))
    half = min(way.wide, piece.length) / 2
    while True:
        s = min(max(piece.project(spot), half), piece.length - half)
        a, b = piece.interpolate(s - half), piece.interpolate(s + half)
        # (a torn wall goes in and out: more of it makes the same gap)
        if a.distance(b) > way.wide * 0.95 or half + 0.05 > (
                piece.length / 2) or half > way.wide:
            break
        half += 0.05
    return (a.x, a.y, b.x, b.y), piece.interpolate(s)


def _lay_squares(level: Level, shapes, hull) -> dict[Square, str]:
    """Every square to the room that has its centre."""
    owner: dict[Square, str] = {}
    for number, shape in shapes.items():
        has = prep(shape)
        x0, y0, x1, y1 = shape.bounds
        for x in range(math.floor(x0), math.ceil(x1)):
            for y in range(math.floor(y0), math.ceil(y1)):
                if (x, y) not in owner and has.contains(
                        Point(x + 0.5, y + 0.5)):
                    owner[x, y] = number
    for x, y in owner:
        level.set_tile(x, y, Tile(Terrain.FLOOR))
    body = prep(hull)
    for x, y, _ in list(level.iter_world()):
        if (x, y) not in owner and body.contains(Point(x + 0.5, y + 0.5)):
            level.set_tile(x, y, Tile(Terrain.WALL))
    return owner


def _walk_through(level: Level, way: DeckWay, place: Point,
                  owner: dict[Square, str]) -> None:
    """Let the game through: a door on the edge nearest to the opening,
    or no wall there at all."""
    def far(a: Square, b: Square) -> float:
        return math.hypot((a[0] + b[0] + 1) / 2 - place.x,
                          (a[1] + b[1] + 1) / 2 - place.y)

    def edges():
        for a, number in owner.items():
            if number != way.room:
                continue
            for side, (dx, dy) in SIDES.items():
                b = (a[0] + dx, a[1] + dy)
                if (owner.get(b) == way.to) if way.to != OUT else (
                        b not in owner):
                    yield far(a, b), a, b, side

    found = sorted(edges())
    if way.to != OUT and (not found or found[0][0] > way.wide / 2 + 1.5):
        _bridge(level, way, place, owner)
        found = sorted(edges())
    if not found:
        return
    _, a, b, side = found[0]
    if way.style == WINDOW:
        return
    if way.style != "open":
        tile = level.tile_at(*a)
        tile.feature = ("door_secret" if way.style == "secret"
                        else "door_closed")
        tile.door_side = side
        tile.door_style = "" if way.style == "secret" else way.style
        return
    if way.to == OUT:
        return
    for gap, a, b, _ in found:
        if gap <= max(found[0][0], way.wide / 2):
            level.interior_edges.discard(edge_between(a, b))


def _bridge(level: Level, way: DeckWay, place: Point,
            owner: dict[Square, str]) -> None:
    """Squares of wall between two rooms become floor of the first."""
    start = [s for s, n in owner.items() if n == way.room]
    start.sort(key=lambda s: math.hypot(
        s[0] + 0.5 - place.x, s[1] + 0.5 - place.y))
    before: dict[Square, Square | None] = {s: None for s in start[:4]}
    todo = deque(before)
    while todo:
        at = todo.popleft()
        if owner.get(at) == way.to:
            at = before[at]
            while at is not None and at not in owner:
                owner[at] = way.room
                level.set_tile(*at, Tile(Terrain.FLOOR))
                room = next(r for r in level.rooms if r.id == way.room)
                room.shape.add(at)
                at = before[at]
            return
        for dx, dy in SIDES.values():
            near = (at[0] + dx, at[1] + dy)
            if near in before or owner.get(near, way.to) != way.to:
                continue
            if math.hypot(near[0] + 0.5 - place.x,
                          near[1] + 0.5 - place.y) > way.wide + 3:
                continue
            before[near] = at
            todo.append(near)
    raise PlacingError(f"nobody could walk from room {way.room} to "
                       f"{way.to}: the way is too narrow or too long")
