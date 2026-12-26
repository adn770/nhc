"""A canal through a walled settlement, with a bridge wherever a street
comes to it and as many more as it takes to leave nobody cut off."""

from __future__ import annotations

import heapq
import random

from shapely.geometry import box
from shapely.ops import linemerge, unary_union

from nhc.dungeon.bridges import over_river
from nhc.dungeon.model import (
    Decor, Level, Pool, Run, SurfaceType, Terrain, Tile,
)
from nhc.dungeon.placing import Square
from nhc.hexcrawl.model import Biome
from nhc.sites._site import Site

CHANCE = {"town": 0.35, "city": 0.6}
DRY = frozenset({Biome.SANDLANDS, Biome.DRYLANDS, Biome.DEADLANDS,
                 Biome.MOUNTAIN, Biome.ICELANDS})
WIDE = 2                # squares of water
# What each square of the way costs: the open ground is cheapest, a turn
# is dear, and to go along a street is dearer still.
OPEN, STREET, TURN = 1, 5, 9
NEAR, FAR = 6, 12       # between one bridge and the next, along the water
INWARD = 0.22           # how much of the map it leaves on either side
QUAY = 0.12             # squares that the water is wider than its own
MOORED = 0.05           # boats, for each square along the water

Step = tuple[int, int]
_AROUND = ((1, 0), (-1, 0), (0, 1), (0, -1))


def _turned(squares: set[Square]) -> set[Square]:
    return {(y, x) for x, y in squares}


def _course(free: set[Square], streets: set[Square], long: int,
            across: int, lean: float) -> list[Square] | None:
    """The cheapest way down a map for the north-west corner of the
    water, from the top to the bottom, never up again. It would rather
    begin at ``lean`` of the way across."""
    def cost(x: int, y: int) -> int | None:
        own = [(x + i, y + j) for i in range(WIDE) for j in range(WIDE)]
        if not all(s in free for s in own):
            return None
        return OPEN + STREET * sum(s in streets for s in own)

    came: dict[tuple[Square, Step], tuple[Square, Step] | None] = {}
    todo: list[tuple] = []
    margin = round(across * INWARD)
    free = {s for s in free if margin <= s[0] < across - margin}
    for x in range(across):
        if cost(x, 0) is not None:
            heapq.heappush(todo, (
                abs(x - round(across * lean)), (x, 0), (0, 1), None))
    while todo:
        spent, at, step, before = heapq.heappop(todo)
        if (at, step) in came:
            continue
        came[at, step] = before
        if at[1] == long - WIDE:
            way = []
            now: tuple[Square, Step] | None = (at, step)
            while now is not None:
                way.append(now[0])
                now = came[now]
            return way[::-1]
        for turn in ((0, 1), (1, 0), (-1, 0)):
            if turn[0] and turn[0] == -step[0]:
                continue
            there = at[0] + turn[0], at[1] + turn[1]
            price = cost(*there)
            if price is not None and (there, turn) not in came:
                heapq.heappush(todo, (
                    spent + price + TURN * (turn != step), there, turn,
                    (at, step)))
    return None


def _spans(wet: set[Square], land: set[Square]) -> list[list[Square]]:
    """Every way straight over the water, from bank to bank."""
    out = []
    for x, y in sorted(land):
        for dx, dy in ((1, 0), (0, 1)):
            row = [(x, y)]
            while (row[-1][0] + dx, row[-1][1] + dy) in wet:
                row.append((row[-1][0] + dx, row[-1][1] + dy))
            end = row[-1][0] + dx, row[-1][1] + dy
            # Not at a bend, where the banks are not on a level.
            straight = all((a + dy * i, b + dx * i) in wet
                           for a, b in row[1:] for i in (-1, 1))
            if len(row) == WIDE + 1 and end in land and straight:
                out.append([*row, end])
    return out


def _parts(land: set[Square]) -> dict[Square, int]:
    """Which piece of the land each square is in."""
    part: dict[Square, int] = {}
    for n, first in enumerate(sorted(land)):
        todo = [first] if first not in part else []
        while todo:
            at = todo.pop()
            if at in part:
                continue
            part[at] = n
            todo += [s for i, j in _AROUND
                     if (s := (at[0] + i, at[1] + j)) in land]
    return part


def _bridges(site: Site, wet: set[Square], land: set[Square],
             streets: set[Square]) -> list[list[Square]]:
    """Where to cross: each street that was cut, and then wherever a
    piece of the land would be left alone."""
    part = _parts(land)
    rng = random.Random(f"{site.id}:bridges")
    spans = _spans(wet, land)
    rng.shuffle(spans)
    # Those of a street first, on both banks if it can be.
    spans.sort(key=lambda s: -sum(at in streets for at in s))
    taken: list[list[Square]] = []
    for span in spans:
        ends = part[span[0]], part[span[-1]]
        apart = min((abs(s[0][0] - span[0][0]) + abs(s[0][1] - span[0][1])
                     for s in taken), default=FAR)
        trodden = sum(at in streets for at in (span[0], span[-1]))
        if ends[0] == ends[1] and apart < (NEAR if trodden == 2 else FAR):
            continue
        if ends[0] == ends[1] and not trodden:
            continue
        taken.append(span)
        for at, n in part.items():
            if n == ends[1]:
                part[at] = ends[0]
    return taken


def _under_the_wall(corners: list[tuple[int, int]], wet: set[Square],
                    ) -> list[tuple[int, float, float]]:
    """Where the water goes from one side of a wall to the other: which
    side of the wall, where along it, and half of how wide."""
    out = []
    for n, (ax, ay) in enumerate(corners):
        bx, by = corners[(n + 1) % len(corners)]
        long = abs(bx - ax) + abs(by - ay)
        if not long or ax != bx and ay != by:
            continue
        flat = ay == by
        start = min(ax, bx) if flat else min(ay, by)
        through = [i for i in range(long) if all(
            ((start + i, ay + side) if flat else (ax + side, start + i))
            in wet for side in (-1, 0))]
        while through:
            first = last = through.pop(0)
            while through and through[0] == last + 1:
                last = through.pop(0)
            middle = (first + last + 1) / 2 / long
            if (bx, by) < (ax, ay):
                middle = 1 - middle
            out.append((n, middle, (last - first + 1) / 2 + QUAY))
    return out


def _wall_in(surface: Level, wet: set[Square]) -> None:
    """Give the water straight banks, with a quay of stone on each."""
    paper = box(0, 0, surface.width, surface.height)
    water = unary_union([box(x, y, x + 1, y + 1) for x, y in wet]).buffer(
        QUAY, join_style="mitre")
    water = water.buffer(-0.3).buffer(0.6).buffer(-0.3).intersection(paper)
    surface.pools.append(Pool("water", water))
    # Not across it where it leaves the map.
    banks = linemerge(water.exterior.difference(
        paper.exterior.buffer(0.05)))
    for bank in getattr(banks, "geoms", (banks,)):
        surface.runs.append(Run("kerb", list(bank.coords)))


def dig_canal(site: Site, size_class: str, biome: Biome | None,
              keep_off: set[Square], chance: float | None = None) -> bool:
    """Lead a canal through a settlement, unless there is no room for
    it. ``keep_off`` are squares it must not take."""
    surface = site.surface
    rng = random.Random(f"{site.id}:canal")
    if chance is None:
        chance = 0.0 if biome in DRY else CHANCE.get(size_class, 0.0)
    if rng.random() >= chance:
        return False
    built = {s for b in site.buildings
             for s in b.base_shape.floor_tiles(b.base_rect)}
    built |= {(x + i, y + j) for x, y in built for i, j in _AROUND}
    all_: set[Square] = set()
    streets: set[Square] = set()
    for x, y, tile in surface.iter_world():
        all_.add((x, y))
        if tile.surface_type is SurfaceType.STREET:
            streets.add((x, y))
    free = all_ - built - keep_off
    wet: set[Square] = set()
    lean = rng.uniform(0.3, 0.7)
    for flat in rng.sample((True, False), 2):
        # From west to east it is the same with the map on its side.
        way = (_course(_turned(free), _turned(streets), surface.width,
                       surface.height, lean) if flat else
               _course(free, streets, surface.height, surface.width, lean))
        if way is not None:
            wet = {(x + i, y + j) for x, y in way
                   for i in range(WIDE) for j in range(WIDE)}
            wet = _turned(wet) if flat else wet
            break
    if not wet:
        return False
    land = {s for s in all_ - wet if surface.tile_at(*s).walkable
            and surface.tile_at(*s).feature is None}
    crossed = _bridges(site, wet, land, streets)
    for at in wet:
        surface.set_tile(*at, Tile(terrain=Terrain.WATER))
    _wall_in(surface, wet)
    if site.enclosure is not None:
        site.enclosure.water_gates = _under_the_wall(
            site.enclosure.polygon, wet)
    for span in crossed:
        (x0, y0), (x1, y1) = span[0], span[-1]
        for end in (span[0], span[-1]):
            surface.set_tile(*end, Tile(
                terrain=Terrain.FLOOR, surface_type=SurfaceType.STREET))
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        surface.decor.append(Decor(
            over_river(f"{site.id}:{x0}:{y0}", len(span)), int(mx), int(my),
            facing="east" if x0 == x1 else "", long=len(span),
            dx=mx - int(mx), dy=my - int(my)))
    under = {s for span in crossed for s in span}
    for x, y in sorted(wet):
        if rng.random() < MOORED and not any(
                (x + i, y + j) in under
                for i in range(-2, 3) for j in range(-2, 3)):
            along = (x, y - 2) in wet or (x, y + 2) in wet
            surface.decor.append(Decor(
                "boat", x, y, facing="south" if along else "east"))
    return True
