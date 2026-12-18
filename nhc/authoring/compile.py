"""From a checked place to the ``Level`` the game and the painter know.

Whatever an author leaves open is rolled with a seed of its own,
derived from the place's seed and the element's path, so that adding a
room does not reshuffle the others.
"""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field

from nhc.authoring.bestiary import find_creature
from nhc.authoring.place import (
    DoorSpec, LevelSpec, Place, RoomSpec, Words,
)
from nhc.authoring.plan import (
    DOORS, DOWN, PASSAGE, RUBBLE, TRAP, UP, WATER, Plan, PlanRoom,
    neighbours,
)
from nhc.authoring.problems import PlaceError, Problem
from nhc.dungeon.furnish import furnish_room, reserved_squares
from nhc.dungeon.generators._walls import _build_walls
from nhc.dungeon.generators.cellular import CaveShape
from nhc.dungeon.model import (
    Corridor, Decor, EntityPlacement, Level, LevelMetadata, PolygonShape,
    Rect, RectShape, Room, RoomShape, SurfaceType, Terrain, Tile,
    shape_from_type,
)
from nhc.dungeon.placing import Floor, PlacingError, Square, place
from nhc.dungeon.room_types import ROOM_PAINTERS, dress_room

# Squares of rock around the plan, so the hatching is not cut short.
MARGIN = 3

_SMOOTH = (
    "octagon", "circle", "pill", "cross",
    "l_shape_nw", "l_shape_ne", "l_shape_sw", "l_shape_se",
    "temple_n", "temple_s", "temple_e", "temple_w",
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
    problems: list[Problem] = field(default_factory=list)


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
    depth = list(place.levels).index(level_id) + 1
    level = Level.create_empty(
        id=f"{place.id}.{level_id}",
        name=spec.name.in_language(lang) or level_id, depth=depth,
        width=plan.width + 2 * MARGIN, height=plan.height + 2 * MARGIN)
    level.metadata = LevelMetadata(
        theme="cave" if plan.cave and spec.theme == "dungeon"
        else spec.theme, difficulty=depth,
        litter="" if spec.litter == "bones" else spec.litter)
    out = CompiledLevel(level, spec, problems=problems)
    _lay_squares(level, plan)
    _lay_rooms(level, spec, problems, lang)
    _hang_doors(level, spec, problems)
    _build_walls(level)
    out.stairs = {
        mark: [_shift(s) for s in plan.stairs(mark)] for mark in (UP, DOWN)}
    out.exits = find_exits(plan)
    for room in level.rooms:
        room.connections = [e for e in out.exits.get(room.id, [])
                            if e not in (UP, DOWN, "")]
        if any(s in room.floor_tiles() for s in out.stairs[UP]):
            room.tags.append("entry")
    _fill_rooms(place, out, problems)
    out.labels = [
        Label(p.id, p.label[0] + MARGIN + 0.5, p.label[1] + MARGIN + 0.5,
              spec.rooms[p.id].name if p.id in spec.rooms else Words())
        for p in plan.rooms if p.numbered]
    errors = [p for p in problems if not p.warning]
    if errors:
        raise PlaceError(sorted(problems, key=lambda p: p.line),
                         place.source)
    return out


def compile_place(place: Place, lang: str = "ca") -> list[CompiledLevel]:
    """Every level of a place, from the top down, their stairs joined.

    ``links`` says which stairs meet which. Where it says nothing, the
    stairs down of a level meet the stairs up of the next in reading
    order.
    """
    levels = [compile_level(place, level_id, lang)
              for level_id in place.levels]
    order = list(place.levels)
    for i, upper in enumerate(levels[:-1]):
        lower = levels[i + 1]
        down, up = upper.stairs[DOWN], lower.stairs[UP]
        for a, b in zip(down, up):
            upper.level.stair_targets[a] = b
            lower.level.stair_targets[b] = a
        if len(down) != len(up):
            upper.problems.append(Problem(
                0, 0, f'"{order[i]}" has {len(down)} stairs down and '
                f'"{order[i + 1]}" {len(up)} up', warning=True))
    for i, compiled in enumerate(levels):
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
        if spec.plan.cave and not said.shape:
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
        # Parts of one cavern touch without a passage.
        for other in plan.rooms:
            if other is not room and any(
                    n in other.squares
                    for s in room.squares for n in neighbours(s)):
                ways[room.id].add(other.id)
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


def _fill_rooms(
    place_: Place, out: CompiledLevel, problems: list[Problem],
) -> None:
    level, spec = out.level, out.spec
    for mark, squares in spec.plan.marks.items():
        said = spec.marks[mark]
        for square in squares:
            x, y = _shift(square)
            decor = Decor(said.thing, x, y, facing=said.facing,
                          size=said.size)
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
                _shift(s) for s in planned.number})
        for i, thing in enumerate(said_room.things):
            try:
                placed = place(thing.phrase, floor, _rng(*path, "thing", i))
            except PlacingError as e:
                problems.append(Problem(
                    thing.line, 0, f"room {room.id}: {e}"))
                continue
            level.decor.extend(placed)
            if thing.hidden:
                out.hidden.extend(placed)
        for kind in said_room.dress:
            if kind in ROOM_PAINTERS:
                dress_room(level, room, kind, _rng(*path, "dress", kind))
            furnish_room(level, room, kind, _rng(*path, "furnish", kind))
        _populate(level, room, said_room, path, problems)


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
        (d.x, d.y) for d in level.decor}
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
