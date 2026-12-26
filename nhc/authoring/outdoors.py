"""Outdoor plans: a village, a courtyard, a farm, seen from above.

The same text plan as a dungeon, with the sky over it::

    =====   ==+==
    =.1.=###==2==
    =====  #
           #

``=`` is roof: a patch of it is a building, and the number on it is the
building's. ``#`` is road, ``~`` water, and everything else is open
ground, blanks included. A number on open ground labels a spot.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from nhc.authoring.plan import (
    PASSAGE, WATER, Plan, PlanRoom, patches,
)
from nhc.dungeon.building import Building
from nhc.dungeon.model import (
    Decor, Level, PolygonShape, Rect, RectShape, RoomShape, SurfaceType,
    Terrain, Tile, shape_from_type,
)
from nhc.dungeon.placing import Square
from nhc.rendering._ir_helpers import CELL
from nhc.rendering.surfaces import FLOORS
from nhc.rendering.surfaces import GROUNDS as EARTHS
from nhc.sites._site import Enclosure, Site
from nhc.sites._walls import close_walls

ROOF = "="
OPEN_GROUND = "."
ENTRANCE = "+"
OUTDOOR_MARKS = {
    ROOF: "building", OPEN_GROUND: "open ground", PASSAGE: "road",
    WATER: "water", ENTRANCE: "an entrance",
}
PAVINGS = ("paved", "flagstone", "cobblestone")
GROUNDS = (*EARTHS, *PAVINGS)
ROOF_TILES = ("shingle", "thatch", "slate", "fishscale", "staggered")
ROOF_STYLES = ("gable", "pyramid", "dome", "flat")
ENCLOSURES = ("palisade", "fortification")
CORNERS = ("merlon", "diamond", "round", "crow")

_FOOTPRINTS = (
    "circle", "octagon",
    "l_shape_nw", "l_shape_ne", "l_shape_sw", "l_shape_se",
)


@dataclass
class OutdoorPlan(Plan):
    """``rooms`` are the buildings; ``spots`` the numbers on the ground."""

    spots: list[PlanRoom] = field(default_factory=list)


def parse_outdoor_plan(
    text: str, *, line: int = 0, column: int = 0,
    things: set[str] | frozenset[str] = frozenset(),
) -> OutdoorPlan:
    rows = [r.rstrip() for r in text.split("\n")]
    while rows and not rows[-1]:
        rows.pop()
    plan = OutdoorPlan(rows, line, column)
    numbers: list[tuple[str, list[Square]]] = []
    unknown: dict[str, Square] = {}     # where each is first seen
    for y, row in enumerate(rows):
        x = 0
        while x < len(row):
            c = row[x]
            if c.isdigit():
                end = x
                while end < len(row) and row[end].isdigit():
                    end += 1
                numbers.append((row[x:end], [(i, y) for i in range(x, end)]))
                x = end
                continue
            if c in things:
                plan.marks.setdefault(c, []).append((x, y))
            elif c in OUTDOOR_MARKS:
                plan.squares[x, y] = c
            elif c != " ":
                unknown.setdefault(c, (x, y))
            x += 1
    for c, at in unknown.items():
        plan.problem(at, f'unknown mark "{c}" outdoors; '
                     'say what it is under "marks"')
    seen: set[str] = set()
    for number, at in numbers:
        if number in seen:
            plan.problem(at[0], f"{number} is already on the plan")
        seen.add(number)
        # On a roof when roof touches it on both sides of some line.
        x0, x1, y = at[0][0], at[-1][0], at[0][1]
        get = plan.squares.get
        beside = get((x0 - 1, y)) == ROOF and get((x1 + 1, y)) == ROOF
        above = all(get((x, y - 1)) == ROOF or get((x, y + 1)) == ROOF
                    for x, _ in at)
        # In a pond when water is on both sides of it.
        wet = get((x0 - 1, y)) == WATER and get((x1 + 1, y)) == WATER
        for s in at:
            plan.squares[s] = (ROOF if beside or above
                               else WATER if wet else OPEN_GROUND)
    for patch in patches(
            {s for s, c in plan.squares.items() if c == ROOF}):
        inside = [(n, at) for n, at in numbers if at[0] in patch]
        if len(inside) > 1:
            plan.problem(inside[1][1][0],
                         f"buildings {inside[0][0]} and {inside[1][0]} "
                         "touch; leave a square between them")
        if inside:
            number, at = inside[0]
            plan.rooms.append(PlanRoom(
                number, patch, ((at[0][0] + at[-1][0]) / 2, at[0][1]),
                number=frozenset(at)))
        else:
            first = min(patch, key=lambda s: (s[1], s[0]))
            plan.rooms.append(PlanRoom(
                f"unnumbered-{len(plan.rooms) + 1}", patch, first,
                numbered=False))
    for number, at in numbers:
        if plan.squares[at[0]] in (OPEN_GROUND, WATER):
            plan.spots.append(PlanRoom(
                number, set(at), ((at[0][0] + at[-1][0]) / 2, at[0][1]),
                number=frozenset(at)))
    return plan


def footprint(squares: set[Square], rect: Rect) -> RoomShape:
    """The shape of a roof: a regular one, or just its outline."""
    if len(squares) == rect.width * rect.height:
        return RectShape()
    for name in _FOOTPRINTS:
        shape = shape_from_type(name)
        if shape.floor_tiles(rect) == squares:
            return shape
    return PolygonShape(squares)


def _bounds(squares: set[Square]) -> Rect:
    xs, ys = [x for x, _ in squares], [y for _, y in squares]
    return Rect(min(xs), min(ys), max(xs) - min(xs) + 1,
                max(ys) - min(ys) + 1)


_SURFACES = {
    "paved": SurfaceType.PAVEMENT, "flagstone": SurfaceType.FLAGSTONE,
    "cobblestone": SurfaceType.PAVED,
}


def build_outdoors(
    level: Level, spec, margin: int,
) -> Site:
    """Lay the ground of ``level`` and raise its buildings."""
    plan: OutdoorPlan = spec.plan
    said = spec.outdoors
    level.metadata.prerevealed = True
    if said.ground not in PAVINGS:
        level.metadata.ground = said.ground
    road = FLOORS[said.road](0)
    level.metadata.street_material = (
        road.family, road.style, road.subPattern)
    walled = bool(said.enclosures)
    inner = Rect(margin, margin, plan.width, plan.height)
    for x, y, _ in list(level.iter_world()):
        inside = (inner.x <= x < inner.x2 and inner.y <= y < inner.y2)
        paved = _SURFACES.get(said.ground) if inside or not walled else None
        level.set_tile(x, y, Tile(
            Terrain.FLOOR if paved else Terrain.GRASS,
            surface_type=paved or SurfaceType.FIELD))
    marked = {mark: {s for s, c in plan.squares.items() if c == mark}
              for mark in (PASSAGE, ENTRANCE, WATER)}
    for mark, squares in marked.items():
        squares = {(x + margin, y + margin) for x, y in squares}
        if mark != ENTRANCE:
            squares |= beyond_the_rim(squares, plan, margin)
        for x, y in squares:
            if mark == WATER:
                level.set_tile(x, y, Tile(Terrain.WATER))
            else:
                level.set_tile(x, y, Tile(
                    Terrain.FLOOR, surface_type=SurfaceType.STREET))
    buildings: list[Building] = []
    for planned in plan.rooms:
        squares = {(x + margin, y + margin) for x, y in planned.squares}
        rect = _bounds(squares)
        shape = footprint(squares, rect)
        for x, y in squares:
            level.set_tile(x, y, Tile(Terrain.WALL))
        detail = spec.buildings.get(planned.id)
        building = Building(
            id=planned.id, base_shape=shape, base_rect=rect)
        if detail is not None:
            building.wall_material = detail.walls or "stone"
            building.roof_material = detail.tiles or None
            building.roof_style = detail.style or None
            building.roof_tint = detail.tint or None
        buildings.append(building)
    walls = [_around(e, plan, margin) if e.around
             else _enclosure(e, plan, inner, margin) for e in said.enclosures]
    site = Site(
        id=level.id, kind="authored", buildings=buildings, surface=level,
        enclosure=walls[0] if walls else None, inner_walls=walls[1:])
    close_walls(site)
    return site


def beyond_the_rim(
    squares: set[Square], plan: Plan, margin: int,
) -> set[Square]:
    """What carries ``squares`` (of the level) on to the edge of the map.

    A road, a river or a snowfield at the rim of the plan does not stop
    there: it goes straight on through the margin, and fills the corner
    of the map beyond a corner of the plan.
    """
    x0, y0 = margin, margin
    x1, y1 = margin + plan.width - 1, margin + plan.height - 1
    out: set[Square] = set()
    for x, y in squares:
        xs = (range(0, x0) if x == x0 else
              range(x1 + 1, x1 + 1 + margin) if x == x1 else ())
        ys = (range(0, y0) if y == y0 else
              range(y1 + 1, y1 + 1 + margin) if y == y1 else ())
        out |= {(i, y) for i in xs} | {(x, j) for j in ys}
        out |= {(i, j) for i in xs for j in ys}
    return out


def _around(said, plan: OutdoorPlan, margin: int) -> Enclosure:
    """A wall by its corners: each is the north-west one of a square.

    A gate opens wherever a road goes through it.
    """
    corners = [(x - 1, y - 1) for x, y in said.around]
    if sum(a[0] * b[1] - b[0] * a[1]
           for a, b in zip(corners, corners[1:] + corners[:1])) < 0:
        corners.reverse()       # clockwise, as the map is seen
    gates = []
    for edge, (a, b) in enumerate(zip(corners, corners[1:] + corners[:1])):
        long = math.dist(a, b)
        if not long:
            continue
        ux, uy = (b[0] - a[0]) / long, (b[1] - a[1]) / long
        steps = round(long * 4)

        def road(i: int) -> bool:
            at = (i + .5) / steps * long
            x, y = a[0] + ux * at, a[1] + uy * at
            return all(
                plan.squares.get((math.floor(x - uy * side),
                                  math.floor(y + ux * side))) == PASSAGE
                for side in (-.5, .5))

        start = None
        for i in range(steps + 1):
            here = i < steps and road(i)
            if here and start is None:
                start = i
            elif not here and start is not None:
                gates.append((edge, (start + i) / 2 / steps,
                              max(.5, (i - start) * long / steps / 2) * CELL))
                start = None
    wall = Enclosure(
        kind=said.kind, gates=gates,
        polygon=[(x + margin, y + margin) for x, y in corners])
    wall.corners = said.corners
    return wall


def _enclosure(said, plan: OutdoorPlan, inner: Rect,
               margin: int) -> Enclosure | None:
    """The wall around the whole plan, with its gates.

    A gate opens where a road leaves the plan on that side, or in the
    middle when none does.
    """
    if said is None:
        return None
    x0, y0, x1, y1 = inner.x, inner.y, inner.x2, inner.y2
    polygon = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    edges = {"north": 0, "east": 1, "south": 2, "west": 3}
    gates = []
    for side in said.gates:
        flat = side in ("north", "south")
        rim = {"north": 0, "south": plan.height - 1,
               "west": 0, "east": plan.width - 1}[side]
        roads = sorted(
            s[0 if flat else 1] for s, c in plan.squares.items()
            if c == PASSAGE and s[1 if flat else 0] == rim)
        length = plan.width if flat else plan.height
        middle = ((roads[0] + roads[-1] + 1) / 2 if roads else length / 2)
        along = middle / length
        # The polygon runs clockwise from the north-west corner.
        if side in ("south", "west"):
            along = 1 - along
        half = max(1.0, (len(roads) or 2) / 2) * CELL
        gates.append((edges[side], float(along), float(half)))
    enclosure = Enclosure(kind=said.kind, polygon=polygon, gates=gates)
    enclosure.corners = said.corners
    return enclosure


def scenery(level: Level, decor: list[Decor]) -> None:
    """Trees go on their squares, so that groves grow together."""
    for item in decor:
        tile = level.tile_at(item.x, item.y)
        if (item.thing == "tree" and item.size == 1.0
                and not tile.feature and tile.terrain is Terrain.GRASS):
            tile.feature = "tree"
        else:
            level.decor.append(item)
