"""Special rooms on a floor: a place for them, and all that is in them.

A room of :mod:`nhc.dungeon.special_rooms` is a plan in words. First it
is laid (:func:`lay`): its shapes become an outline and squares, turned
some way. A piece of the floor is kept for it before the corridors are
dug (:func:`claim`), and they join it as any other room. Once they have,
the wall is fitted to its doors and the inside is done (:func:`finish`).
"""

from __future__ import annotations

import math
import random
from collections import deque
from dataclasses import dataclass, field, replace

from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely.prepared import prep

from nhc.dungeon.generator import GenerationParams
from nhc.dungeon.bridges import LONGEST, over_pool
from nhc.dungeon.depths import chest_on_a_rock
from nhc.dungeon.generators._bsp_tree import PADDING, _Node
from nhc.dungeon.inlays import parse_inlay, parse_runs
from nhc.dungeon.model import (
    Decor, EntityPlacement, Inlay, Level, Pool, Rect, Room, Run, SurfaceType,
    Terrain, Tile, VectorShape, edge_between,
)
from nhc.dungeon.placing import (
    OPPOSITE, SIDES, Floor, PlacingError, Square, covered, parse_phrase,
    place,
)
from nhc.dungeon.shapes import (
    chord, nearest, parse_shapes, pieces_of,
)
from nhc.dungeon.special_rooms import (
    SPECIAL_ROOMS, Chamber, SpecialRoom, kinds_for,
)
from nhc.rendering.things import THINGS

ROCK = 0.62             # squares from the middle of a rock to its edge
LEAST_ROOMS = 4         # others, that a floor keeps
TERRAINS = {"water": Terrain.WATER, "lava": Terrain.LAVA,
            "chasm": Terrain.CHASM}
_AROUND = ("north", "east", "south", "west")


@dataclass(frozen=True)
class Turn:
    """From the frame of a plan to the floor: a mirror, some quarter
    turns clockwise, and a move."""

    size: tuple[int, int]
    quarters: int = 0
    mirror: bool = False
    x: int = 0
    y: int = 0

    def matrix(self) -> tuple[float, ...]:
        """As Shapely has it: ``x' = ax + by + e``, ``y' = cx + dy + f``."""
        w, h = self.size
        a, b, c, d, e, f = (-1, 0, 0, 1, w, 0) if self.mirror else (
            1, 0, 0, 1, 0, 0)
        for _ in range(self.quarters):
            a, b, c, d, e, f = -c, -d, a, b, h - f, e
            w, h = h, w
        return a, b, c, d, e + self.x, f + self.y

    def shape(self, geom):
        return affinity.affine_transform(geom, self.matrix())

    def point(self, x: float, y: float) -> tuple[float, float]:
        a, b, c, d, e, f = self.matrix()
        return a * x + b * y + e, c * x + d * y + f

    def square(self, at: Square) -> Square:
        x, y = self.point(at[0] + 0.5, at[1] + 0.5)
        return math.floor(x), math.floor(y)

    def side(self, side: str) -> str:
        if self.mirror and side in ("east", "west"):
            side = OPPOSITE[side]
        return _AROUND[(_AROUND.index(side) + self.quarters) % 4]

    def decor(self, thing: Decor) -> Decor:
        x, y = self.point(thing.x + 0.5 + thing.dx, thing.y + 0.5 + thing.dy)
        facing, turn = thing.facing, -thing.turn if self.mirror else thing.turn
        if facing:
            facing = self.side(facing)
        elif thing.long != thing.deep:
            facing = self.side("south")
        elif THINGS[thing.thing].turns:
            turn += 90 * self.quarters
        # Halfway between two squares either would do; it is always one.
        i, j = math.floor(x + 1e-6), math.floor(y + 1e-6)
        return replace(thing, x=i, y=j, dx=round(x - i - 0.5, 6),
                       dy=round(y - j - 0.5, 6), facing=facing,
                       turn=turn % 360)


@dataclass
class Laid:
    """A special room with its outline and squares, in its own frame."""

    kind: str
    room: SpecialRoom
    polygon: Polygon
    squares: set[Square]
    turn: Turn
    chambers: list[Polygon] = field(default_factory=list)

    @property
    def size(self) -> tuple[int, int]:
        return self.room.size

    @property
    def across(self) -> tuple[int, int]:
        """Its size on the floor, once turned."""
        w, h = self.room.size
        return (h, w) if self.turn.quarters % 2 else (w, h)

    def at(self, x: int, y: int) -> None:
        self.turn = replace(self.turn, x=x, y=y)

    def shape(self) -> VectorShape:
        return VectorShape({self.turn.square(s) for s in self.squares},
                           orient(self.turn.shape(self.polygon)))


def bounds(shape: VectorShape) -> Rect:
    squares = shape.floor_tiles(Rect(0, 0, 0, 0))
    xs, ys = [x for x, _ in squares], [y for _, y in squares]
    return Rect(min(xs), min(ys), max(xs) - min(xs) + 1,
                max(ys) - min(ys) + 1)


def _squares_of(polygon, within: tuple[int, int]) -> set[Square]:
    """Squares with their centre in a shape, those that hold together."""
    has = prep(polygon)
    inside = {(x, y) for x in range(within[0]) for y in range(within[1])
              if has.contains(Point(x + 0.5, y + 0.5))}
    best: set[Square] = set()
    while inside:
        part = _reach(inside, min(inside))
        inside -= part
        best = max(best, part, key=len)
    return best


def _reach(squares: set[Square], start: Square) -> set[Square]:
    seen, todo = {start}, [start]
    while todo:
        x, y = todo.pop()
        for dx, dy in SIDES.values():
            at = (x + dx, y + dy)
            if at in squares and at not in seen:
                seen.add(at)
                todo.append(at)
    return seen


def lay(kind: str, room: SpecialRoom, rng: random.Random) -> Laid:
    frame = box(0, 0, *room.size)
    polygon = parse_shapes(room.shapes).intersection(frame)
    if polygon.geom_type != "Polygon":
        polygon = max(polygon.geoms, key=lambda g: g.area)
    chambers = [parse_shapes(c.shapes) for c in room.chambers]
    return Laid(
        kind, room, polygon, _squares_of(polygon, room.size),
        Turn(room.size, rng.randrange(4), rng.random() < 0.5), chambers)


# ── A place for them ─────────────────────────────────────────

def claim(root: _Node, params: GenerationParams) -> dict[int, Laid]:
    """Give parts of the tree to special rooms.

    A node big enough becomes a leaf, whatever was below it. Returns the
    rooms by the identity of their node. Draws from an rng of its own.
    """
    if params.special_rooms <= 0:
        return {}
    rng = random.Random(f"{params.seed}:special")
    kinds = kinds_for(params.theme, params.depth)
    taken: dict[int, Laid] = {}

    def free(node: _Node | None) -> list[_Node]:
        """Nodes that no special room is in, nor under."""
        if node is None or id(node) in taken:
            return []
        below = free(node.left) + free(node.right)
        whole = not _holds(node, taken)
        return below + ([node] if whole else [])

    for _ in range(1 + params.width // 60):
        if not kinds or rng.random() >= params.special_rooms:
            continue
        # What does not fit gives way to another kind.
        order = sorted(kinds, key=lambda k: -rng.random() ** (1 / kinds[k]))
        for kind in order:
            laid = lay(kind, SPECIAL_ROOMS[kind].make(rng, params.depth), rng)
            w, h = laid.across
            others = sum(lf.room is not None and id(lf) not in taken
                         for lf in root.leaves())
            fits = [
                node for node in free(root)
                if node.rect.width >= w + 2 * PADDING
                and node.rect.height >= h + 2 * PADDING
                and others - sum(lf.room is not None
                                 for lf in node.leaves()) >= LEAST_ROOMS]
            if not fits:
                continue
            least = min(len(n.leaves()) for n in fits)
            node = rng.choice([n for n in fits if len(n.leaves()) == least])
            node.left = node.right = None
            laid.at(node.rect.x + rng.randint(
                        PADDING, node.rect.width - w - PADDING),
                    node.rect.y + rng.randint(
                        PADDING, node.rect.height - h - PADDING))
            node.room = bounds(laid.shape())
            taken[id(node)] = laid
            del kinds[kind]
            break
    return taken


def dig(level: Level, params: GenerationParams) -> None:
    """Special rooms in the rock of a finished cave.

    The room takes its squares and a wall about them from the cave, and
    each part of the cave left on another side gets a way into it.
    """
    if params.special_rooms <= 0:
        return
    rng = random.Random(f"{params.seed}:special")
    kinds = kinds_for(params.theme, params.depth)
    dug: list[tuple[Room, Laid]] = []
    for _ in range(1 + params.width // 60):
        if not kinds or rng.random() >= params.special_rooms:
            continue
        order = sorted(kinds, key=lambda k: -rng.random() ** (1 / kinds[k]))
        for kind in order:
            laid = lay(kind, SPECIAL_ROOMS[kind].make(rng, params.depth), rng)
            if _dig_one(level, laid, rng):
                dug.append((level.rooms[-1], laid))
                del kinds[kind]
                break
    # (Their places change while small caves go away.)
    finish(level, {
        i: laid for i, room in enumerate(level.rooms)
        for own, laid in dug if own is room}, params.seed)


LEAST_CAVE = 90         # squares of cave that are left
LEAST_PART = 12         # fewer than these are filled in
LONGEST_WAY = 7


def _dig_one(level: Level, laid: Laid, rng: random.Random) -> bool:
    w, h = laid.across
    spots = [(x, y) for x in range(3, level.width - w - 2)
             for y in range(3, level.height - h - 2)]
    # The more rock in its place, the less of the cave is lost.
    open_ = {(x, y) for x, y, tile in level.iter_world()
             if tile.terrain is not Terrain.VOID
             and tile.terrain is not Terrain.WALL}
    taken = {s for r in level.rooms if "special" in r.tags
             or isinstance(r.shape, VectorShape) for s in _about(
                 r.floor_tiles(), 2)}
    stairs = {s for s in open_ if _feature(level, s)}
    tries = []
    for x, y in rng.sample(spots, min(len(spots), 24)):
        laid.at(x, y)
        shape = laid.shape()
        own = shape.floor_tiles(Rect(0, 0, 0, 0))
        ring = _about(own, 1)
        if ring & stairs or ring & taken:
            continue
        tries.append((len(ring & open_), x, y, own, ring))
    for _, x, y, own, ring in sorted(tries, key=lambda t: t[:3]):
        left = open_ - ring
        parts = []
        while left:
            part = _reach(left, min(left))
            left -= part
            parts.append(part)
        small = [p for p in parts if len(p) < LEAST_PART and not p & stairs
                 and not p & taken]
        parts = [p for p in parts if p not in small]
        if not parts or sum(map(len, parts)) < LEAST_CAVE:
            continue
        ways = [_way(level, own, ring, part, rng) for part in parts]
        if None in ways:
            continue
        laid.at(x, y)
        _put(level, laid, ring, set().union(*small), ways)
        return True
    return False


def _about(squares: set[Square], far: int) -> set[Square]:
    return {(x + i, y + j) for x, y in squares
            for i in range(-far, far + 1) for j in range(-far, far + 1)}


def _way(level: Level, own: set[Square], ring: set[Square],
         part: set[Square], rng: random.Random) -> list[Square] | None:
    """A straight way from the room to a part of the cave; its first
    square is that of the door."""
    found = []
    for x, y in sorted(own):
        for dx, dy in SIDES.values():
            door = (x + dx, y + dy)
            if door in own:
                continue
            # The wall goes on at both sides of the door.
            if any((door[0] + s * dy, door[1] + s * dx) in own | part
                   for s in (-1, 1)):
                continue
            way = [door]
            while len(way) <= LONGEST_WAY and way[-1] not in part:
                way.append((way[-1][0] + dx, way[-1][1] + dy))
            if way[-1] in part and not own & set(way) and all(
                    s not in ring for s in way[1:]):
                found.append(way[:-1])
    if not found:
        return None
    least = min(map(len, found))
    return rng.choice([w for w in found if len(w) <= least + 1])


def _put(level: Level, laid: Laid, ring: set[Square], fill: set[Square],
         ways: list[list[Square]]) -> None:
    shape = laid.shape()
    own = shape.floor_tiles(Rect(0, 0, 0, 0))
    gone = ring | fill
    for s in gone:
        level.set_tile(*s, Tile(
            Terrain.FLOOR if s in own else Terrain.WALL))
    for room in list(level.rooms):
        tiles = room.floor_tiles()
        if tiles & gone:
            room.shape = type(room.shape)(tiles - gone)
            if tiles <= gone:
                level.rooms.remove(room)
    room = Room(f"special_{len(level.rooms) + 1}", bounds(shape), shape)
    for way in ways:
        for s in way:
            level.set_tile(*s, Tile(
                Terrain.FLOOR, surface_type=SurfaceType.CORRIDOR))
        (x, y) = way[0]
        side = next(side for side, (dx, dy) in SIDES.items()
                    if (x + dx, y + dy) in own)
        door = level.tile_at(x, y)
        door.feature, door.door_side = "door_closed", side
        for s in _about(set(way), 1):
            tile = level.tile_at(*s)
            if tile is not None and tile.terrain is Terrain.VOID:
                level.set_tile(*s, Tile(Terrain.WALL))
    level.rooms.append(room)


def _holds(node: _Node | None, taken: dict[int, Laid]) -> bool:
    return node is not None and (
        id(node) in taken or _holds(node.left, taken)
        or _holds(node.right, taken))


def standing(room: Room) -> Square:
    """A square of the room, the nearest to its middle."""
    cx, cy = room.rect.center
    floor = room.floor_tiles()
    if (cx, cy) in floor:
        return cx, cy
    return min(floor, key=lambda s: (
        (s[0] - cx) ** 2 + (s[1] - cy) ** 2, s[1], s[0]))


# ── Their insides ────────────────────────────────────────────

def finish(level: Level, special: dict[int, Laid], rng_seed: object) -> None:
    """Do the inside of the special rooms, by their index in the level."""
    for index, laid in special.items():
        rng = random.Random(f"{rng_seed}:special:{index}")
        _finish(level, level.rooms[index], laid, rng)


def _finish(level: Level, room: Room, laid: Laid,
            rng: random.Random) -> None:
    plan, turn = laid.room, laid.turn
    room.tags += ["special", laid.kind]
    room.called = f"special_room.{laid.kind}"
    room.floor, room.wear = plan.floor, plan.wear
    room.seal = plan.seal
    shape: VectorShape = room.shape
    whole = shape.floor_tiles(room.rect)
    ways = _fit_to_ways(level, shape, whole)
    outline = shape.polygon

    # Rooms within it take their part.
    own = set(whole)
    inner: list[tuple[Chamber, Room]] = []
    for n, (chamber, drawn) in enumerate(zip(plan.chambers, laid.chambers)):
        part = orient(turn.shape(drawn))
        squares = {s for s in own if part.contains(
            Point(s[0] + 0.5, s[1] + 0.5))}
        outline = outline.difference(part)
        own -= squares
        within = VectorShape(squares, part)
        inner.append((chamber, Room(
            f"{room.id}.{n + 1}", bounds(within), within,
            tags=["special", "chamber"], floor=chamber.floor,
            walls=chamber.walls)))
    if outline.geom_type != "Polygon":
        outline = max(outline.geoms, key=lambda g: g.area)
    room.shape = VectorShape(own, orient(outline))
    level.rooms += [r for _, r in inner]
    for chamber, within in inner:
        _hang_door(level, room, within, chamber, turn.point(*chamber.door))
    _wall_in(level, room)
    for _, within in inner:
        _wall_in(level, within)

    keep = ways | {s for s in own if any(
        "door" in (_feature(level, (s[0] + dx, s[1] + dy)))
        for dx, dy in SIDES.values())}
    _flood(level, room, plan, turn, keep)
    level.runs += [
        Run(run.kind, [turn.point(*p) for p in run.points], run.width)
        for words in plan.runs for run in parse_runs(words)]
    # (cut to the room here: a chamber keeps its own floor)
    level.inlays += [
        Inlay(floor, turn.shape(parse_inlay(floor, shapes).polygon
                                ).intersection(room.shape.polygon))
        for floor, shapes in plan.inlays]

    _fill(level, room, plan, laid, keep, rng)
    _rocks(level, plan, turn, rng)
    for chamber, within in inner:
        door = {s for s in within.floor_tiles() if _feature(level, s)}
        near = {(x + dx, y + dy) for x, y in door
                for dx, dy in SIDES.values()}
        _fill(level, within, chamber, laid, door | near, rng)


def _feature(level: Level, at: Square) -> str:
    tile = level.tile_at(*at)
    return (tile.feature or "") if tile else ""


def _fit_to_ways(level: Level, shape: VectorShape,
                 squares: set[Square]) -> set[Square]:
    """Reach out to the doors: a square of the room beside one is all
    floor, so that the wall there is straight and on its line."""
    ways, beyond = set(), []
    for x, y in squares:
        for dx, dy in SIDES.values():
            tile = level.tile_at(x + dx, y + dy)
            if (x + dx, y + dy) not in squares and tile is not None and (
                    "door" in (tile.feature or "")
                    or tile.surface_type is SurfaceType.CORRIDOR):
                ways.add((x, y))
                beyond.append(box(x + dx, y + dy, x + dx + 1, y + dy + 1))
    if ways:
        fitted = unary_union(
            [shape.polygon] + [box(x, y, x + 1, y + 1) for x, y in ways]
        ).difference(unary_union(beyond))
        if fitted.geom_type != "Polygon":
            fitted = max(fitted.geoms, key=lambda g: g.area)
        shape.polygon = orient(fitted)
    return ways


def _hang_door(level: Level, room: Room, within: Room, chamber: Chamber,
               at: tuple[float, float]) -> None:
    wall = within.shape.polygon.boundary.intersection(
        room.shape.polygon.buffer(0.02))
    _, spot = nearest(Point(at), wall)
    cut, middle = chord(pieces_of(wall), spot, 1.0)
    outside = room.floor_tiles()

    def far(edge: tuple[Square, str]) -> float:
        (x, y), side = edge
        dx, dy = SIDES[side]
        return math.hypot(x + 0.5 + dx / 2 - middle.x,
                          y + 0.5 + dy / 2 - middle.y)

    here, side = min((
        ((x, y), side) for x, y in sorted(within.floor_tiles())
        for side, (dx, dy) in SIDES.items() if (x + dx, y + dy) in outside),
        key=far)
    tile = level.tile_at(*here)
    tile.feature, tile.door_side = chamber.shut, side
    secret = chamber.shut == "door_secret"
    tile.door_style = chamber.style
    within.shape.cuts.append((*cut, "secret" if secret else chamber.style))
    room.shape.cuts.append((*cut, "secret" if secret else ""))


def _wall_in(level: Level, room: Room) -> None:
    """Edges between squares with a wall between them: those of two
    rooms, and of one that has a thin wall in it."""
    squares = room.floor_tiles()
    clear = prep(room.shape.polygon.buffer(0.05))
    others = {s for r in level.rooms if r is not room
              and "special" in r.tags for s in r.floor_tiles()}
    for x, y in squares:
        for dx, dy in SIDES.values():
            near = (x + dx, y + dy)
            if near in others or near in squares and not clear.covers(
                    LineString([(x + 0.5, y + 0.5),
                                (near[0] + 0.5, near[1] + 0.5)])):
                level.interior_edges.add(edge_between((x, y), near))
    # A thin wall may leave a square with no way to the rest.
    parts = _parts(level, squares)
    main = max(parts, key=len)
    for part in parts:
        if part is main or not part:
            continue
        if len(part) <= 2 and not any(_feature(level, s) for s in part):
            room.shape = VectorShape(
                room.floor_tiles() - part, room.shape.polygon,
                room.shape.cuts)
            for s in part:
                level.set_tile(*s, Tile(Terrain.WALL))
            continue
        for x, y in part:       # open up, wherever they touch
            for dx, dy in SIDES.values():
                if (x + dx, y + dy) in main:
                    level.interior_edges.discard(
                        edge_between((x, y), (x + dx, y + dy)))


def _parts(level: Level, squares: set[Square]) -> list[set[Square]]:
    """The squares by those that can be walked between."""
    left, parts = set(squares), []
    while left:
        start = min(left)
        seen, todo = {start}, [start]
        while todo:
            at = todo.pop()
            for dx, dy in SIDES.values():
                near = (at[0] + dx, at[1] + dy)
                if near in left and near not in seen and (
                        edge_between(at, near) not in level.interior_edges):
                    seen.add(near)
                    todo.append(near)
        left -= seen
        parts.append(seen)
    return parts


# ── Pools ────────────────────────────────────────────────────

def _flood(level: Level, room: Room, plan: SpecialRoom, turn: Turn,
           keep: set[Square]) -> None:
    own = room.floor_tiles()
    dry = unary_union([turn.shape(parse_shapes(plan.bridges))]
                      if plan.bridges else [])
    for kind, shapes in plan.pools:
        shore = turn.shape(parse_shapes(shapes)).intersection(
            room.shape.polygon)
        # No shore reaches a door.
        shore = shore.difference(unary_union(
            [box(x - 0.1, y - 0.1, x + 1.1, y + 1.1) for x, y in keep]))
        inside = {(x, y) for x, y in own - keep
                  if shore.contains(Point(x + 0.5, y + 0.5))}
        over = {(x, y) for x, y in inside
                if dry.contains(Point(x + 0.5, y + 0.5))}
        wet = inside - over
        if not wet:
            continue
        if kind != "water":
            over |= _crossings(level, own, wet)
            wet -= over
        for s in wet:
            level.tile_at(*s).terrain = TERRAINS[kind]
        level.pools += [
            Pool(kind, orient(p)) for p in getattr(shore, "geoms", (shore,))
            if p.geom_type == "Polygon" and p.area > 0.2]
        _span(level, over, kind, room.id)


def _rocks(level: Level, plan: SpecialRoom, turn: Turn,
           rng: random.Random) -> None:
    """A chest on each rock that a hole has in it."""
    for spot in plan.rocks:
        at = turn.square(spot)
        if not level.tile_at(*at).is_hole:
            continue            # (a way to a door went over it)
        chest_on_a_rock(level, at, rng)
        middle = Point(at[0] + 0.5, at[1] + 0.5)
        for pool in level.pools:
            if pool.polygon.contains(middle):
                pool.polygon = orient(
                    pool.polygon.difference(middle.buffer(ROCK)))


def _crossings(level: Level, own: set[Square],
               wet: set[Square]) -> set[Square]:
    """Squares to go over so that all the dry ones are joined."""
    over: set[Square] = set()
    while True:
        parts = _parts(level, own - (wet - over))
        if len(parts) < 2:
            return over
        first = max(parts, key=len)
        before: dict[Square, Square | None] = dict.fromkeys(sorted(first))
        todo = deque(before)
        while todo:
            at = todo.popleft()
            if at not in first and at not in wet - over:
                while at is not None:
                    if at in wet:
                        over.add(at)
                    at = before[at]
                break
            for dx, dy in SIDES.values():
                near = (at[0] + dx, at[1] + dy)
                if near in own and near not in before and (
                        edge_between(at, near) not in level.interior_edges):
                    before[near] = at
                    todo.append(near)
        else:
            return over         # (walls keep them apart, not the pool)


def _span(level: Level, over: set[Square], pool: str, name: str) -> None:
    """A bridge over each line of squares, as broad as they are."""
    left = set(over)
    runs: list[tuple[Square, int, int]] = []    # from, how far, how broad
    while left:
        x, y = min(left)
        wide = high = 1
        while wide < LONGEST and (x + wide, y) in left:
            wide += 1
        while high < LONGEST and all(
                (x + i, y + high) in left for i in range(wide)):
            high += 1
        left -= {(x + i, y + j) for i in range(wide) for j in range(high)}
        runs.append(((x, y), wide, high))
    beside = [{(x + i, y + j) for i in range(-1, wide + 1)
               for j in range(-1, high + 1)} for (x, y), wide, high in runs]
    meet = any((x + i, y + j) in around
               for n, ((x, y), wide, high) in enumerate(runs)
               for i in range(wide) for j in range(high)
               for m, around in enumerate(beside) if m != n)
    thing = over_pool(f"{level.id}:{name}", pool, meet) if runs else ""
    for (x, y), wide, high in runs:
        i, j = (wide - 1) // 2, (high - 1) // 2
        # The way goes along the longer side; one square, from dry to dry.
        along = wide > high or wide == high and all(
            level.tile_at(i, y).terrain is Terrain.FLOOR
            for i in (x - 1, x + wide))
        level.decor.append(Decor(
            thing, x + i, y + j, facing="south" if along else "east",
            dx=(wide - 1) / 2 - i, dy=(high - 1) / 2 - j,
            long=wide if along else high, deep=high if along else wide))


# ── Things, treasure and whoever is there ────────────────────

def _fill(level: Level, room: Room, plan: SpecialRoom | Chamber, laid: Laid,
          keep: set[Square], rng: random.Random) -> None:
    own = room.floor_tiles()
    turn = laid.turn
    # The words are about the plan, before it was turned.
    back = {turn.square(s): s for s in laid.squares}
    squares = {back[s] for s in own
               if s in back and level.tile_at(*s).terrain is Terrain.FLOOR}
    wet = {back[s] for s in own if s in back} - squares
    if not squares:
        return
    # Squares cut by a wall are for what the words put there.
    clear = prep(room.shape.polygon.buffer(-0.12))
    cut = {back[s] for s in own if s in back and not clear.covers(
        box(s[0] + 0.15, s[1] + 0.15, s[0] + 0.85, s[1] + 0.85))}
    floor = Floor(squares | wet,
                  {back[s] for s in keep if s in back} | wet | cut)
    if isinstance(plan, Chamber):
        middle = laid.chambers[laid.room.chambers.index(plan)].centroid
        floor.middle = (middle.x, middle.y)
    solid: set[Square] = set()
    for words in plan.things:
        phrase = parse_phrase(words)
        try:
            placed = place(phrase, floor, rng)
        except PlacingError:
            continue
        for thing in placed:
            stands = turn.decor(thing)
            under = covered(stands)
            if THINGS[thing.thing].solid:
                # Never before a door, and not in a wall or the water.
                if under & keep or any(
                        level.tile_at(*s) is None
                        or level.tile_at(*s).terrain is not Terrain.FLOOR
                        for s in under):
                    continue
                solid |= under
            level.decor.append(stands)

    free = sorted(s for s in own - solid - keep
                  if level.tile_at(*s).terrain is Terrain.FLOOR
                  and not level.tile_at(*s).feature)
    rng.shuffle(free)
    for what in plan.loot:
        if free:
            level.entities.append(_treasure(level, what, free.pop(), rng))
    if isinstance(plan, Chamber) and plan.prisoner and free:
        level.entities.append(EntityPlacement(
            "creature", "adventurer", *free.pop(),
            {"adventurer_level": max(1, level.depth // 2)}))
    for creature in _guards(level, plan.guards, rng):
        if free:
            x, y = free.pop()
            level.entities.append(EntityPlacement("creature", creature, x, y))


def _treasure(level: Level, what: str, at: Square,
              rng: random.Random) -> EntityPlacement:
    from nhc.dungeon.populator import ITEM_POOLS

    x, y = at
    if what == "gold":
        return EntityPlacement("item", "gold", x, y, {
            "gold_dice": f"{3 + level.depth}d10"})
    if what == "chest":
        return EntityPlacement("feature", "chest", x, y)
    if what == "gem":
        stones = ["gem_garnet", "gem_amethyst", "gem_topaz", "gem_opal",
                  "gem_ruby", "gem_emerald", "gem_sapphire", "gem_diamond"]
        what = rng.choice(stones[:3 + level.depth])
    elif what == "arms":
        what = rng.choice(
            ["sword", "shield", "helmet", "mace", "axe"]
            + (["sword_plus_1", "shield_plus_1"] if level.depth > 3 else []))
    elif what == "prize":
        # As good as what lies about on the floor below, and no food.
        pool = [(i, w) for i, w in ITEM_POOLS[min(4, level.depth + 1)]
                if i.startswith(("scroll_", "wand_", "ring_", "potion_"))
                or "_plus_" in i]
        what = rng.choices([i for i, _ in pool], [w for _, w in pool])[0]
    return EntityPlacement("item", what, x, y)


def _guards(level: Level, count: int, rng: random.Random) -> list[str]:
    """A band of the kind that the floor has."""
    from nhc.dungeon.populator import CREATURE_POOLS, CRYPT_CREATURE_POOL

    if not count:
        return []
    pool = (CRYPT_CREATURE_POOL if level.metadata.theme == "crypt"
            else CREATURE_POOLS[min(max(1, level.depth), 4)])
    kind = rng.choices([c for c, _ in pool], [w for _, w in pool])[0]
    return [kind] * rng.randint((count + 1) // 2, count)
