"""What lies about the walls of a castle: a moat with its bridges, the
way that comes to each gate, and the country beyond."""

from __future__ import annotations

import math
import random

from nhc.dungeon.bridges import over_river
from nhc.dungeon.model import (
    Decor, GroundPatch, SurfaceType, Terrain, Tile,
)
from nhc.dungeon.placing import Square
from nhc.hexcrawl.model import Biome
from nhc.sites._site import Site

CHANCE = 0.6
DRY = frozenset({Biome.SANDLANDS, Biome.DRYLANDS, Biome.DEADLANDS})
BERM = 1.5              # between the wall and the water
FAR_BANK = 4.5
WOODED, REEDY = 0.16, 0.18


def within(polygon: list[tuple[int, int]], x: float, y: float) -> bool:
    """Whether a point is inside a polygon."""
    inside = False
    for n, (ax, ay) in enumerate(polygon):
        bx, by = polygon[(n + 1) % len(polygon)]
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            inside = not inside
    return inside


def _from_wall(polygon: list[tuple[int, int]], x: float, y: float) -> float:
    best = math.inf
    for n, (ax, ay) in enumerate(polygon):
        bx, by = polygon[(n + 1) % len(polygon)]
        dx, dy = bx - ax, by - ay
        at = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy)
                          / (dx * dx + dy * dy)))
        best = min(best, math.hypot(ax + at * dx - x, ay + at * dy - y))
    return best


def _way_out(site: Site, gate: tuple[int, int, int]
             ) -> tuple[Square, list[Square]]:
    """Which way a gate looks, and the squares across it, outside."""
    gx, gy, wide = gate
    corners = site.enclosure.polygon
    for (dx, dy), across in (
            ((-1, 0), [(gx - 1, gy + i) for i in range(wide)]),
            ((1, 0), [(gx, gy + i) for i in range(wide)]),
            ((0, -1), [(gx - 1, gy - 1), (gx, gy - 1)]),
            ((0, 1), [(gx - 1, gy), (gx, gy)])):
        if all(not within(corners, x + .5, y + .5)
               and within(corners, x - dx + .5, y - dy + .5)
               for x, y in across):
            return (dx, dy), across
    raise ValueError(f"gate {gate} is in no wall")


def surround(site: Site, biome: Biome | None,
             moat: float = CHANCE) -> None:
    """Lay the country about a castle, up to the margin of its map, with
    the chance of a ``moat`` where there is water."""
    surface = site.surface
    rng = random.Random(f"{site.id}:country")
    corners = site.enclosure.polygon
    far: dict[Square, float] = {}
    for y in range(1, surface.height - 1):
        for x in range(1, surface.width - 1):
            if not within(corners, x + .5, y + .5):
                far[x, y] = _from_wall(corners, x + .5, y + .5)
                surface.set_tile(x, y, Tile(
                    terrain=Terrain.GRASS, surface_type=SurfaceType.FIELD))
    wet = set()
    if biome not in DRY and rng.random() < moat:
        wet = {s for s, off in far.items() if BERM < off < FAR_BANK}
    for at in wet:
        surface.set_tile(*at, Tile(terrain=Terrain.WATER))

    kept: set[Square] = set()
    for gate in site.enclosure.gates:
        (dx, dy), across = _way_out(site, gate)
        way = [[(x + dx * n, y + dy * n) for x, y in across]
               for n in range(max(surface.width, surface.height))]
        way = [row for row in way if all(s in far for s in row)]
        kept |= {(x + i, y + j) for row in way for x, y in row
                 for i in (-1, 0, 1) for j in (-1, 0, 1)}
        # The way goes on over the margin of the map.
        rim = {(x + dx, y + dy) for x, y in way[-1]}
        surface.patches.append(GroundPatch(
            "dirt", rim | {s for row in way for s in row} - wet))
        over = [n for n, row in enumerate(way) if set(row) & wet]
        if not over:
            continue
        # From bank to bank, as wide as the gate.
        rows = way[over[0] - 1:over[-1] + 2]
        squares = sorted(s for row in rows for s in row)
        (x0, y0), (x1, y1) = squares[0], squares[-1]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        surface.decor.append(Decor(
            over_river(surface.id, len(rows)), int(mx), int(my),
            facing="east" if dy else "", long=len(rows), deep=len(across),
            dx=mx - int(mx), dy=my - int(my)))

    for (x, y), off in far.items():
        if (x, y) in kept or (x, y) in wet:
            continue
        shore = any((x + i, y + j) in wet for i, j in (
            (1, 0), (-1, 0), (0, 1), (0, -1)))
        if shore:
            if rng.random() < REEDY:
                surface.decor.append(Decor("reeds", x, y))
        # Nobody lets a tree grow by the wall.
        elif off > 3 and rng.random() < WOODED:
            surface.tile_at(x, y).feature = rng.choice(
                ("tree", "tree", "bush"))
