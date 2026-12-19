"""What grows or lies on the ground of a site.

``LevelMetadata.ground`` is the ground of the whole surface, by the land
it stands in; ``Level.patches`` are pieces of something else on it: a
wheat field, a gravel path. Both are for the eye. Like the scenery,
everything here draws from an rng of its own, seeded by the site's id,
so that it moves nothing that a caller's rng decides.
"""

from __future__ import annotations

import random
from collections import deque
from collections.abc import Iterable
from typing import Any

from nhc.dungeon.model import (
    Decor, GroundPatch, Level, Rect, SurfaceType, Terrain,
)
from nhc.hexcrawl.model import Biome

Square = tuple[int, int]

# Lands that are not simply green.
BIOME_GROUND: dict[Biome, str] = {
    Biome.DRYLANDS: "dry-grass",
    Biome.SANDLANDS: "sand",
    Biome.ICELANDS: "snow",
    Biome.DEADLANDS: "ash",
    Biome.MOUNTAIN: "heath",
    Biome.MARSH: "marsh",
    Biome.SWAMP: "marsh",
}

# And where a leafy tree would not stand.
BIOME_TREES: dict[Biome, str] = {
    Biome.SANDLANDS: "palm",
    Biome.ICELANDS: "fir",
    Biome.MOUNTAIN: "fir",
    Biome.DEADLANDS: "dead-tree",
}

# How much of a settlement's wood the poorest lands can feed.
BIOME_WOODS: dict[Biome, float] = {
    Biome.SANDLANDS: 0.15, Biome.DEADLANDS: 0.25, Biome.ICELANDS: 0.5,
    Biome.DRYLANDS: 0.5,
}

# What is grown, the commonest first, and where nothing is.
CROPS = ("wheat", "vegetables", "ploughed", "wheat", "stubble", "meadow",
         "vineyard")
BARREN = frozenset({Biome.SANDLANDS, Biome.ICELANDS, Biome.DEADLANDS,
                    Biome.MARSH, Biome.SWAMP})


def lay_biome_ground(surface: Level, biome: Biome | None) -> None:
    if not surface.metadata.ground:
        surface.metadata.ground = BIOME_GROUND.get(biome, "")
    trees = BIOME_TREES.get(biome, "")
    surface.metadata.trees = trees
    for decor in surface.decor if trees else ():
        if decor.thing == "tree":
            decor.thing = trees
            decor.size *= 1.6


def thin_woods(surface: Level, site_id: str, biome: Biome | None) -> None:
    """Leave a poor land only some of its trees and bushes."""
    share = BIOME_WOODS.get(biome, 1.0)
    rng = random.Random(f"{site_id}:woods")
    for _, _, tile in surface.iter_world() if share < 1 else ():
        if tile.feature in ("tree", "bush") and rng.random() > share:
            tile.feature = None


def lay_path(surface: Level, squares: Iterable[Square],
             kind: str = "gravel") -> None:
    surface.patches.append(GroundPatch(kind, set(squares)))


def path_to_edge(
    surface: Level, start: Square, kind: str = "dirt",
) -> set[Square]:
    """Tread the shortest way from a door to the edge of the map, round
    trees and buildings, and over any paving. Returns its squares."""
    def free(at: Square) -> bool:
        tile = surface.tile_at(*at)
        return (tile is not None
                and tile.terrain in (Terrain.GRASS, Terrain.FLOOR)
                and tile.feature in (None, "flower"))

    came: dict[Square, Square | None] = {start: None}
    todo = deque([start])
    while todo:
        x, y = at = todo.popleft()
        if (x in (0, surface.width - 1) or y in (0, surface.height - 1)
                ) and at != start:
            squares = set()
            step: Square | None = at
            while step is not None:
                tile = surface.tile_at(*step)
                if tile.terrain is Terrain.GRASS:
                    squares.add(step)
                    if tile.feature == "flower":
                        tile.feature = None
                step = came[step]
            surface.patches.append(GroundPatch(kind, squares, soft=True))
            return squares
        for near in ((x, y + 1), (x + 1, y), (x - 1, y), (x, y - 1)):
            if near not in came and free(near):
                came[near] = at
                todo.append(near)
    return set()


def trample(surface: Level, site_id: str, centre: Square, reach: int) -> None:
    """Bare earth where many feet or paws have been."""
    rng = random.Random(f"{site_id}:trampled")
    cx, cy = centre
    squares = set()
    for x in range(cx - reach, cx + reach + 1):
        for y in range(cy - reach, cy + reach + 1):
            tile = surface.tile_at(x, y)
            near = (x - cx) ** 2 + (y - cy) ** 2 <= (
                reach - rng.random() * 0.9) ** 2
            if near and tile is not None and tile.terrain in (
                    Terrain.GRASS, Terrain.FLOOR):
                squares.add((x, y))
    surface.patches.append(GroundPatch("mud", squares, soft=True))


def road_across(surface: Level, site_id: str, line: int) -> None:
    """A track from side to side that wanders about ``line``; what stood
    on it is gone."""
    rng = random.Random(f"{site_id}:road")
    squares: set[Square] = set()
    y = line
    for x in range(surface.width):
        if x % 4 == 3:
            step = rng.choice((-1, 0, 0, 1))
            if abs(y + step - line) <= 1:
                y += step
        for at in ((x, y), (x, y + 1)):
            if surface.in_bounds(*at) and surface.tile_at(
                    *at).terrain is not Terrain.WALL:
                squares.add(at)
    surface.patches.append(GroundPatch("dirt", squares, soft=True))
    surface.decor = [d for d in surface.decor
                     if (d.x, d.y) not in squares]


def _arable(surface: Level, keep_off: set[Square]) -> set[Square]:
    """Open field with nothing on it but scrub, a step from all else.

    A small plot has no land to spare: there the garden round the house
    is planted too, right up to the wall.
    """
    small = surface.width <= 20
    ground = ((SurfaceType.FIELD, SurfaceType.GARDEN) if small
              else (SurfaceType.FIELD,))
    step = 0 if small else 1
    def open_field(x: int, y: int) -> bool:
        tile = surface.tile_at(x, y)
        return (tile is not None and tile.terrain is Terrain.GRASS
                and tile.surface_type in ground
                and tile.feature in (None, "tree", "bush", "flower")
                and (x, y) not in keep_off)

    edge = 1 if small else 3
    return {
        (x, y) for x, y, _ in surface.iter_world()
        if edge <= x < surface.width - edge
        and edge <= y < surface.height - edge
        and all(open_field(x + i, y + j)
                for i in range(-step, step + 1)
                for j in range(-step, step + 1))}


def cultivate(
    surface: Level, site_id: str, *, share: float, at_most: int,
    keep_off: Iterable[Square] = (),
) -> list[Rect]:
    """Till up to ``share`` of the open land, in ``at_most`` fields.

    Trees and bushes make way for the crops. Returns the fields.
    """
    rng = random.Random(f"{site_id}:fields")
    off = set(keep_off) | {(d.x, d.y) for d in surface.decor} | {
        (e.x, e.y) for e in surface.entities} | {
        s for p in surface.patches for s in p.squares}
    free = _arable(surface, off)
    wanted = len(free) * share
    crops = list(CROPS)
    if rng.random() < 0.5:
        crops[:2] = crops[1::-1]
    fields: list[Rect] = []
    spots = sorted(free)
    for attempt in range(400):
        if len(fields) >= at_most or wanted <= 0 or not spots:
            break
        # Big fields first, smaller ones in what is left.
        most = 12 if attempt < 150 else 7
        w, h = rng.randint(4, most), rng.randint(4, max(5, most - 3))
        if attempt > 250:
            w, h = rng.randint(2, 4), rng.randint(2, 4)
        x, y = rng.choice(spots)
        own = {(x + i, y + j) for i in range(w) for j in range(h)}
        if not own <= free:
            continue
        rect = Rect(x, y, w, h)
        kind = crops[len(fields) % len(crops)]
        surface.patches.append(GroundPatch(
            kind, own, upright=h > w if rng.random() < 0.8 else w > h))
        for at in own:
            surface.tile_at(*at).feature = None
        _furnish_field(surface, rect, kind, rng)
        fields.append(rect)
        wanted -= w * h
        free -= {(i, j) for i in range(x - 1, x + w + 1)
                 for j in range(y - 1, y + h + 1)}
    return fields


def _furnish_field(
    surface: Level, field: Rect, kind: str, rng: random.Random,
) -> None:
    cx, cy = field.center
    guards = sum(d.thing == "scarecrow" for d in surface.decor)
    if (kind in ("wheat", "vegetables") and rng.random() < 0.6
            and guards < (1 if surface.width <= 20 else 4)):
        surface.decor.append(Decor("scarecrow", cx, cy))
    elif kind == "stubble":
        for _ in range(2 if min(field.width, field.height) > 3 else 0):
            surface.decor.append(Decor(
                "hayrick", rng.randrange(field.x + 1, field.x2 - 1),
                rng.randrange(field.y + 1, field.y2 - 1), size=1.4))
    elif kind == "ploughed" and rng.random() < 0.5:
        surface.decor.append(Decor("plough", cx, cy, facing="east"))
    elif kind == "meadow" and min(field.width, field.height) > 3:
        fence_round(surface, field, gap=rng.choice(("north", "south")))
        surface.decor.append(Decor("trough", cx, cy, long=2, dx=0.5))


def fence_round(
    surface: Level, field: Rect, *, gap: str = "south",
    gap_at: int | None = None, thing: str = "fence",
) -> None:
    """A fence along the edge of a field, open in the middle of a side."""
    def run(start: int, length: int, line: int, flat: bool,
            shift: float) -> None:
        while length > 0:
            n = min(8, length)
            middle = start + (n - 1) / 2
            at = int(middle)
            along, half = at, middle - at
            surface.decor.append(
                Decor(thing, along, line, long=n, dx=half, dy=shift)
                if flat else
                Decor(thing, line, along, facing="east", long=n, dy=half,
                      dx=shift))
            start += n
            length -= n

    for side, start, length, line, shift in (
        ("north", field.x, field.width, field.y, -0.45),
        ("south", field.x, field.width, field.y2 - 1, 0.45),
        ("west", field.y, field.height, field.x, -0.45),
        ("east", field.y, field.height, field.x2 - 1, 0.45),
    ):
        flat = side in ("north", "south")
        if side != gap:
            run(start, length, line, flat, shift)
            continue
        hole = gap_at if gap_at is not None else start + length // 2
        run(start, hole - start, line, flat, shift)
        run(hole + 1, start + length - hole - 1, line, flat, shift)


def beside_doors(site: Any) -> set[Square]:
    """The squares before a site's doors, and around them."""
    return {(x + i, y + j) for x, y in site.building_doors
            for i in range(-1, 2) for j in range(-1, 2)}
