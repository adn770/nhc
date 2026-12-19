"""Floors of a building, given by their outline instead of a plan.

``footprint: circle 11`` lays one room of that shape inside thick
walls; ``interior: tavern`` then divides it as the settlement generator
would, and its rooms are numbered in reading order.
"""

from __future__ import annotations

import random
import re

from nhc.authoring.plan import PlanRoom
from nhc.dungeon.building import Building
from nhc.dungeon.interior._apply import apply_plan
from nhc.dungeon.interior._floor import resolve_partitioner
from nhc.dungeon.interior.protocol import PartitionerConfig
from nhc.dungeon.interior.registry import ARCHETYPE_CONFIG
from nhc.dungeon.model import (
    Level, Rect, Room, StairLook, Terrain, Tile, shape_from_type,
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
    if spec.interior:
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
        room.id = str(i)
        own = room.floor_tiles() & squares
        xs, ys = [x for x, _ in own], [y for _, y in own]
        middle = ((min(xs) + max(xs)) / 2 - margin,
                  (min(ys) + max(ys)) / 2 - margin)
        planned.append(PlanRoom(
            room.id, {(x - margin, y - margin) for x, y in own}, middle,
            number=frozenset({(int(middle[0]), int(middle[1]))})
            if len(level.rooms) > 1 else frozenset()))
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
    if first and first not in ("at", "in", "size", "along"):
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
                rng: random.Random) -> None:
    taken = set()
    for x, y in squares:
        if level.tile_at(x, y).feature:
            taken |= {(x, y)} | {
                (x + dx, y + dy) for dx, dy in SIDES.values()}
    floor = Floor(set(squares), taken)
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

