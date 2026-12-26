"""Mountains of fire, and the holes that stars leave: scenes, as in
``landmarks.py``.

Lava is poured in shapes of its own (``Level.pools``), on the squares
whose middles it covers, and never so that nobody gets to the heart.
"""

from __future__ import annotations

import math

from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from nhc.dungeon.model import Pool, SurfaceType, Terrain
from nhc.hexcrawl.model import Biome
from nhc.sites._lakes import ON_ISLANDS
from nhc.sites._scene_help import raise_shape, some_of
from nhc.sites.places import ring, strewn, track
from nhc.sites.wild import Country, Square

# The floor of a crater, by its land.
_FLOORS = {Biome.SANDLANDS: "sand", Biome.DRYLANDS: "dirt",
           Biome.ICELANDS: "old-snow", Biome.DEADLANDS: "ash"}


# ── help ─────────────────────────────────────────────────────

def _step(c: Country, relief: str, at: Square, reach: float, heart: Square,
          kind: str) -> set[Square]:
    """Higher ground on high ground, or a bowl sunk into it."""
    squares = c.blob(at, reach, 0.85)
    c.high -= squares
    return raise_shape(c, relief, squares, heart, kind)


def _round(c: Country, at: Square, reach: float,
           flat: float = 0.85) -> Polygon:
    """An uneven round, as the shore of a pool."""
    waves = [(n, c.rng.uniform(0, math.tau), c.rng.uniform(0.03, 0.22 / n))
             for n in (2, 3, 5)]
    points = []
    for i in range(48):
        a = math.tau * i / 48
        far = reach * (1 + sum(s * math.sin(n * a + p) for n, p, s in waves))
        points.append((at[0] + 0.5 + far * math.cos(a),
                       at[1] + 0.5 + far * flat * math.sin(a)))
    return Polygon(points).buffer(0)


def _stream(c: Country, at: Square, degrees: float, long: float,
            wide: float) -> Polygon:
    """What runs from a place: it sways, and thins out."""
    x, y, a = at[0] + 0.5, at[1] + 0.5, math.radians(degrees)
    points, steps = [(x, y)], max(2, round(long))
    for _ in range(steps):
        a += c.rng.uniform(-0.4, 0.4)
        x, y = x + math.cos(a), y + math.sin(a)
        points.append((x, y))
    return unary_union([
        LineString(points[i:i + 2]).buffer(
            wide * (1 - 0.5 * i / steps) * c.rng.uniform(0.9, 1.1))
        for i in range(steps)])


def _under(c: Country, shape: Polygon) -> set[Square]:
    x0, y0, x1, y1 = shape.bounds
    return {(x, y) for x in range(int(x0) - 1, int(x1) + 2)
            for y in range(int(y0) - 1, int(y1) + 2)
            if c.inside((x, y))
            and shape.contains(Point(x + 0.5, y + 0.5))}


def _reached(c: Country, heart: Square, hot: set[Square]) -> bool:
    """Whether one gets to the heart from the way in."""
    todo = [(c.w // 2, c.h - 2)]
    seen = set(todo)
    while todo:
        x, y = todo.pop()
        if (x, y) == heart:
            return True
        for at in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if at not in seen and at not in hot and c.inside(at):
                seen.add(at)
                todo.append(at)
    return False


def pour(c: Country, heart: Square, *shapes: Polygon) -> set[Square]:
    """Lava in those shapes. A shape that would cut the heart off, after
    those before it, is left out."""
    hx, hy = heart
    keep = [Point(hx + 0.5, hy + 0.5).buffer(1.9),
            box(c.w // 2 - 3, c.h - 6, c.w // 2 + 4, c.h)]
    keep += [box(x - 0.6, y - 0.6, x + 1.6, y + 1.6)
             for x, y in c.water | c.way]
    dry, paper = unary_union(keep), box(0, 0, c.w, c.h)
    molten, hot = Polygon(), set()
    for shape in shapes:
        more = molten.union(shape).intersection(paper).difference(dry)
        # Without necks and spikes.
        more = more.buffer(-0.25).buffer(0.5).buffer(-0.25).difference(dry)
        squares = _under(c, more)
        if _reached(c, heart, squares):
            molten, hot = more, squares
    for at in hot:
        tile = c.surface.tile_at(*at)
        tile.terrain, tile.feature = Terrain.LAVA, None
        tile.surface_type = SurfaceType.NONE
    near = {(x + i, y + j) for x, y in hot
            for i in (-1, 0, 1) for j in (-1, 0, 1)}
    c.surface.decor = [d for d in c.surface.decor if (d.x, d.y) not in near]
    c.taken |= hot
    c.surface.pools += [
        Pool("lava", orient(Polygon(p.exterior)))
        for p in getattr(molten, "geoms", (molten,))
        if p.geom_type == "Polygon" and p.area > 0.6]
    return hot


def _crust(c: Country, hot: set[Square], reach: int = 1) -> None:
    """Black rock beside what is still molten."""
    c.ground("basalt", {
        (x + i, y + j) for x, y in hot for i in range(-reach, reach + 1)
        for j in range(-reach, reach + 1)
        if c.inside((x + i, y + j)) and c.rng.random() < 0.8})


def _thrown(c: Country, at: Square, near: float, far: float,
            count: int) -> None:
    """Stones it threw out, the larger ones nearer."""
    for _ in range(count):
        a, d = c.rng.uniform(0, math.tau), c.rng.uniform(near, far)
        spot = (round(at[0] + d * math.cos(a)), round(at[1] + d * math.sin(a)))
        large = c.rng.random() > (d - near) / max(0.1, far - near)
        c.put("boulder" if large else c.rng.choice(
            ("small-boulder", "rubble")), *spot, jitter=0.25)


# ── fire ─────────────────────────────────────────────────────

def volcano(c: Country, at: Square, tag: str) -> None:
    """A cone in two steps, a lake of fire in its crater, and what runs
    down its sides."""
    x, y = at
    middle = (x, y - 3)
    c.ground("ash", c.blob(middle, 13))
    _step(c, "knoll", middle, 10.5, at, "ash")
    _step(c, "knoll", middle, 8.0, at, "basalt")
    _step(c, "crater", middle, 5.8, at, "basalt")
    ways = c.rng.sample((180, 215, 270, 325, 0), c.rng.choice((0, 1, 1, 2)))
    hot = pour(c, at, _round(c, middle, c.rng.uniform(2.7, 3.4)), *(
        _stream(c, middle, way + c.rng.uniform(-15, 15),
                c.rng.uniform(10, 16), 1.25) for way in ways))
    _crust(c, hot)
    for spot in c.rng.sample(ring(c, middle, 9, 16), 3):
        c.put("fumarole", *spot, size=c.rng.uniform(1.4, 2.0), jitter=0.2)
    for spot in c.rng.sample(ring(c, middle, 11, 14), 2):
        c.put("basalt-columns", *spot, size=c.rng.uniform(1.6, 2.4))
    _thrown(c, middle, 6.5, 14, c.rng.randint(12, 20))
    strewn(c, at, ("obsidian", "rubble"), c.rng.randint(3, 5), 1.8)
    for spot in c.rng.sample(ring(c, middle, 13, 18), 5):
        c.put("dead-tree", *spot, size=c.rng.uniform(1.6, 2.4), jitter=0.3)
    track(c, (x, min(y + 7, c.h - 1)))


def cinder_cone(c: Country, at: Square, tag: str) -> None:
    """A young one, no higher than a house: hot, or gone cold."""
    x, y = at
    awake = c.rng.random() < 0.6
    c.ground("ash", c.blob(at, 7.5))
    _step(c, "knoll", at, 5.6, at, "ash")
    _step(c, "crater", at, 3.4, at, "basalt")
    if awake:
        way = c.rng.choice((180, 0, 270)) + c.rng.uniform(-25, 25)
        a = math.radians(way)
        mouth = (round(x + 6 * math.cos(a)), round(y + 5 * math.sin(a)))
        _crust(c, pour(c, at, _stream(c, mouth, way, c.rng.uniform(5, 9), 1.1),
                       ), 1)
    else:
        for spot in ring(c, at, 6, 14):
            if c.rng.random() < 0.4:
                c.put("fern", *spot, jitter=0.3)
    _thrown(c, at, 4.5, 8, c.rng.randint(7, 12))
    some_of(c, at, 2.2, ("obsidian", 0.6, {}), ("rubble", 0.7, {}),
            ("skull", 0.3, {}))


def lava_field(c: Country, at: Square, tag: str) -> None:
    """Black rock as far as one sees, and the fire under it showing."""
    c.ground("ash", c.blob(at, 11))
    c.ground("basalt", c.blob(at, 9))
    ways = [c.rng.uniform(0, 360)]
    for _ in range(c.rng.randint(2, 4)):
        ways.append(ways[-1] + c.rng.uniform(70, 130))
    shapes = []
    for n, way in enumerate(ways):
        a, d = math.radians(way), c.rng.uniform(4, 6.5)
        spot = (round(at[0] + d * math.cos(a)), round(at[1] + d * math.sin(a)))
        shapes.append(_round(c, spot, c.rng.uniform(1.3, 2.4)))
        if n % 2 == 0:
            shapes.append(_stream(c, spot, way + c.rng.uniform(40, 80),
                                  c.rng.uniform(5, 9), 0.95))
    pour(c, at, *shapes)
    for spot in c.rng.sample(ring(c, at, 3, 10), 2):
        c.put("spatter-cone", *spot, size=c.rng.uniform(1.1, 1.7), jitter=0.2)
    for spot in c.rng.sample(ring(c, at, 7, 14), 4):
        c.put("basalt-columns", *spot, size=c.rng.uniform(1.4, 2.6),
              jitter=0.2)
    strewn(c, at, ("obsidian", "small-boulder", "rubble", "crack"),
           c.rng.randint(8, 14), 4.5)


def fumaroles(c: Country, at: Square, tag: str) -> None:
    """The ground breathes, and smells of eggs."""
    c.ground("gravel", c.blob(at, 7))
    spots = [at, *c.rng.sample(ring(c, at, 4, 10), c.rng.randint(4, 6))]
    for spot in spots:
        c.ground("sulphur", c.blob(spot, c.rng.uniform(1.5, 2.6)))
    for spot in spots[1:]:
        c.put("fumarole", *spot, size=c.rng.uniform(1.2, 2.2), jitter=0.2)
    for spot in c.rng.sample(ring(c, at, 2.4, 9), 2):
        c.put(c.rng.choice(("puddle", "crack")), *spot, jitter=0.2)
    strewn(c, at, ("small-boulder", "crack", "bones", "rubble"),
           c.rng.randint(5, 9), 4)


# ── what fell ────────────────────────────────────────────────

def great_crater(c: Country, at: Square, tag: str) -> None:
    """A rim, walls in one step or two, and a peak where the ground
    sprang back, with what fell still on it."""
    floor = _FLOORS.get(c.biome, "gravel")
    c.ground("ash", c.blob(at, 12.5))
    _step(c, "knoll", at, 10.8, at, "gravel")
    _step(c, "crater", at, 8.8, at, floor)
    if c.rng.random() < 0.6:
        _step(c, "crater", at, 5.8, at, "ash" if floor != "ash" else "gravel")
    _step(c, "knoll", at, 2.6, at, "ash")
    lesser = 0
    for spot in c.rng.sample(ring(c, at, 14, 12), 12):
        if lesser < 3 and c.inside(spot, 3) and not (
                c.blob(spot, 3) & (c.high | c.way | c.water | c.taken)):
            lesser += bool(_step(c, "crater", spot, c.rng.uniform(2.2, 3),
                                 at, "ash"))
    for spot in ring(c, at, 10, 34):
        if c.rng.random() < 0.45:
            c.put(c.rng.choice(("boulder", "small-boulder", "rubble")),
                  *spot, jitter=0.3)
    _thrown(c, at, 11, 16, c.rng.randint(6, 12))
    strewn(c, at, ("obsidian", "crystal", "rubble", "small-boulder"),
           c.rng.randint(6, 10), 3.5)
    if c.rng.random() < 0.4:        # others came to look
        some_of(c, at, 6.5, ("tent", 0.8, {"size": 2.0, "facing": "south"}),
                ("cold-campfire", 0.8, {}), ("bones", 0.6, {}))


def crater_lake(c: Country, at: Square, tag: str) -> None:
    """Rain filled it, long after the fire went out."""
    x, y = at
    middle = (x, y - 4)
    _step(c, "knoll", middle, 9.4, at, "grass" if c.biome in (
        Biome.HILLS, Biome.FOREST, Biome.GREENLANDS) else "gravel")
    bowl = _step(c, "crater", middle, 7.2, at, "gravel")
    island = c.blob(middle, 1.5) if c.rng.random() < 0.65 else set()
    shore = {(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)}
    wet = _under(c, _round(c, middle, 4.9)) - island - shore
    c.high -= wet
    c.flood(wet & bowl if bowl else wet)
    if island:
        for thing, spot in zip(c.rng.choice(ON_ISLANDS),
                               (middle, (middle[0] + 1, middle[1]))):
            c.put(thing, *spot)
    for spot in ring(c, middle, 8, 26):
        if c.rng.random() < 0.35:
            c.put(c.rng.choice(("boulder", "small-boulder", "fern")),
                  *spot, jitter=0.25)
    c.reeds(0.12)
    some_of(c, at, 2, ("bench", 0.4, {"facing": "north"}),
            ("candelabrum", 0.4, {}), ("urn", 0.4, {}))
