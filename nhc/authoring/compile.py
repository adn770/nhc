"""From a checked place to the ``Level`` the game and the painter know.

Whatever an author leaves open is rolled with a seed of its own,
derived from the place's seed and the element's path, so that adding a
room does not reshuffle the others.
"""

from __future__ import annotations

import copy
import math
import random
from collections import deque
from dataclasses import dataclass, field

from shapely import affinity
from shapely.geometry import Point

from nhc.authoring.bestiary import find_creature
from nhc.authoring.deck import build_deck
from nhc.authoring.indoors import build_indoors, parse_stairs
from nhc.authoring.outdoors import beyond_the_rim, build_outdoors, scenery
from nhc.authoring.place import (
    TELEPORTERS, DoorSpec, LevelSpec, MarkSpec, Place, RoomSpec, ThingSpec,
    Words,
)
from nhc.authoring.plan import (
    DOORS, DOWN, MOUTH, PASSAGE, RUBBLE, TRAP, UP, WATER, Plan, PlanRoom,
    neighbours, patches,
)
from nhc.authoring.problems import PlaceError, Problem
from nhc.dungeon.furnish import furnish_room, reserved_squares
from nhc.dungeon.generators._walls import _build_walls
from nhc.dungeon.generators.cellular import CaveShape
from nhc.dungeon.model import (
    _HYBRID_PRESETS,
    Corridor, Decor, EntityPlacement, GroundPatch, Inlay, Level, LevelMetadata,
    PolygonShape,
    Rect, RectShape, Room, RoomShape, Run, SurfaceType, Terrain, Tile,
    VectorShape, canonicalize, edge_between, shape_from_type,
)
from nhc.dungeon.placing import (
    LONGEST, SIDES, Floor, PlacingError, Square, covered, place,
)
from nhc.dungeon.room_types import ROOM_PAINTERS, dress_room
from nhc.rendering.surfaces import WILD
from nhc.rendering.things import THINGS
from nhc.sites._site import Site

# Squares of rock around the plan, so the hatching is not cut short.
MARGIN = 3

_SMOOTH = (
    "octagon", "circle", "pill", "cross",
    "l_shape_nw", "l_shape_ne", "l_shape_sw", "l_shape_se",
    "temple_n", "temple_s", "temple_e", "temple_w",
    # (the presets with a hexagon name a shape that does not exist)
    *(n for n in _HYBRID_PRESETS if "hex" not in n),
)

_STATES = {"open": "door_open", "closed": "door_closed",
           "locked": "door_locked", "secret": "door_secret"}


@dataclass
class Label:
    """A room's number, for a map. In squares, from the level's corner."""

    text: str
    x: float
    y: float
    name: Words = field(default_factory=Words)


@dataclass
class CompiledLevel:
    level: Level
    spec: LevelSpec
    labels: list[Label] = field(default_factory=list)
    # Room number → the rooms its ways out lead to; "<" and ">" for
    # stairs, "" for a passage that leaves the plan.
    exits: dict[str, list[str]] = field(default_factory=dict)
    stairs: dict[str, list[Square]] = field(default_factory=dict)
    # Placements an indifferent player should not see on their map.
    hidden: list[Decor] = field(default_factory=list)
    # The building around an indoor floor, or the place outdoors.
    site: Site | None = None
    problems: list[Problem] = field(default_factory=list)
    # What has a letter beside it on the map.
    tagged: list[tuple[str, Decor]] = field(default_factory=list)

    def way_in(self) -> Square:
        """Where a party starts: inside the entrance of a building, at
        the stairs up, or in the first room."""
        if self.spec.entrance:
            for x, y, tile in self.level.iter_world():
                if (tile.door_side == self.spec.entrance
                        and "door" in (tile.feature or "")):
                    dx, dy = SIDES[tile.door_side]
                    beyond = self.level.tile_at(x + dx, y + dy)
                    if beyond.terrain is not Terrain.FLOOR:
                        return x - dx, y - dy
        if self.stairs.get(UP):
            return self.stairs[UP][0]
        room = self.level.rooms[0]
        cx, cy = room.rect.center
        return min(room.floor_tiles(), key=lambda s: (
            abs(s[0] - cx) + abs(s[1] - cy), s))


def _rng(*path: object) -> random.Random:
    return random.Random(":".join(str(p) for p in path))


def compile_level(
    place: Place, level_id: str = "", lang: str = "ca",
) -> CompiledLevel:
    """Build one level of a place (the first when not named)."""
    level_id = level_id or next(iter(place.levels))
    spec = place.levels[level_id]
    plan = spec.plan
    problems: list[Problem] = []
    # Depth counts the levels that are walked; a map of the outdoors
    # among them would leave a gap for the generator to fill.
    walked = [k for k, s in place.levels.items() if s.outdoors is None]
    depth = walked.index(level_id) + 1 if level_id in walked else 0
    width, height = plan.width, plan.height
    if spec.footprint:
        width, height = spec.footprint[1:]
    if spec.deck:
        width, height = spec.deck.size()
    level = Level.create_empty(
        id=f"{place.id}.{level_id}",
        name=spec.name.in_language(lang) or level_id, depth=depth,
        width=width + 2 * MARGIN, height=height + 2 * MARGIN)
    level.metadata = LevelMetadata(
        theme="cave" if plan.cave and spec.theme == "dungeon"
        else spec.theme, difficulty=depth,
        litter="" if spec.litter == "bones" else spec.litter)
    level.runs = [
        Run(run.kind, [(x + MARGIN, y + MARGIN) for x, y in run.points],
            run.width) for run in spec.runs]
    level.inlays = [
        Inlay(inlay.floor, affinity.translate(inlay.polygon, MARGIN, MARGIN))
        for inlay in spec.inlays]
    out = CompiledLevel(level, spec, problems=problems)
    if spec.outdoors is not None:
        _build_site(place, out, problems)
        return _checked(place, out, problems)
    if spec.footprint:
        spec = out.spec = _floor_of_a_building(
            place, out, problems, lang)
        plan = spec.plan
    elif spec.deck:
        spec = out.spec = _floor_of_a_ship(place, out, problems, lang)
        plan = spec.plan
    else:
        _lay_squares(level, plan)
        _lay_rooms(level, spec, problems, lang)
    _hang_doors(level, spec, problems)
    inside = bool(spec.footprint or spec.deck)
    if not inside:
        _build_walls(level)
    out.stairs = {UP: [], DOWN: []}
    for x, y, tile in level.iter_world():
        if tile.feature in ("stairs_up", "stairs_down"):
            mark = UP if tile.feature == "stairs_up" else DOWN
            out.stairs[mark].append((x, y))
            if mark in spec.stairs and not inside:
                level.stair_looks[x, y] = parse_stairs(
                    spec.stairs[mark])[0]
    out.exits = (_indoor_exits(level) if inside
                 else find_exits(plan))
    for room in level.rooms:
        room.connections = [e for e in out.exits.get(room.id, [])
                            if e not in (UP, DOWN, "")]
        if any(s in room.floor_tiles() for s in out.stairs[UP]):
            room.tags.append("entry")
    tagged = _fill_rooms(place, out, problems, lang)
    _join_teleporters(level, tagged)
    out.tagged = tagged
    if spec.deck:
        _number_decks(level, spec, [_beside(d) for _, d in tagged])
    out.labels = [
        Label(p.id, p.label[0] + MARGIN + 0.5, p.label[1] + MARGIN + 0.5,
              spec.rooms[p.id].name if p.id in spec.rooms else Words())
        for p in plan.rooms if p.numbered]
    if spec.footprint and not spec.drawn and len(out.labels) == 1:
        out.labels = []         # a tower's floor is its one room
    # A letter goes beside its thing, to the upper right.
    out.labels += [
        Label(tag, *_beside(d)) for tag, d in tagged]
    return _checked(place, out, problems)


def _checked(place: Place, out: CompiledLevel,
             problems: list[Problem]) -> CompiledLevel:
    if any(not p.warning for p in problems):
        raise PlaceError(sorted(problems, key=lambda p: p.line),
                         place.source)
    return out


def _build_site(
    place_: Place, out: CompiledLevel, problems: list[Problem],
) -> None:
    """An outdoor plan: its ground, buildings, things and numbers."""
    level, spec = out.level, out.spec
    plan = spec.plan
    out.site = build_outdoors(level, spec, MARGIN)
    decor: list[Decor] = []
    for mark, squares in plan.marks.items():
        said = spec.marks[mark]
        if said.ground:
            first = len(level.patches)
            _lay_ground(level, said, squares)
            for patch in level.patches[first:]:
                if patch.soft:
                    patch.squares |= beyond_the_rim(
                        patch.squares, plan, MARGIN)
            continue
        if said.terrain:
            problems.append(Problem(
                spec.line, 0, f'"{mark}": no {said.terrain} outdoors yet'))
            continue
        for item in _marked(said, squares, mark, problems):
            decor.append(item)
            if said.hidden:
                out.hidden.append(item)
    numbers = {_shift(s) for p in (*plan.rooms, *plan.spots)
               for s in p.number}
    ground = {
        (x, y) for x, y, tile in level.iter_world()
        if tile.surface_type is SurfaceType.FIELD
        and MARGIN <= x < level.width - MARGIN
        and MARGIN <= y < level.height - MARGIN}
    if ground:
        fixed = numbers | {(d.x, d.y) for d in decor}
        laid = {s for p in level.patches for s in p.squares}
        built = {(x, y) for x, y, tile in level.iter_world()
                 if tile.surface_type is not SurfaceType.FIELD}
        roofs = {_shift(s) for p in plan.rooms for s in p.squares}
        whole = {(x, y) for x, y, _ in level.iter_world()
                 if MARGIN <= x < level.width - MARGIN
                 and MARGIN <= y < level.height - MARGIN}
        for i, thing in enumerate(spec.things):
            # Crowns spread: trees keep off roofs, roads and numbers.
            gap = 2 if thing.phrase.thing == "tree" else 1
            near = _around(fixed, gap) | (
                _around(built, 1) if gap > 1 else set())
            floor = Floor(ground - built, near | laid | {
                (d.x, d.y) for d in decor})
            if thing.phrase.where == "at":
                # The author's own square: on water or road as well.
                floor = Floor(whole - roofs)
                floor.x0 = floor.y0 = MARGIN
            try:
                decor.extend(place(
                    thing.phrase, floor, _rng(place_.seed, spec.id, i)))
            except PlacingError as e:
                problems.append(Problem(thing.line, 0, str(e)))
    scenery(level, decor)
    out.labels = [
        Label(p.id, p.label[0] + MARGIN + 0.5, p.label[1] + MARGIN + 0.5,
              spec.buildings[p.id].name if p.id in spec.buildings
              else Words())
        for p in (*plan.rooms, *plan.spots) if p.numbered]


def _around(squares: set[Square], gap: int) -> set[Square]:
    """The squares, and those up to ``gap`` away."""
    reach = range(-gap, gap + 1)
    return {(x + i, y + j) for x, y in squares
            for i in reach for j in reach}


def _floor_of_a_building(
    place_: Place, out: CompiledLevel, problems: list[Problem], lang: str,
) -> LevelSpec:
    """A floor given by its footprint; returns its spec with a plan."""
    level, spec = out.level, copy.copy(out.spec)
    try:
        out.site, rooms = build_indoors(
            level, spec, MARGIN, _rng(place_.seed, spec.id, "interior"))
    except PlacingError as e:
        problems.append(Problem(spec.line, 0, str(e)))
        raise PlaceError(problems, place_.source) from e
    spec.plan = Plan([], rooms=rooms)
    _finish(level, spec, lang)
    known = {r.id for r in rooms}
    for number, said in spec.rooms.items():
        if number not in known:
            problems.append(Problem(
                said.line, 0, f"room {number}: this interior has rooms "
                f"1 to {len(rooms)}"))
    return spec


def _finish(level: Level, spec: LevelSpec, lang: str) -> None:
    """What the rooms of a floor are made of, and what they say."""
    for room in level.rooms:
        said = spec.rooms.get(room.id, RoomSpec(room.id))
        room.floor = said.floor or spec.floor
        room.wear = said.wear if said.wear is not None else spec.wear
        room.tags = list(said.tags)
        room.name = said.name.in_language(lang)
        room.description = said.read.in_language(lang)


def _floor_of_a_ship(
    place_: Place, out: CompiledLevel, problems: list[Problem], lang: str,
) -> LevelSpec:
    """A deck, given by its hull; returns its spec with a plan."""
    level, spec = out.level, copy.copy(out.spec)
    try:
        rooms = build_deck(
            level, spec, MARGIN, _rng(place_.seed, spec.id, "deck"))
    except PlacingError as e:
        problems.append(Problem(spec.line, 0, str(e)))
        raise PlaceError(problems, place_.source) from e
    spec.plan = Plan([], rooms=rooms)
    _finish(level, spec, lang)
    ship = spec.deck.walls == "hull"
    for room in level.rooms:
        said = spec.rooms.get(room.id, RoomSpec(room.id))
        rock = room.id in spec.deck.outside
        room.floor = said.floor or (
            "cave" if rock else spec.floor or (
                "deck-plate" if ship else "plain"))
        room.walls = said.walls or (
            "plain" if rock else spec.walls or (
                "bulkhead" if ship else "partition"))
    return spec


def _beside(d: Decor) -> tuple[float, float]:
    """The place of a thing's letter: above it, to the right."""
    return (d.x + 0.5 + d.dx + d.size * 0.5 + 0.2,
            d.y + 0.5 + d.dy - d.size * 0.5 - 0.1)


def _number_decks(level: Level, spec: LevelSpec,
                  letters: list[tuple[float, float]]) -> None:
    """Write the number of each room where it covers nothing.

    Away from the walls and from what stands there, though no farther
    than it needs; an author's own place for it comes first.
    """
    for planned in spec.plan.rooms:
        if not planned.numbered or planned.id in spec.deck.numbers:
            continue
        room = next(r for r in level.rooms if r.id == planned.id)
        polygon = room.shape.polygon
        things = [
            (d.x + 0.5 + d.dx, d.y + 0.5 + d.dy,
             max(d.long, d.deep) * d.size / 2)
            for d in level.decor if (d.x, d.y) in planned_squares(planned)
            and not (THINGS[d.thing].flat and d.thing not in TELEPORTERS)]
        things += [(x, y, 0.6) for x, y in letters]
        things += [
            (x + 0.5 + look.dx, y + 0.5 + look.dy, look.size / 2)
            for (x, y), look in level.stair_looks.items()
            if (x, y) in planned_squares(planned)]
        home = (planned.label[0] + MARGIN + 0.5, planned.label[1] + MARGIN + 0.5)

        def airy(at: tuple[float, float]) -> tuple[float, float]:
            spot = Point(at)
            air = [polygon.boundary.distance(spot)] + [
                math.dist(at, (x, y)) - r for x, y, r in things]
            return round(min(0.95, *air), 2), -math.dist(at, home)

        x0, y0, x1, y1 = polygon.bounds
        spots = [home] + [
            (x0 + i / 4, y0 + j / 4)
            for i in range(round((x1 - x0) * 4) + 1)
            for j in range(round((y1 - y0) * 4) + 1)]
        x, y = max((s for s in spots if polygon.contains(Point(s))), key=airy)
        planned.label = (x - MARGIN - 0.5, y - MARGIN - 0.5)


def _pads(tagged: list[tuple[str, Decor]]) -> dict[str, list[Square]]:
    """Where the teleporters of each letter are."""
    out: dict[str, list[Square]] = {}
    for tag, d in tagged:
        if d.thing in TELEPORTERS:
            out.setdefault(tag, []).append((d.x, d.y))
    return out


def _join_levels(levels: list[CompiledLevel]) -> None:
    """Teleporters whose other end is on another level."""
    ends: dict[str, list[tuple[Level, Square]]] = {}
    for compiled in levels:
        for tag, spots in _pads(compiled.tagged).items():
            ends.setdefault(tag, []).extend(
                (compiled.level, at) for at in spots)
    for pair in ends.values():
        if len(pair) != 2 or pair[0][0] is pair[1][0]:
            continue
        for (level, at), (other, there) in (pair, pair[::-1]):
            level.tile_at(*at).feature = "teleporter_pad"
            level.teleporter_depths[at] = other.depth
            level.stair_targets[at] = there


def planned_squares(planned: PlanRoom) -> set[Square]:
    return {_shift(s) for s in planned.squares}


def _join_teleporters(
    level: Level, tagged: list[tuple[str, Decor]],
) -> None:
    """Two on the same level take who steps on one to the other."""
    for spots in _pads(tagged).values():
        if len(spots) == 2:
            for a, b in (spots, spots[::-1]):
                level.teleporter_pairs[a] = b
                level.tile_at(*a).feature = "teleporter_pad"


def compile_place(place: Place, lang: str = "ca") -> list[CompiledLevel]:
    """Every level of a place, from the top down, their stairs joined.

    ``links`` says which stairs meet which. Where it says nothing, the
    stairs down of a level meet the stairs up of the next in reading
    order.
    """
    levels = [compile_level(place, level_id, lang)
              for level_id in place.levels]
    # Outdoor plans have no stairs: those of the levels on either side
    # of one meet each other.
    walked = [c for c in levels if c.spec.outdoors is None]
    order = [c.spec.id for c in walked]
    _join_levels(walked)
    for i, upper in enumerate(walked[:-1]):
        lower = walked[i + 1]
        down, up = upper.stairs[DOWN], lower.stairs[UP]
        for a, b in zip(down, up):
            upper.level.stair_targets[a] = b
            lower.level.stair_targets[b] = a
        if len(down) != len(up):
            upper.problems.append(Problem(
                0, 0, f'"{order[i]}" has {len(down)} stairs down and '
                f'"{order[i + 1]}" {len(up)} up', warning=True))
    for i, compiled in enumerate(walked):
        for mark, target in compiled.spec.links.items():
            other = target.partition(".")[0]
            step = 1 if mark == DOWN else -1
            if order.index(other) != i + step:
                compiled.problems.append(Problem(
                    compiled.spec.line, 0,
                    f'"{order[i]}" links "{mark}" to "{other}", which is '
                    f'not the next level {"down" if step > 0 else "up"}; '
                    "the game walks them in the order of the file",
                    warning=True))
    return levels


def _shift(s: Square) -> Square:
    return s[0] + MARGIN, s[1] + MARGIN


def _lay_squares(level: Level, plan: Plan) -> None:
    for square, mark in plan.squares.items():
        tile = Tile(Terrain.FLOOR)
        if mark == PASSAGE or mark in DOORS:
            tile.surface_type = SurfaceType.CORRIDOR
        if mark in DOORS:
            tile.feature = DOORS[mark]
        elif mark == WATER:
            tile.terrain = Terrain.WATER
        elif mark in (UP, DOWN):
            tile.feature = "stairs_up" if mark == UP else "stairs_down"
        x, y = _shift(square)
        level.set_tile(x, y, tile)
        if mark == RUBBLE:
            level.decor.append(Decor("rubble", x, y))
        elif mark == TRAP:
            level.entities.append(EntityPlacement(
                "feature", "trap_pit", x, y, {"hidden": True}))
    level.mouths = [(*_shift(s), side) for s, side in plan.mouths]
    # Stairs that end a passage are part of it.
    owned = {s for r in plan.rooms for s in r.squares}
    for square, mark in plan.squares.items():
        if mark in (UP, DOWN) and square not in owned:
            level.tile_at(*_shift(square)).surface_type = (
                SurfaceType.CORRIDOR)
    # Passages, for whoever wants to walk them.
    for i, path in enumerate(_passages(plan)):
        level.corridors.append(Corridor(
            f"passage-{i + 1}", [_shift(s) for s in sorted(path)],
            sorted(_rooms_beside(plan, path))))


def recognise_shape(squares: set[Square], rect: Rect) -> RoomShape:
    """The regular shape these squares are, or a polygon of them."""
    if len(squares) == rect.width * rect.height:
        return RectShape()
    for name in _SMOOTH:
        shape = shape_from_type(name)
        if shape.floor_tiles(rect) == squares:
            return shape
    return PolygonShape(squares)


def _lay_rooms(
    level: Level, spec: LevelSpec, problems: list[Problem], lang: str,
) -> None:
    for planned in spec.plan.rooms:
        squares = {_shift(s) for s in planned.squares}
        xs, ys = [x for x, _ in squares], [y for _, y in squares]
        rect = Rect(min(xs), min(ys), max(xs) - min(xs) + 1,
                    max(ys) - min(ys) + 1)
        said = spec.rooms.get(planned.id, RoomSpec(planned.id))
        if said.cave or spec.plan.cave and not said.shape:
            shape: RoomShape = CaveShape(squares)
        elif said.shape == "polygon":
            shape = PolygonShape(squares)
        elif said.shape:
            shape = shape_from_type(said.shape)
            amiss = len(shape.floor_tiles(rect) ^ squares)
            if amiss:
                problems.append(Problem(
                    said.line, 0, f"room {planned.id} is not a "
                    f"{said.shape}: {amiss} squares of its "
                    f"{rect.width}x{rect.height} differ"))
        else:
            shape = recognise_shape(squares, rect)
        level.rooms.append(Room(
            planned.id, rect, shape, tags=list(said.tags),
            description=said.read.in_language(lang),
            name=said.name.in_language(lang),
            floor=said.floor or spec.floor,
            walls=said.walls or ("" if spec.plan.cave else spec.walls),
            wear=said.wear if said.wear is not None else spec.wear))


# ── Ways between rooms ─────────────────────────────────────────


def _passages(plan: Plan) -> list[set[Square]]:
    """Connected passages, doors and stairs that end them included."""
    owned = {s for r in plan.rooms for s in r.squares}
    left = {s for s in plan.squares if s not in owned}
    out = []
    while left:
        start = min(left, key=lambda s: (s[1], s[0]))
        left.discard(start)
        path, todo = {start}, deque([start])
        while todo:
            for near in neighbours(todo.popleft()):
                if near in left:
                    left.discard(near)
                    path.add(near)
                    todo.append(near)
        out.append(path)
    return out


def _rooms_beside(plan: Plan, path: set[Square]) -> set[str]:
    owner = {s: r.id for r in plan.rooms for s in r.squares}
    return {owner[n] for s in path for n in neighbours(s) if n in owner}


def find_exits(plan: Plan) -> dict[str, list[str]]:
    """Where each room leads, by its doors, passages and stairs."""
    ways: dict[str, set[str]] = {r.id: set() for r in plan.rooms}
    for path in _passages(plan):
        beside = _rooms_beside(plan, path)
        stairs = {plan.squares[s] for s in path
                  if plan.squares[s] in (UP, DOWN)}
        for room in beside:
            ways[room] |= (beside - {room}) | stairs
            if len(beside) == 1 and not stairs:
                ways[room].add("")
    for room in plan.rooms:
        ways[room.id] |= {plan.squares[s] for s in room.squares
                          if plan.squares[s] in (UP, DOWN)}
        if any(plan.squares[s] == MOUTH for s in room.squares):
            ways[room.id].add("")
        # Parts of one cavern touch without a passage.
        for other in plan.rooms:
            if other is not room and any(
                    n in other.squares
                    for s in room.squares for n in neighbours(s)):
                ways[room.id].add(other.id)
    return {room: sorted(out, key=lambda n: (not n.isdigit(), len(n), n))
            for room, out in ways.items()}


def _indoor_exits(level: Level) -> dict[str, list[str]]:
    """Ways between the rooms of a building floor.

    Its walls are the edges between squares, open where a door hangs;
    halls belong to no room and are walked through.
    """
    owner = {s: r.id for r in level.rooms for s in r.floor_tiles()}

    def steps(at: Square):
        for near in neighbours(at):
            tile = level.tile_at(*near)
            if tile is None or tile.terrain is not Terrain.FLOOR:
                continue
            edge = edge_between(at, near)
            doors = {
                canonicalize(*s, level.tile_at(*s).door_side)
                for s in (at, near)
                if "door" in (level.tile_at(*s).feature or "")
                and level.tile_at(*s).door_side}
            if edge not in level.interior_edges or edge in doors:
                yield near

    ways: dict[str, set[str]] = {}
    for room in level.rooms:
        seen = set(room.floor_tiles())
        todo = list(seen)
        found: set[str] = set()
        while todo:
            for near in steps(todo.pop()):
                if near in seen:
                    continue
                seen.add(near)
                if near in owner:
                    found.add(owner[near])
                else:
                    todo.append(near)
        for x, y in room.floor_tiles():
            tile = level.tile_at(x, y)
            if tile.feature in ("stairs_up", "stairs_down"):
                found.add(UP if tile.feature == "stairs_up" else DOWN)
            elif "door" in (tile.feature or "") and tile.door_side:
                dx, dy = SIDES[tile.door_side]
                beyond = level.tile_at(x + dx, y + dy)
                if beyond is None or beyond.terrain is not Terrain.FLOOR:
                    found.add("")       # the way out
        ways[room.id] = found - {room.id}
    return {room: sorted(out, key=lambda n: (not n.isdigit(), len(n), n))
            for room, out in ways.items()}


def _hang_doors(
    level: Level, spec: LevelSpec, problems: list[Problem],
) -> None:
    plan = spec.plan
    joins = {
        s: _rooms_beside(plan, path)
        for path in _passages(plan) for s in path}
    used: set[tuple[str, str]] = set()
    for door in plan.doors:
        tile = level.tile_at(*_shift(door.at))
        tile.door_side = door.side
        said: list[DoorSpec] = [spec.default_door]
        for pair, detail in spec.doors.items():
            if door.joins[0] in pair and set(pair) <= joins[door.at]:
                said.append(detail)
                used.add(pair)
        for detail in said:
            if detail.style:
                tile.door_style = detail.style
            if detail.state:
                tile.feature = _STATES[detail.state]
    for pair, detail in spec.doors.items():
        if pair not in used:
            problems.append(Problem(
                detail.line, 0,
                f"no door joins rooms {pair[0]} and {pair[1]}"))


# ── What is in the rooms ───────────────────────────────────────


def _lay_ground(
    level: Level, said: MarkSpec, squares: list[Square],
) -> None:
    """Patches of ground where a mark is. Rows of crops run along the
    field, or the way the mark faces."""
    for patch in patches(set(squares)):
        xs, ys = [x for x, _ in patch], [y for _, y in patch]
        upright = (said.facing in ("north", "south") if said.facing
                   else max(ys) - min(ys) > max(xs) - min(xs))
        level.patches.append(GroundPatch(
            said.ground, {_shift(s) for s in patch}, upright,
            soft=said.ground in WILD))


def _marked(
    said: MarkSpec, squares: list[Square], mark: str,
    problems: list[Problem],
) -> list[Decor]:
    """The things of a mark: one to a square, or with ``join`` one to
    each rectangle of squares that touch."""
    def thing(at: tuple[float, float], facing: str, **extent) -> Decor:
        x, y = _shift((int(at[0]), int(at[1])))
        return Decor(said.thing, x, y, facing=facing, size=said.size,
                     dx=at[0] % 1, dy=at[1] % 1, **extent)

    if not said.join:
        return [thing(s, said.facing) for s in squares]
    out = []
    left = set(squares)
    while left:
        todo = [min(left, key=lambda s: (s[1], s[0]))]
        patch = set(todo)
        while todo:
            for near in neighbours(todo.pop()):
                if near in left and near not in patch:
                    patch.add(near)
                    todo.append(near)
        left -= patch
        xs, ys = [x for x, _ in patch], [y for _, y in patch]
        w, h = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        if w * h != len(patch) or max(w, h) > LONGEST:
            problems.append(Problem(
                0, 0, f'the "{mark}" that touch are one {said.thing}: they '
                f"have to make a rectangle, {LONGEST} squares at most"))
            continue
        span = THINGS[said.thing].span
        if span > 1 and (w, h) != (span, span):
            problems.append(Problem(
                0, 0, f'"{mark}": a {said.thing} is {span} squares each way'))
            continue
        # A thing is longest along its front unless told otherwise.
        facing = said.facing or ("east" if h > w else "")
        if facing in ("east", "west"):
            w, h = h, w
        out.append(thing(
            ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2), facing,
            long=w, deep=h))
    return out


def _describe(
    placed: list[Decor], said: ThingSpec | MarkSpec, lang: str,
) -> None:
    """Give things their text; what is kept goes in the first of them."""
    for decor in placed:
        decor.look = said.look.in_language(lang)
        decor.secret = said.hidden
    if placed and said.holds:
        placed[0].holds = tuple(
            (t.id, "") if t.kind == "item"
            else ("gold", _in_gold(t.kind, t.amount)) for t in said.holds)


def _fill_rooms(
    place_: Place, out: CompiledLevel, problems: list[Problem], lang: str,
) -> list[tuple[str, Decor]]:
    """Furnish and people the rooms; returns what has a letter."""
    level, spec = out.level, out.spec
    tagged: list[tuple[str, Decor]] = []
    for mark, squares in spec.plan.marks.items():
        said = spec.marks[mark]
        if said.ground:
            _lay_ground(level, said, squares)
            continue
        if said.terrain:
            for square in squares:
                level.tile_at(*_shift(square)).terrain = (
                    Terrain[said.terrain.upper()])
            continue
        marked = _marked(said, squares, mark, problems)
        _describe(marked, said, lang)
        for decor in marked:
            level.decor.append(decor)
            if said.hidden:
                out.hidden.append(decor)
    for room in level.rooms:
        said_room = spec.rooms.get(room.id)
        if said_room is None:
            continue
        path = (place_.seed, spec.id, room.id)
        planned = next(p for p in spec.plan.rooms if p.id == room.id)
        floor = Floor(
            room.floor_tiles(),
            reserved_squares(level, room) | {
                _shift(s) for s in planned.number}, origin=MARGIN)
        if isinstance(room.shape, VectorShape):
            # The middle of its box, that a ring and its core share.
            x0, y0, x1, y1 = room.shape.polygon.bounds
            floor.middle = ((x0 + x1) / 2, (y0 + y1) / 2)
        for i, thing in enumerate(said_room.things):
            try:
                placed = place(thing.phrase, floor, _rng(*path, "thing", i))
            except PlacingError as e:
                problems.append(Problem(
                    thing.line, 0, f"room {room.id}: {e}"))
                continue
            _describe(placed, thing, lang)
            level.decor.extend(placed)
            if thing.tag:
                tagged.extend((thing.tag, d) for d in placed)
            if thing.hidden:
                out.hidden.extend(placed)
        for kind in said_room.dress:
            if kind in ROOM_PAINTERS:
                dress_room(level, room, kind, _rng(*path, "dress", kind))
            furnish_room(level, room, kind, _rng(*path, "furnish", kind))
        _populate(level, room, said_room, path, problems)
    return tagged


_PER_GOLD = {"gold": 1, "silver": 10, "copper": 100}


def _in_gold(kind: str, amount: str) -> str:
    """Dice for the game, whose only coin is gold."""
    if not amount.isdigit():
        return amount
    return f"{max(1, int(amount) // _PER_GOLD[kind])}d1"


def _populate(
    level: Level, room: Room, said: RoomSpec, path: tuple,
    problems: list[Problem],
) -> None:
    """Creatures and treasure, on free squares away from the doors."""
    rng = _rng(*path, "population")
    taken = {(e.x, e.y) for e in level.entities}
    ways_in = reserved_squares(level, room) - {
        s for d in level.decor if not THINGS[d.thing].solid
        for s in covered(d)}
    free = sorted(
        s for s in room.floor_tiles()
        if s not in taken and s not in ways_in
        and level.tile_at(*s).terrain is Terrain.FLOOR)
    rng.shuffle(free)

    def spot() -> Square | None:
        return free.pop() if free else None

    for creature in said.creatures:
        known = find_creature(creature.id) or (
            find_creature(creature.like) if creature.like else None)
        if known is None:
            problems.append(Problem(
                creature.line, 0, f'the game has no "{creature.id}"; '
                'it is left out of play ("like:" can name a stand-in)',
                warning=True))
            continue
        for _ in range(creature.count):
            at = spot()
            if at is None:
                problems.append(Problem(
                    creature.line, 0, f"room {room.id} is too small for "
                    f"all its creatures", warning=True))
                break
            level.entities.append(EntityPlacement(
                "creature", known, *at, dict(creature.notes)))
    for treasure in said.treasure:
        at = spot()
        if at is None:
            break
        extra: dict = dict(treasure.notes)
        if treasure.kind == "item":
            level.entities.append(EntityPlacement(
                "item", treasure.id, *at, extra))
        else:
            extra["gold_dice"] = _in_gold(treasure.kind, treasure.amount)
            level.entities.append(EntityPlacement(
                "item", "gold", *at, extra))
