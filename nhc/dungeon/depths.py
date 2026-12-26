"""Chasms and lava in the rooms of a floor.

Nobody walks over either, so a hole is dug only where one can still get
from any way out of the room to any other: round it, or by a bridge laid
across it. What does not fit is dug smaller, or not at all. In the middle
of some there is a chest on a rock, for whoever brings a plank.
"""

from __future__ import annotations

import random
from collections.abc import Iterable

from nhc.dungeon.bridges import LONGEST, over_pool
from nhc.dungeon.model import (
    Decor, Level, Room, SurfaceType, Terrain,
)

Square = tuple[int, int]

SMALLEST = 4            # squares of a hole
MOST = 0.6              # of the floor of a room
ISLETS = 0.5            # how many holes have one, of those it fits in
_NAMES = {Terrain.CHASM: "chasm", Terrain.LAVA: "lava"}


def _sides(at: Square) -> tuple[Square, ...]:
    x, y = at
    return ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))


def _pieces(squares: Iterable[Square]) -> list[set[Square]]:
    left = set(squares)
    out = []
    while left:
        piece: set[Square] = set()
        todo = [min(left)]
        while todo:
            at = todo.pop()
            if at in left:
                left.discard(at)
                piece.add(at)
                todo += _sides(at)
        out.append(piece)
    return out


def _smaller(hole: set[Square]) -> set[Square]:
    """A hole without its rim."""
    return {at for at in hole if all(s in hole for s in _sides(at))}


def _broad(hole: set[Square]) -> set[Square]:
    """What of a hole is at least two squares broad."""
    return {(x, y) for x, y in hole if any(
        all((x + a + i, y + b + j) in hole
            for i in (0, 1) for j in (0, 1))
        for a in (-1, 0) for b in (-1, 0))}


def _crossing(hole: set[Square], dry: set[Square]) -> list[Square] | None:
    """The shortest straight way over a hole that makes one floor of
    ``dry``, if one is enough."""
    pieces = _pieces(dry)
    if len(pieces) != 2:
        return None
    best: list[Square] | None = None
    for x, y in sorted(hole):
        for dx, dy in ((1, 0), (0, 1)):
            before = (x - dx, y - dy)
            if before not in dry:
                continue
            way = []
            at = (x, y)
            while at in hole and len(way) < LONGEST:
                way.append(at)
                at = (at[0] + dx, at[1] + dy)
            joined = at in dry and (at in pieces[0]) != (before in pieces[0])
            if joined and (best is None or len(way) < len(best)):
                best = way
    return best


def _ways_out(level: Level, floor: set[Square]) -> set[Square]:
    """Squares to leave alone: those beside a way out of the room, or
    beside anything that is there already."""
    busy = {(e.x, e.y) for e in level.entities} | {
        (d.x, d.y) for d in level.decor}
    for x, y in floor:
        tile = level.tile_at(x, y)
        if tile.feature or tile.surface_type is SurfaceType.CORRIDOR:
            busy.add((x, y))
        for s in _sides((x, y)):
            near = level.tile_at(*s)
            if s not in floor and near is not None and (
                    near.walkable or near.feature):
                busy.add((x, y))
    return {(x + i, y + j) for x, y in busy
            for i in (-1, 0, 1) for j in (-1, 0, 1)}


def open_up(level: Level, room: Room, mask: list[list[bool]],
            terrain: Terrain) -> int:
    """Dig in a room where ``mask`` says. Returns how many squares."""
    floor = {s for s in room.floor_tiles()
             if (tile := level.tile_at(*s)) is not None and tile.walkable}
    if len(_pieces(floor)) != 1:
        return 0
    keep = _ways_out(level, floor)
    for chest in level.decor:
        # A second hole must not take the edge from which one reaches it.
        if level.tile_at(chest.x, chest.y).blocked:
            keep |= {(chest.x + i * n, chest.y + j * n)
                     for i, j in _sides((0, 0)) for n in (1, 2, 3)}
    hole = _broad({(x, y) for x, y in floor - keep
                   if mask[y][x]
                   and level.tile_at(x, y).terrain is Terrain.FLOOR})
    while len(hole) >= SMALLEST:
        dry = floor - hole
        if len(hole) <= MOST * len(floor):
            way = [] if len(_pieces(dry)) == 1 else _crossing(hole, dry)
            if way is not None:
                _dig(level, hole - set(way), terrain)
                if way:
                    _lay(level, room, way, terrain)
                _leave_a_chest(level, room, hole - set(way), dry | set(way))
                return len(hole) - len(way)
        hole = _broad(_smaller(hole))
    return 0


def _dig(level: Level, hole: set[Square], terrain: Terrain) -> None:
    for at in hole:
        level.tile_at(*at).terrain = terrain


def _lay(level: Level, room: Room, way: list[Square],
         terrain: Terrain) -> None:
    long = len(way)
    x, y = way[(long - 1) // 2]
    along = long == 1 and level.tile_at(x - 1, y).walkable or (
        long > 1 and way[0][1] == way[1][1])
    off = (long - 1) / 2 - (long - 1) // 2
    level.decor.append(Decor(
        over_pool(f"{level.id}:{room.id}", _NAMES[terrain], False), x, y,
        facing="south" if along else "east",
        dx=off if along else 0.0, dy=0.0 if along else off, long=long))


def _leave_a_chest(level: Level, room: Room, hole: set[Square],
                   dry: set[Square]) -> None:
    """Put a chest on a rock in a hole, a plank's length from the edge,
    and now and then the plank."""
    rng = random.Random(f"{level.id}:{room.id}:islet")
    if rng.random() >= ISLETS:
        return
    rocks = [
        (x, y) for x, y in sorted(hole)
        if all((x + i, y + j) in hole
               for i in (-1, 0, 1) for j in (-1, 0, 1))
        and any((x + 2 * i, y + 2 * j) in hole and (x + 3 * i, y + 3 * j)
                in dry or (x + 2 * i, y + 2 * j) in dry
                for i, j in _sides((0, 0)))]
    if not rocks:
        return
    chest_on_a_rock(level, rng.choice(rocks), rng)
    free = [(x, y) for x, y in sorted(dry - _ways_out(level, dry))
            if {(x - 1, y), (x + 1, y)} <= dry]
    if free and rng.random() < 0.7:
        level.decor.append(Decor(
            "plank", *rng.choice(free), long=2, turn=rng.uniform(-25, 25)))


def chest_on_a_rock(level: Level, at: Square, rng: random.Random) -> None:
    rock = level.tile_at(*at)
    rock.terrain, rock.blocked = Terrain.FLOOR, True
    level.decor.append(Decor(
        "chest", *at, facing="south", holds=(
            ("gold", f"{level.depth + 2}d10"),
            (rng.choice(("gem_garnet", "gem_topaz", "potion_healing",
                         "scroll_identify")), ""))))
