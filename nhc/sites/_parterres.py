"""The gardens of the rich: clipped hedges about the grounds, and where
there is room a square of gravel with beds on both sides of it, or a
maze.

The hedges of a maze stand between the squares, as the walls about a
site do (``Level.walls``), so that one has to find the way.
"""

from __future__ import annotations

import math
import random

from nhc.dungeon.model import (
    Decor, GroundPatch, Level, Rect, Run, Terrain, edge_between,
)
from nhc.dungeon.placing import SIDES, Square, covered
from nhc.sites._ground import beside_doors
from nhc.sites._site import Site

HEDGE = "clipped-hedge"
LEAST = 7               # squares deep, for a garden to be laid out
DEEPEST = 13
MAZE = 0.45             # of the gardens that have the room
MIDDLES = ("fountain", "statue", "obelisk", "square-fountain")
Point = tuple[float, float]


def _hedge(surface: Level, points: list[Point]) -> None:
    surface.runs.append(Run(HEDGE, points))


def clip_the_ring(surface: Level) -> None:
    """One hedge in place of the bushes along the edge of the grounds,
    open wherever a path goes out."""
    w, h = surface.width, surface.height
    ring = ([(x, 1) for x in range(1, w - 1)]
            + [(w - 2, y) for y in range(2, h - 1)]
            + [(x, h - 2) for x in range(w - 3, 0, -1)]
            + [(1, y) for y in range(h - 3, 1, -1)])
    trodden = {s for p in surface.patches for s in p.squares}
    grown = [surface.tile_at(*s).feature == "bush" and s not in trodden
             for s in ring]
    for at in ring:
        if surface.tile_at(*at).feature == "bush":
            surface.tile_at(*at).feature = None
    if all(grown):
        _hedge(surface, [(x + .5, y + .5) for x, y in (*ring, ring[0])])
        return
    # Round from the first gap.
    start = grown.index(False)
    line: list[Point] = []
    for n in range(1, len(ring) + 1):
        at = (start + n) % len(ring)
        if grown[at]:
            line.append((ring[at][0] + .5, ring[at][1] + .5))
        elif line:
            if len(line) > 1:
                _hedge(surface, line)
            line = []


def _squares(r: Rect) -> set[Square]:
    return {(x, y) for x in range(r.x, r.x2) for y in range(r.y, r.y2)}


def _room(site: Site) -> Rect | None:
    """The deepest strip of garden right across the grounds. A path may
    go through it."""
    surface = site.surface
    off = beside_doors(site) | {
        s for d in surface.decor for s in covered(d)} | {
        (e.x, e.y) for e in surface.entities}
    walls = set().union(*(b.base_shape.floor_tiles(b.base_rect)
                          for b in site.buildings))
    x0, x1 = 4, surface.width - 4

    def clear(y: int) -> bool:
        return all((x, y) not in off and (x, y) not in walls
                   and surface.tile_at(x, y).terrain is Terrain.GRASS
                   for x in range(x0, x1))

    best, top = (0, 0), None
    for y in range(4, surface.height - 3):
        if y < surface.height - 4 and clear(y):
            top = y if top is None else top
        elif top is not None:
            best, top = max(best, (y - top, top)), None
    deep, y = best
    if deep < LEAST:
        return None
    deep = min(deep, DEEPEST)
    # An odd number of squares has one in the middle.
    return Rect(x0, y, x1 - x0, deep - 1 + deep % 2)


# ── beds ─────────────────────────────────────────────────────

def _loop(cx: float, cy: float, r: float, sides: int,
          turn: float = 0.0) -> list[Point]:
    return [(cx + r * math.cos(turn + math.tau * n / sides),
             cy + r * math.sin(turn + math.tau * n / sides))
            for n in range(sides + 1)]


def _flowers(surface: Level, squares: set[Square]) -> None:
    for at in squares:
        surface.tile_at(*at).feature = "flower"


def quarters(surface: Level, bed: Rect, thing: str) -> None:
    """Four square hedges about a cross of paths, with flowers in them."""
    mx, my = bed.x + bed.width // 2, bed.y + bed.height // 2
    for x0, x1 in ((bed.x, mx), (mx + 1, bed.x2)):
        for y0, y1 in ((bed.y, my), (my + 1, bed.y2)):
            a, b, c, d = x0 + .4, y0 + .4, x1 - .4, y1 - .4
            _hedge(surface, [(a, b), (c, b), (c, d), (a, d), (a, b)])
            _flowers(surface, {(x, y) for x in range(x0 + 1, x1 - 1)
                               for y in range(y0 + 1, y1 - 1)})
    surface.decor.append(Decor(thing, mx, my))


def rings(surface: Level, bed: Rect, thing: str) -> None:
    """A round hedge inside another, each open to one side."""
    cx, cy = bed.x + bed.width / 2, bed.y + bed.height / 2
    r = bed.height / 2 - .5
    for part, gap in ((r, 0.0), (r * .55, math.pi)):
        open_by = .8 / part
        _hedge(surface, [
            (cx + part * math.cos(gap + a), cy + part * math.sin(gap + a))
            for a in (open_by + (math.tau - 2 * open_by) * n / 40
                      for n in range(41))])
    _flowers(surface, {
        (x, y) for x in range(bed.x, bed.x2) for y in range(bed.y, bed.y2)
        if r * .55 + .5 < math.hypot(x + .5 - cx, y + .5 - cy) < r - .3})
    surface.decor.append(Decor(thing, int(cx), int(cy)))


def lozenge(surface: Level, bed: Rect, thing: str) -> None:
    """A lozenge in a square, and a clipped ball at each corner."""
    cx, cy = bed.x + bed.width / 2, bed.y + bed.height / 2
    half = bed.height / 2 - .5
    _hedge(surface, _loop(cx, cy, half, 4))
    _hedge(surface, _loop(cx, cy, half * .5, 4))
    for i in (-1, 1):
        for j in (-1, 1):
            _hedge(surface, _loop(
                cx + i * half * .82, cy + j * half * .82, .28, 10))
    _flowers(surface, {
        (x, y) for x in range(bed.x, bed.x2) for y in range(bed.y, bed.y2)
        if half * .5 + .7 < abs(x + .5 - cx) + abs(y + .5 - cy) < half - .7})
    surface.decor.append(Decor(thing, int(cx), int(cy)))


BEDS = (quarters, rings, lozenge)


# ── mazes ────────────────────────────────────────────────────

def maze(surface: Level, bed: Rect, way_in: str,
         rng: random.Random) -> None:
    """Hedges with a single way through them to the middle, from the
    middle of one of their sides."""
    squares = _squares(bed)
    heart = (bed.x + bed.width // 2, bed.y + bed.height // 2)
    walls = set()
    for x, y in squares:
        for dx, dy in SIDES.values():
            walls.add(edge_between((x, y), (x + dx, y + dy)))
    trail, seen = [heart], {heart}
    while trail:
        x, y = trail[-1]
        ahead = [s for dx, dy in SIDES.values()
                 if (s := (x + dx, y + dy)) in squares and s not in seen]
        # Only one way leads to the heart.
        if not ahead or len(trail) == 1 and len(seen) > 1:
            trail.pop()
            continue
        near = rng.choice(ahead)
        walls.discard(edge_between((x, y), near))
        seen.add(near)
        trail.append(near)
    door = {"west": (bed.x, heart[1]), "east": (bed.x2 - 1, heart[1]),
            "north": (heart[0], bed.y), "south": (heart[0], bed.y2 - 1)}[
                way_in]
    dx, dy = SIDES[way_in]
    walls.discard(edge_between(door, (door[0] + dx, door[1] + dy)))
    surface.walls |= walls
    # Each straight piece of hedge is one line.
    for side, (i, j) in (("north", (1, 0)), ("west", (0, 1))):
        mine = {(x, y) for x, y, s in walls if s == side}
        for x, y in sorted(mine):
            if (x - i, y - j) in mine:
                continue
            n = 0
            while (x + i * n, y + j * n) in mine:
                n += 1
            surface.runs.append(Run(
                HEDGE, [(x, y), (x + i * n, y + j * n)], 0.3))
    surface.decor.append(Decor("chest", *heart))


# ── the whole of it ──────────────────────────────────────────

def lay_out(site: Site) -> set[Square]:
    """Clip the hedges of a site, and lay out its garden. Returns the
    squares it takes."""
    surface = site.surface
    rng = random.Random(f"{site.id}:parterres")
    clip_the_ring(surface)
    room = _room(site)
    if room is None:
        return set()
    size = room.height
    cx = room.x + room.width // 2
    y = room.y
    # The beds are squares, the same number on both sides.
    while (room.width - size) // 2 <= size:
        size -= 2
    if size < LEAST:
        return set()
    each = min(2, (room.width - size) // 2 // (size + 1))
    wide = size // 2 + 1 + each * (size + 1)
    whole = Rect(cx - wide + 1, y, 2 * wide - 1, size)
    beds = [Rect(cx + side * (size // 2 + 1 + (size + 1) * n + size // 2 + 1)
                 - size // 2, y, size, size)
            for n in range(each) for side in (-1, 1)]
    # Where the path goes through, the trees stay.
    path = {s for p in surface.patches for s in p.squares}
    beds = [b for b in beds if not path & _squares(b)]
    square = Rect(cx - size // 2, y, 2 * (size // 2) + 1, size)
    ground = set().union(*map(_squares, (square, *beds)))
    ground |= {(i, j) for i, j in _squares(whole)
               if {(i - 1, j), (i + 1, j)} & ground}
    for i, j in ground:
        for at in ((i, j), (i, j - 1), (i, j + 1), (i - 1, j), (i + 1, j)):
            surface.tile_at(*at).feature = None
    draw = rng.sample(BEDS, len(BEDS))
    amid = rng.sample(MIDDLES, len(MIDDLES))
    small = rng.choice(("urn", "statue", "obelisk"))
    with_maze = size >= 9 and rng.random() < MAZE
    lawn: set[Square] = set()
    for n, bed in enumerate(beds):
        if with_maze and n < 2:
            maze(surface, bed, "west" if bed.x > cx else "east", rng)
            continue
        lawn |= _squares(bed)
        draw[n // 2](surface, bed, small)
    surface.patches.append(GroundPatch("gravel", ground - lawn - path))
    # A round square in the middle, with seats that look at the water.
    middle = y + size // 2
    surface.decor.append(Decor(amid[0], cx, middle, size=1.4))
    reach = size // 2 - 1
    for (dx, dy), facing in (((-1, -1), "south"), ((1, -1), "south"),
                             ((-1, 1), "north"), ((1, 1), "north")):
        surface.decor.append(Decor(
            "bench", cx + dx * 2, middle + dy * reach, facing=facing))
    return _squares(whole)
