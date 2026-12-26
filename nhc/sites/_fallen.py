"""The houses of a ruin that are no more than their footings: a floor
with holes in it, some of the walls up to the knee, and what nobody
carried away."""

from __future__ import annotations

import random
from collections.abc import Iterable

from nhc.dungeon.model import Decor, Level, Rect, SurfaceType, Terrain
from nhc.dungeon.placing import Square
from nhc.sites._ground import beside_doors
from nhc.sites._moat import within
from nhc.sites._site import Site

MOST = 4
WIDE, DEEP = (4, 7), (4, 6)
STANDING = 0.68         # of each wall
FLOORED = 0.8
# What was in each: a kitchen, a store, a chapel, a bedroom, a smithy.
LEFT = (
    ("cold-hearth", "table", "barrel", "cobweb"),
    ("crate", "barrel", "chest", "sack-pile", "cobweb"),
    ("altar", "candelabrum", "urn", "bones"),
    ("bed", "chest", "bones", "cobweb"),
    ("anvil", "cold-hearth", "tool-rack", "barrel"),
)


def _walls(surface: Level, house: Rect, rng: random.Random) -> None:
    """What stands of its four walls, each piece as one thing."""
    for flat, line, shift, start, length in (
            (True, house.y, -.45, house.x, house.width),
            (True, house.y2 - 1, .45, house.x, house.width),
            (False, house.x, -.45, house.y, house.height),
            (False, house.x2 - 1, .45, house.y, house.height)):
        up = [rng.random() < STANDING for _ in range(length)] + [False]
        if all(up[:-1]):
            up[rng.randrange(length)] = False
        first = None
        for n, stands in enumerate(up):
            if stands and first is None:
                first = n
            elif not stands and first is not None:
                middle = start + (first + n - 1) / 2
                at, half = int(middle), middle - int(middle)
                surface.decor.append(
                    Decor("stone-wall", at, line, long=n - first,
                          dx=half, dy=shift) if flat else
                    Decor("stone-wall", line, at, facing="east",
                          long=n - first, dx=shift, dy=half))
                first = None


def leave_footings(
    site: Site, keep_off: Iterable[Square] = (),
) -> list[Rect]:
    """Put fallen houses wherever they find room inside the walls."""
    surface = site.surface
    rng = random.Random(f"{site.id}:fallen")
    walls = set().union(*(b.base_shape.floor_tiles(b.base_rect)
                          for b in site.buildings))
    off: set[Square] = beside_doors(site) | set(keep_off) | {
        (e.x, e.y) for e in surface.entities} | {
        (x + i, y + j) for x, y in walls
        for i in (-1, 0, 1) for j in (-1, 0, 1)}
    for gx, gy, _ in site.enclosure.gates:
        off |= {(gx + i, gy + j) for i in range(-3, 4) for j in range(-3, 5)}
    free = {(x, y) for x, y, tile in surface.iter_world()
            if tile.walkable and (x, y) not in off
            and within(site.enclosure.polygon, x + .5, y + .5)}
    houses: list[Rect] = []
    kinds = rng.sample(LEFT, len(LEFT))
    for _ in range(300):
        if len(houses) == MOST or not free:
            break
        w, h = rng.randint(*WIDE), rng.randint(*DEEP)
        x, y = rng.choice(sorted(free))
        own = {(x + i, y + j) for i in range(w) for j in range(h)}
        if not own <= free:
            continue
        house = Rect(x, y, w, h)
        surface.decor = [d for d in surface.decor if (d.x, d.y) not in own]
        for at in sorted(own):
            tile = surface.tile_at(*at)
            tile.feature = None
            if rng.random() < FLOORED:
                tile.terrain = Terrain.FLOOR
                tile.surface_type = SurfaceType.FLAGSTONE
            elif rng.random() < 0.5:
                surface.decor.append(Decor(
                    rng.choice(("rubble", "small-boulder", "fern")), *at))
        _walls(surface, house, rng)
        inner = [(i, j) for i, j in sorted(own)
                 if x < i < x + w - 1 and y < j < y + h - 1]
        rng.shuffle(inner)
        for thing, at in zip(kinds[len(houses)], inner):
            if rng.random() < 0.75:
                surface.decor.append(Decor(
                    thing, *at, turn=rng.uniform(-25, 25)))
        houses.append(house)
        free -= {(i, j) for i in range(x - 1, x + w + 1)
                 for j in range(y - 1, y + h + 1)}
    return houses
