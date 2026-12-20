"""Floors of a building, given by their outline instead of a plan.

``footprint: circle 11`` lays one room of that shape inside thick
walls; ``interior: tavern`` then divides it as the settlement generator
would, and its rooms are numbered in reading order. An interior can
also be drawn, a number to a square, with the ways between its rooms.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass

from nhc.authoring.plan import PlanRoom
from nhc.dungeon.building import Building
from nhc.dungeon.interior._apply import apply_plan
from nhc.dungeon.interior._floor import resolve_partitioner
from nhc.dungeon.interior.protocol import (
    InteriorDoor, LayoutPlan, PartitionerConfig,
)
from nhc.dungeon.interior.registry import ARCHETYPE_CONFIG
from nhc.dungeon.model import (
    Level, Rect, RectShape, Room, StairLook, Terrain, Tile, edge_between,
    shape_from_type,
)
from nhc.dungeon.placing import (
    SIDES, Floor, PlacingError, Phrase, parse_phrase, place,
)
from nhc.rendering.emit.fixture import STAIR_STYLES
from nhc.sites._shell import compose_shell
from nhc.sites._site import Site
from nhc.utils.words import did_you_mean

FOOTPRINTS = (
    "rect", "circle", "octagon",
    "l_shape_nw", "l_shape_ne", "l_shape_sw", "l_shape_se",
)
_FOOTPRINT = re.compile(r"^(\w+)\s+(\d+)(?:\s*x\s*(\d+))?$")


def parse_footprint(text: str) -> tuple[str, int, int]:
    """``circle 11`` or ``rect 9x7`` → shape, width, height."""
    match = _FOOTPRINT.match(text.strip())
    if match is None or match[1] not in FOOTPRINTS:
        raise ValueError(
            f'a footprint is a shape and a size, like "circle 11" or '
            f'"rect 9x7"; the shapes are {", ".join(FOOTPRINTS)}')
    width = int(match[2])
    height = int(match[3] or match[2])
    if not (3 <= width <= 60 and 3 <= height <= 60):
        raise ValueError("a footprint goes from 3 to 60 squares")
    return match[1], width, height


@dataclass
class Way:
    """A door of a drawn interior: between two rooms, or from one to the
    outside by a side. ``at`` is a square of either room beside it,
    counted from 1 as everywhere."""

    room: str
    to: str
    at: tuple[int, int] | None = None
    window: bool = False
    secret: bool = False


_WAY = re.compile(
    r"^(\d+)\s*-\s*(\d+|[a-z]+)(\s+window|\s+secret)?(?:\s+at\s+(\d+):(\d+))?$")


def parse_way(text: str) -> Way:
    """``1-2``, ``1-south``, ``1-2 at 5:3``, ``1-2 secret`` or
    ``1-north window``."""
    match = _WAY.match(text.strip())
    if match is None or not (match[2].isdigit() or match[2] in SIDES):
        raise ValueError(
            'a way joins two rooms, like "1-2", or leaves one by a side, '
            'like "1-south"; "at 5:3" says where')
    look = (match[3] or "").strip()
    if look == "window" and match[2].isdigit():
        raise ValueError('a window looks out by a side: "1-north window"')
    return Way(match[1], match[2],
               (int(match[4]), int(match[5])) if match[4] else None,
               look == "window", look == "secret")


def parse_interior(text: str) -> dict[str, set[tuple[int, int]]]:
    """The squares of each room, a character to a square: its number, or
    ``a`` for 10, ``b`` for 11 and so on. ``.`` is out of the house."""
    rooms: dict[str, set[tuple[int, int]]] = {}
    for y, row in enumerate(text.rstrip().split("\n")):
        for x, char in enumerate(row.rstrip()):
            if char in ". ":
                continue
            if not re.fullmatch("[1-9a-z]", char):
                raise ValueError(
                    f'"{char}" is no room: they are 1 to 9, then "a" for '
                    '10, "b" for 11...')
            rooms.setdefault(str(int(char, 36)), set()).add((x, y))
    return rooms


def _windows(spec, margin: int) -> list[tuple[int, int, str]]:
    rooms = {
        number: {(x + margin, y + margin) for x, y in own}
        for number, own in spec.drawn.items()}
    owner = {s: number for number, own in rooms.items() for s in own}
    panes = [_drawn_door(way, rooms, owner, margin)
             for way in spec.ways if way.window]
    return [(p.x, p.y, p.side) for p in panes]


def _drawn_plan(spec, squares, margin: int) -> LayoutPlan:
    """The rooms, walls and doors of an interior that was drawn."""
    rooms = {
        number: {(x + margin, y + margin) for x, y in own}
        for number, own in spec.drawn.items()}
    if set().union(*rooms.values()) != set(squares):
        raise PlacingError("the interior does not fill its footprint, "
                           "or goes out of it")
    plan = LayoutPlan(rooms=[])
    for number, own in rooms.items():
        xs, ys = [x for x, _ in own], [y for _, y in own]
        rect = Rect(min(xs), min(ys), max(xs) - min(xs) + 1,
                    max(ys) - min(ys) + 1)
        if rect.width * rect.height != len(own):
            raise PlacingError(f"room {number} is not a rectangle")
        plan.rooms.append(Room(number, rect, RectShape()))
    owner = {s: number for number, own in rooms.items() for s in own}
    for x, y in squares:
        for near in ((x - 1, y), (x, y - 1)):
            if near in owner and owner[near] != owner[x, y]:
                plan.interior_edges.add(edge_between(near, (x, y)))
    for way in spec.ways:
        if not way.window:
            plan.doors.append(_drawn_door(way, rooms, owner, margin))
    return plan


def _drawn_door(way: Way, rooms, owner, margin: int) -> InteriorDoor:
    for number in (way.room, way.to):
        if number.isdigit() and number not in rooms:
            raise PlacingError(f"there is no room {number}")
    inner = way.to in rooms
    # (the door hangs north or west of its square, as a partition's do)
    walls = [(way.room, way.to)] + ([(way.to, way.room)] if inner else [])
    sides = ("north", "west") if inner else (way.to,)
    spots = sorted(
        (x, y, side)
        for a, b in walls for side in sides for x, y in rooms[a]
        if owner.get((x + SIDES[side][0], y + SIDES[side][1]))
        == (b if inner else None))
    if not spots:
        raise PlacingError(
            f"rooms {way.room} and {way.to} share no wall" if inner else
            f"room {way.room} has no outer wall to the {way.to}")
    spot = spots[(len(spots) - 1) // 2]
    if way.at:
        at = (way.at[0] - 1 + margin, way.at[1] - 1 + margin)
        spot = next((
            (x, y, side) for x, y, side in spots
            if at in ((x, y), (x + SIDES[side][0], y + SIDES[side][1]))),
            None)
        if spot is None:
            where = (f"between rooms {way.room} and {way.to}" if inner
                     else f"to the {way.to} of room {way.room}")
            raise PlacingError(
                f"no wall {where} at {way.at[0]}:{way.at[1]}")
    return InteriorDoor(
        *spot, "door_secret" if way.secret else "door_closed")


def build_indoors(
    level: Level, spec, margin: int, rng: random.Random,
) -> tuple[Site, list[PlanRoom]]:
    """Lay the floor; returns the building around it and its rooms."""
    name, width, height = spec.footprint
    shape = shape_from_type(name)
    rect = Rect(margin, margin, width, height)
    squares = shape.floor_tiles(rect)
    for x, y in squares:
        level.set_tile(x, y, Tile(Terrain.FLOOR))
    building = Building(
        id=level.id, base_shape=shape, base_rect=rect, floors=[level],
        wall_material=spec.walls or "stone")
    if spec.drawn:
        plan = _drawn_plan(spec, squares, margin)
        apply_plan(level, plan)
        level.windows = _windows(spec, margin)
        for door in plan.doors:
            level.tile_at(*door.xy).door_style = "oak"
        building.interior_wall_material = "wood"
        level.rooms = sorted(plan.rooms, key=lambda r: int(r.id))
    elif spec.interior:
        config = ARCHETYPE_CONFIG[spec.interior]
        plan = resolve_partitioner(config).plan(PartitionerConfig(
            footprint=rect, shape=shape, floor_index=0, n_floors=1,
            rng=rng, archetype=spec.interior, min_room=config.min_room,
            padding=config.padding, corridor_width=config.corridor_width))
        apply_plan(level, plan)
        building.interior_wall_material = config.interior_wall_material
        level.rooms = sorted(plan.rooms, key=lambda r: (r.rect.y, r.rect.x))
    else:
        level.rooms = [Room("1", rect, shape)]
    planned = []
    for i, room in enumerate(level.rooms, 1):
        if not spec.drawn:
            room.id = str(i)
        own = room.floor_tiles() & squares
        xs, ys = [x for x, _ in own], [y for _, y in own]
        middle = ((min(xs) + max(xs)) / 2 - margin,
                  (min(ys) + max(ys)) / 2 - margin)
        planned.append(PlanRoom(
            room.id, {(x - margin, y - margin) for x, y in own}, middle,
            number=frozenset({(int(middle[0]), int(middle[1]))})
            if len(level.rooms) > 1 or spec.drawn else frozenset()))
    surface = Level.create_empty(
        f"{level.id}.out", "", 0, level.width, level.height)
    if spec.entrance:
        _open_entrance(level, squares, spec.entrance, rng)
    _set_stairs(level, squares, spec.stairs, rng)
    compose_shell(level, {building.id: set(squares)})
    level.shell = Site(id=level.id, kind="authored",
                       buildings=[building], surface=surface)
    return level.shell, planned


def _open_entrance(level: Level, squares, side: str,
                   rng: random.Random) -> None:
    (door,) = place(
        Phrase("trapdoor", None, "wall", side), Floor(set(squares)), rng)
    tile = level.tile_at(door.x, door.y)
    tile.feature = "door_closed"
    tile.door_side = side
    tile.door_style = "oak"


_GOING = re.compile(r"\bgoing (\w+)")


def parse_stairs(text: str) -> tuple[StairLook, Phrase]:
    """``[STYLE] [going SIDE] [size N] [where]``: how stairs look, and
    the phrase that places them."""
    words = text.strip()
    look = StairLook()
    if m := _GOING.search(words):
        if m[1] not in SIDES:
            raise PlacingError(
                f'"{m[1]}" is not a side{did_you_mean(m[1], SIDES)}')
        look.going = m[1]
        words = words.replace(m[0], " ")
    first = words.split()[0] if words.split() else ""
    if first and first not in ("at", "in", "on", "size", "along"):
        if first not in STAIR_STYLES:
            raise PlacingError(
                f'no stairs are called "{first}"'
                f"{did_you_mean(first, STAIR_STYLES)}: "
                f"{', '.join(STAIR_STYLES)}")
        look.style = first
        words = words.replace(first, " ", 1)
    phrase = parse_phrase(f"trapdoor {words}")
    look.size = phrase.size
    return look, phrase


def _set_stairs(level: Level, squares, stairs: dict[str, str],
                rng: random.Random, origin: int | None = None) -> None:
    """Put the stairs on free squares. ``at X:Y`` counts them from the
    first of the floor, or from the corner of the plan at ``origin``."""
    taken = set()
    for x, y in squares:
        if level.tile_at(x, y).feature:
            taken |= {(x, y)} | {
                (x + dx, y + dy) for dx, dy in SIDES.values()}
    floor = Floor(set(squares), taken, origin=origin or 0)
    if origin is not None:
        floor.x0 = floor.y0 = origin
    for mark, where in stairs.items():
        try:
            look, phrase = parse_stairs(where)
            (step,) = place(phrase, floor, rng)
        except (PlacingError, ValueError) as e:
            raise PlacingError(f'stairs "{mark}": {e}') from e
        level.tile_at(step.x, step.y).feature = (
            "stairs_up" if mark == "<" else "stairs_down")
        look.dx, look.dy = step.dx, step.dy
        level.stair_looks[step.x, step.y] = look

