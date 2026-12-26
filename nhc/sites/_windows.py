"""Windows in the outer walls of the buildings, and the daylight that
falls through them on the floor.

They come last, when the rooms are furnished: a window opens where the
wall is straight, bare, and has the street or the country behind it.
"""

from __future__ import annotations

import random

from nhc.dungeon.building import Building
from nhc.dungeon.model import CircleShape, CrossShape, Decor, Level
from nhc.dungeon.placing import Square, covered
from nhc.sites._site import Site

APART = 3               # squares from one window to the next, at least
KEPT = 0.75             # how many of those that would fit there are
BLIND = frozenset({"ruin"})     # kinds of site whose holes are others
OF_GLASS = frozenset({"temple"})
# Where a window looks into the room → the step to the outside.
_FACES: dict[str, Square] = {
    "south": (0, -1), "north": (0, 1), "west": (1, 0), "east": (-1, 0)}


def _windowed(building: Building, floor: Level, built: set[Square],
              thing: str, rng: random.Random) -> None:
    own = building.base_shape.floor_tiles(building.base_rect)
    busy = {s for d in floor.decor for s in covered(d)}
    people = {(e.x, e.y) for e in floor.entities}
    doors = {(x, y) for x, y, tile in floor.iter_world()
             if "door" in (tile.feature or "")}
    steps = {(x, y) for x, y, tile in floor.iter_world()
             if "stairs" in (tile.feature or "")}
    room = {s: i for i, r in enumerate(floor.rooms) for s in r.floor_tiles()}
    for facing, (dx, dy) in _FACES.items():
        along = (abs(dy), abs(dx))
        last: Square | None = None
        for x, y in sorted(own, key=lambda s: (s[1], s[0]) if dy else s):
            wall = [(x + along[0] * i, y + along[1] * i) for i in (-1, 0, 1)]
            beyond = [(a + dx, b + dy) for a, b in wall]
            if (not all(s in own for s in wall)
                    or any(s in own or s in built for s in beyond)
                    or any(s in doors for s in wall)
                    # No partition comes to the wall there.
                    or len({room.get(s) for s in wall}) > 1
                    or (x, y) in busy | steps | people):
                continue
            tile = floor.tile_at(x, y)
            if tile is None or not tile.walkable or tile.feature:
                continue
            if last is not None and last[0 if dx else 1] == (
                    x if dx else y) and abs(x - last[0]) + abs(
                        y - last[1]) < APART:
                continue
            last = (x, y)
            if rng.random() >= KEPT:
                continue
            inside = x - dx, y - dy
            if inside in own - people and (
                    not floor.tile_at(*inside).feature):
                floor.decor.insert(0, Decor(
                    "daylight" if thing == "window" else "stained-light",
                    *inside, facing=facing))
            floor.decor.append(Decor(thing, x, y, facing=facing))


def open_windows(site: Site, kind: str) -> None:
    """Give every building of a site its windows."""
    if kind in BLIND:
        return
    footprints = {b.id: b.base_shape.floor_tiles(b.base_rect)
                  for b in site.buildings}
    for building in site.buildings:
        if isinstance(building.base_shape, CircleShape):
            continue            # its wall is straight nowhere
        built = {s for other, squares in footprints.items()
                 if other != building.id for s in squares}
        thing = "stained-window" if (
            kind in OF_GLASS
            or isinstance(building.base_shape, CrossShape)) else "window"
        for index, floor in enumerate(building.floors):
            _windowed(building, floor, built, thing, random.Random(
                f"{building.id}:{index}:windows"))
