"""What the map marks in the wilds, each in its own piece of country.

A shrine, a camp or a den stands in the same kind of land as the hexes
round it (``wild.py``), with whatever goes through them. The *heart* is
the square of the thing itself; round it a *scene* is laid out, which
differs from one place to the next. The assemblers of the small sites
(``den.py``, ``sacred.py`` and so on) only name their scene.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable

from nhc.dungeon.model import Decor, GroundPatch, Rect, SurfaceType, Terrain
from nhc.hexcrawl.model import Biome
from nhc.sites._ground import fence_round, lay_path
from nhc.sites._lakes import wild_lake
from nhc.sites._rivers import wild_river
from nhc.sites._site import Site
from nhc.sites._tracks import wild_road
from nhc.sites._types import SiteTier
from nhc.sites.wild import (
    FINDS_OF, LANDFORMS_OF, Country, Holds, Square,
)

Scene = Callable[[Country, Square, str], None]

# One place in three has something else to be found.
FIND_CHANCE = 0.35
ROUND = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0),
         (-1, -1))


def assemble_place(
    site_id: str, rng: random.Random, *, kind: str, tag: str, scene: Scene,
    biome: Biome, tier: SiteTier, room: int = 3, road: bool = False,
    water: str = "", theme: str = "wilderness", beside: str = "",
) -> Site:
    """Lay out some country with ``tag`` on one square and a scene of
    ``room`` squares each way about it, ``beside`` the "road" or the
    "water" if it says so."""
    land = begin(site_id, rng, biome, tier, road, water, theme)
    heart = land.room_for(room, {
        "road": land.way, "water": land.water}.get(beside))
    kept = {(heart[0] + i, heart[1] + j) for i in range(-room, room + 1)
            for j in range(-room, room + 1)} - land.taken
    lie_of_the_land(land, kept, water)
    tile = land.surface.tile_at(*heart)
    tile.feature = tag
    land.taken.add(heart)
    scene(land, heart, tag)
    # Nothing wild grows over it.
    land.taken |= land.blob(heart, room) & kept
    return finish(land, site_id, kind, heart)


def begin(site_id: str, rng: random.Random, biome: Biome, tier: SiteTier,
          road: bool, water: str, theme: str) -> Country:
    land = Country(site_id, rng, biome, tier)
    land.surface.metadata.theme = theme
    if water == "river":
        # Across the map: mills and ferries stand to one side of it.
        wild_river(land, road=True)
    elif water == "lake":
        wild_lake(land, road)
    if road and water:
        land.road()
    elif road:
        wild_road(land)
    return land


def lie_of_the_land(land: Country, kept: set[Square], water: str) -> None:
    """Landforms and perhaps a find, clear of the ``kept`` squares."""
    land.taken |= kept
    forms = LANDFORMS_OF.get(land.biome, LANDFORMS_OF[Biome.GREENLANDS])
    for form in land.rng.sample(forms, 1 if water else 2):
        form(land)
    if land.rng.random() < FIND_CHANCE:
        finds = FINDS_OF.get(land.biome, FINDS_OF[Biome.GREENLANDS])
        land.rng.choice(finds)(land)
    land.taken -= kept


def finish(land: Country, site_id: str, kind: str, heart: Square) -> Site:
    land.undergrowth()
    land.small_life()
    land.wild_life()
    return Site(id=site_id, kind=kind, buildings=[], surface=land.surface,
                enclosure=None, open_country=True, heart=heart)


# ── help for the scenes ──────────────────────────────────────

def ring(c: Country, at: Square, reach: float, count: int,
         gap: float = 0.0) -> list[Square]:
    """Squares evenly round another; ``gap`` of the round, to the
    south, is left open."""
    start = math.pi / 2 + math.pi * gap
    sweep = math.tau * (1 - gap)
    steps = max(1, count - 1) if gap else count
    out: list[Square] = []
    for i in range(count):
        a = start + sweep * i / steps
        square = (at[0] + round(reach * math.cos(a)),
                  at[1] + round(reach * math.sin(a)))
        if square not in out and square != at:
            out.append(square)
    return out


def strewn(c: Country, at: Square, things: tuple[str, ...], count: int,
           spread: float = 1.6, holds: Holds = ()) -> None:
    """Things about a square, thinning outwards. The first of them
    ``holds`` what is given."""
    for _ in range(count):
        near = (at[0] + round(c.rng.gauss(0, spread)),
                at[1] + round(c.rng.gauss(0, spread * 0.85)))
        if c.put(c.rng.choice(things), *near, jitter=0.25, holds=holds):
            holds = ()


def bare_earth(c: Country, at: Square, reach: float,
               kind: str = "mud") -> None:
    squares = c.blob(at, reach) | {at}
    c.ground(kind, squares)


def track(c: Country, end: Square) -> None:
    """A trodden way from where one comes in to a place."""
    x, y = c.w // 2, c.h - 1
    squares = {(x, y)}
    while (x, y) != end:
        dx, dy = end[0] - x, end[1] - y
        if c.rng.random() * (abs(dx) + abs(dy)) < abs(dx):
            x += 1 if dx > 0 else -1
        else:
            y += 1 if dy > 0 else -1
        squares.add((x, y))
    standing = {(d.x, d.y) for d in c.surface.decor}
    squares -= c.water | c.way | standing
    for at in squares - {end}:
        c.surface.tile_at(*at).feature = None
    c.surface.patches.append(GroundPatch("dirt", squares, soft=True))
    c.taken |= squares


def prints(c: Country, end: Square) -> None:
    """The tracks of whatever goes home to ``end``, from a side of the
    map; they come and go."""
    x, y = c.rng.choice(((1, c.h // 2), (c.w - 2, c.h // 2),
                         (c.w // 2, c.h - 4)))
    while max(abs(end[0] - x), abs(end[1] - y)) > 3:
        dx, dy = end[0] - x, end[1] - y
        flat = c.rng.random() * (abs(dx) + abs(dy)) < abs(dx)
        if flat:
            x += 1 if dx > 0 else -1
            facing = "east" if dx > 0 else "west"
        else:
            y += 1 if dy > 0 else -1
            facing = "south" if dy > 0 else "north"
        if c.rng.random() < 0.7:
            c.put("paw-prints", x, y, facing=facing, jitter=0.15,
                  size=0.8)


def pave(c: Country, squares: set[Square]) -> None:
    for at in squares - c.water:
        if c.inside(at):
            tile = c.surface.tile_at(*at)
            tile.terrain = Terrain.FLOOR
            tile.surface_type = SurfaceType.OPUS_ROMANO


# ── clearings ────────────────────────────────────────────────

def mushroom_rings(c: Country, at: Square, tag: str) -> None:
    """One fairy ring, broken or whole, or one inside another."""
    whole = c.rng.random() < 0.6
    reach = c.rng.choice((2, 3))
    for x, y in ring(c, at, reach, reach * 6):
        if whole or c.rng.random() < 0.6:
            c.put("mushroom", x, y, jitter=0.2)
    if reach == 3 and c.rng.random() < 0.4:
        for x, y in ring(c, at, 1.5, 6):
            c.put("mushroom", x, y, jitter=0.2)
    if c.rng.random() < 0.5:
        c.ground("meadow", c.blob(at, reach + 1.5))


def herb_beds(c: Country, at: Square, tag: str) -> None:
    c.ground("meadow", c.blob(at, c.rng.uniform(3, 5)))
    strewn(c, at, ("flowers",), 14)
    for _ in range(c.rng.randint(0, 2)):
        if (other := c.spot(1)) is not None:
            strewn(c, other, ("flowers",), 7, 1.1)


def fallen_trunk(c: Country, at: Square, tag: str) -> None:
    """A big tree that came down, with its stump or its fellows."""
    x, y = at
    c.put("stump", x + c.rng.choice((-2, 2)), y + c.rng.randint(-1, 1),
          size=1.5)
    strewn(c, at, ("mushroom", "mushroom", "flowers"), c.rng.randint(3, 7))
    for _ in range(c.rng.randint(0, 2)):
        near = c.rng.choice(ring(c, at, 3, 10))
        c.put("fallen-tree", *near, long=2,
              facing=c.rng.choice(("north", "south", "east", "west")))


def bone_heap(c: Country, at: Square, tag: str) -> None:
    c.ground("mud", c.blob(at, c.rng.uniform(1.8, 3.2)))
    strewn(c, at, ("bones", "bones", "skull"), 14)
    if c.rng.random() < 0.4:    # whoever came looking for them
        strewn(c, at, ("sack",), 1, 2.5, c.rng.choice((
            (("gold", "3d6"),), (("rope", ""),), (("torch", ""),))))


# ── by the way ───────────────────────────────────────────────

def well_side(c: Country, at: Square, tag: str) -> None:
    x, y = at
    bare_earth(c, at, 1.7, "gravel")
    side = c.rng.choice((-1, 1))
    for thing, i, j, how in (
            ("trough", 2 * side, 0, {"facing": "east", "long": 2}),
            ("bench", -2 * side, c.rng.choice((-1, 0, 1)),
             {"facing": "east" if side > 0 else "west"}),
            ("urn", -side, 1, {})):
        if c.rng.random() < 0.65:
            c.put(thing, x + i, y + j, **how)


def signpost(c: Country, at: Square, tag: str) -> None:
    """Where people stop, and have left things."""
    more = c.rng.choice(("stone", "bench", "cairn", "none"))
    spot = (at[0] + c.rng.choice((-2, 2)), at[1])
    if more == "stone":
        c.put("rune-stone", *spot)
    elif more == "bench":
        c.put("bench", *spot, facing="south")
    elif more == "cairn":
        c.put("cairn", *spot)
    strewn(c, at, ("flowers", "small-boulder"), c.rng.randint(0, 4))


def landmark(c: Country, at: Square, tag: str) -> None:
    bare_earth(c, at, 2, "gravel")
    for x, y in ring(c, at, 2, 4):
        if c.rng.random() < 0.6:
            c.put("small-boulder", x, y, jitter=0.2)


# ── holy and strange ─────────────────────────────────────────

def holy_ground(c: Country, at: Square, tag: str) -> None:
    """Paving, a round of stones or bare turf, and what suits it."""
    x, y = at
    square = {(x + i, y + j) for i in range(-2, 3) for j in range(-2, 3)}
    paved = c.rng.random() < _PAVED.get(tag, 0.0)
    if paved:
        cut = c.rng.choice(("square", "round", "ruined"))
        if cut == "round":
            square = {s for s in square if math.dist(s, at) < 2.5}
        elif cut == "ruined":
            square = {s for s in square
                      if math.dist(s, at) < 1.5 or c.rng.random() < 0.6}
        pave(c, square)
        c.surface.patches = [
            p for p in c.surface.patches if p.squares - square]
        for patch in c.surface.patches:
            patch.squares -= square
    _ROUND_IT.get(tag, votive)(c, at)
    if c.rng.random() < 0.55:
        track(c, (x, y + 3 if y + 3 < c.h else y))


def votive(c: Country, at: Square) -> None:
    """What the faithful bring."""
    x, y = at
    for i in (-1, 1):
        if c.rng.random() < 0.6:
            c.put("candelabrum", x + i, y)
    strewn(c, (x, y + 1), ("flowers", "flowers", "urn"),
           c.rng.randint(2, 5), 1.2)
    how = c.rng.choice(("pillars", "trees", "stones", "none"))
    if how == "none":
        return
    for i, j in ((-3, -3), (3, -3), (-3, 3), (3, 3)):
        spot = (x + i, y + j)
        if how == "trees" and c.inside(spot):
            c.grow({spot}, 1.0, trees=1.0)
        elif c.rng.random() < 0.8:
            c.put({"pillars": "pillar"}.get(how, "small-boulder"), *spot)


def stone_circle(c: Country, at: Square) -> None:
    """The tallest stone in the middle of the others, or a row."""
    if c.rng.random() < 0.7:
        for spot in ring(c, at, 3.4, c.rng.randint(6, 10)):
            if c.rng.random() < 0.85:
                c.put("monolith" if c.rng.random() < 0.75 else "boulder",
                      *spot, jitter=0.15, size=c.rng.uniform(0.9, 1.3))
    else:
        for i in (-6, -4, -2, 2, 4, 6):
            c.put("monolith", at[0] + i, at[1] + round(i * 0.25),
                  jitter=0.15, size=c.rng.uniform(0.9, 1.3))


def cairns(c: Country, at: Square) -> None:
    bare_earth(c, at, 2.4, "gravel")
    for spot in c.rng.sample(ring(c, at, 3, 8), c.rng.randint(0, 3)):
        c.put("cairn", *spot, jitter=0.2)
    strewn(c, at, ("small-boulder",), c.rng.randint(4, 9), 1.8)


def crystal_bed(c: Country, at: Square) -> None:
    bare_earth(c, at, 3, "gravel")
    for _ in range(c.rng.randint(5, 11)):
        near = (at[0] + round(c.rng.gauss(0, 1.9)),
                at[1] + round(c.rng.gauss(0, 1.6)))
        c.put("crystal", *near, jitter=0.25, size=c.rng.uniform(0.7, 1.5))


def old_gate(c: Country, at: Square) -> None:
    """An arch, with the stones that hold it or held it."""
    things = c.rng.choice(("rune-stone", "obelisk", "pillar"))
    for spot in ring(c, at, 3, c.rng.choice((4, 6, 8))):
        c.put(things if c.rng.random() < 0.8 else "rubble", *spot)


def wonder(c: Country, at: Square) -> None:
    for spot in ring(c, at, 3, c.rng.choice((4, 6))):
        c.put(c.rng.choice(("pillar", "pillar", "rubble")), *spot)
    strewn(c, at, ("flowers", "rubble"), c.rng.randint(1, 5), 2)


_PAVED = {"shrine": 0.6, "portal": 0.8, "wonder": 0.8, "monolith": 0.15}
_ROUND_IT: dict[str, Callable[[Country, Square], None]] = {
    "monolith": stone_circle, "cairn": cairns, "crystals": crystal_bed,
    "portal": old_gate, "wonder": wonder,
}


# ── lairs and camps ──────────────────────────────────────────

def lair(nest: bool) -> Scene:
    """A hole among rocks that opens southwards, or a nest."""
    def scene(c: Country, at: Square, tag: str) -> None:
        x, y = at
        bare_earth(c, at, c.rng.uniform(2.8, 3.8))
        rocks = ((-2, 0), (-2, -1), (-1, -2), (0, -2), (1, -2), (2, -1),
                 (2, 0), (-2, 1), (2, 1))
        share = 0.35 if nest else 0.92
        for i, j in rocks:
            if c.rng.random() < share:
                c.put("boulder", x + i, y + j,
                      facing=c.rng.choice(("north", "south", "east", "west")),
                      size=c.rng.uniform(1.0, 1.6))
        if nest:
            c.surface.decor.append(Decor("nest", x, y, size=2.4))
            for i in c.rng.sample((-1, 0, 1), c.rng.randint(1, 2)):
                c.put("eggs", x + i, y + 1, jitter=0.2)
        strewn(c, (x, y + 2), ("bones", "bones", "skull"),
               c.rng.randint(2, 6), 1.7)
        if c.rng.random() < 0.7:
            prints(c, at)
        if c.rng.random() < 0.35:   # somebody who did not get away
            strewn(c, (x, y + 2), ("sack",), 1, 2, c.rng.choice((
                (("gold", "3d6"),), (("rations", ""),), (("dagger", ""),))))
    return scene


def camp(c: Country, at: Square, tag: str) -> None:
    """Tents about a fire: a lone traveller's, or a whole company's."""
    x, y = at
    tents = c.rng.choice((1, 2, 2, 3, 4))
    bare_earth(c, at, 2.5 + 0.7 * tents)
    spots = [(-4, 0, "east"), (0, -4, "south"), (4, 0, "west"),
             (-3, -3, "south"), (3, -3, "south")]
    pitched: list[Square] = []
    for i, j, facing in c.rng.sample(spots, len(spots)):
        clear = all(max(abs(i - a), abs(j - b)) > 2 for a, b in pitched)
        if len(pitched) < tents and clear and c.is_free(x + i, y + j, 1):
            c.put("tent", x + i, y + j, facing=facing, size=2.6)
            pitched.append((i, j))
    for thing, i, j, how in (
            ("logs", -2, 1, {"size": 1.4}), ("stump", 2, -1, {}),
            ("stump", 1, 2, {})):
        if c.rng.random() < 0.65:
            c.put(thing, x + i, y + j, **how)
    stores = [("crate", {}), ("barrel", {}), ("sack-pile", {}),
              ("woodpile", {"long": 2}), ("cart", {"facing": "east"}),
              ("horse", {"facing": "west"})]
    for thing, how in c.rng.sample(stores, min(tents, 3)):
        near = c.rng.choice(ring(c, at, 4, 9))
        if c.is_free(*near, 1):
            c.put(thing, *near, **how)


# ── plots: a wall or a fence, and rows inside ────────────────

def graves(c: Country, plot: Rect) -> Square:
    """A churchyard; returns the square of the open tomb."""
    fallen = c.rng.random() < 0.35
    gate = plot.x + plot.width // 2
    tomb = (gate + c.rng.randint(-2, 2),
            plot.y + plot.height // 2 - c.rng.randint(0, 1))
    c.taken.add(tomb)
    c.surface.tile_at(*tomb).feature = "tomb_entrance"
    way = {(gate, y) for y in range(tomb[1] + 2, plot.y2)}
    way |= {(x, tomb[1] + 2) for x in range(min(gate, tomb[0]),
                                            max(gate, tomb[0]) + 1)}
    lay_path(c.surface, way)
    c.taken |= way
    c.taken |= {(tomb[0] + i, tomb[1] + j) for i, j in ROUND}
    for x in (plot.x + 1, plot.x2 - 2):
        for y in (plot.y + 1, plot.y2 - 2):
            if c.rng.random() < 0.5:
                c.put("dead-tree", x, y, size=2.0)
    apart, wear = c.rng.choice((2, 3)), c.rng.uniform(0.1, 0.3)
    crosses = c.rng.choice((0.1, 0.35, 0.8))
    for y in range(plot.y + 1, plot.y2 - 1, apart):
        for x in range(plot.x + 1, plot.x2 - 1, 2):
            if c.rng.random() >= wear:
                c.put("grave-cross" if c.rng.random() < crosses
                      else "gravestone", x, y)
    before = len(c.surface.decor)
    fence_round(c.surface, plot, gap="south", gap_at=gate,
                thing="stone-wall" if c.rng.random() < 0.7 else "fence")
    if fallen:
        walls = c.surface.decor[before:]
        lost = c.rng.choice(walls)
        c.surface.decor.remove(lost)
        strewn(c, (lost.x, lost.y), ("rubble", "small-boulder"), 5)
    return tomb


def fruit_trees(c: Country, plot: Rect) -> Square:
    """Trees in rows; returns the one that the pickers are at."""
    stride = 3
    c.ground("meadow", {(x, y) for x in range(plot.x, plot.x2)
                        for y in range(plot.y, plot.y2)})
    rows = [(x, y) for y in range(plot.y + 1, plot.y2 - 1, stride)
            for x in range(plot.x + 1, plot.x2 - 1, stride)]
    middle = (plot.x + plot.width / 2, plot.y + plot.height / 2)
    heart = min(rows, key=lambda s: math.dist(s, middle))
    for at in rows:
        if at == heart or c.rng.random() < 0.9:
            c.surface.tile_at(*at).feature = "tree"
        c.taken.add(at)
    # Between the rows no square has a tree on it or beside it.
    lanes = [(x + 1, y + 1) for x, y in rows
             if x + 1 < plot.x2 - 1 and y + 1 < plot.y2 - 1]
    things: list[tuple[str, dict]] = [
        ("ladder", {}), ("basket", {"holds": (("apple", ""),)}),
        ("basket", {}), ("cart", {}), ("beehive", {}), ("beehive", {}),
        ("scarecrow", {})]
    c.rng.shuffle(things)
    for (thing, how), at in zip(
            things[:c.rng.randint(4, 6)], c.rng.sample(lanes, len(lanes))):
        if at != (heart[0], heart[1] + 1):
            c.put(thing, *at, facing=c.rng.choice(("north", "south")), **how)
    fence_round(c.surface, plot, gap="south",
                gap_at=plot.x + plot.width // 2,
                thing=c.rng.choice(("fence", "fence", "stone-wall", "hedge")))
    return heart


def assemble_plot(
    site_id: str, rng: random.Random, *, kind: str,
    fill: Callable[[Country, Rect], Square], sizes: tuple[range, range],
    biome: Biome, tier: SiteTier, road: bool = False, water: str = "",
    theme: str = "wilderness",
) -> Site:
    """Some country with an enclosed plot of ground in it."""
    land = begin(site_id, rng, biome, tier, road, water, theme)
    plot = land.plot_for(rng.choice(sizes[0]), rng.choice(sizes[1]))
    kept = {(x, y) for x in range(plot.x - 1, plot.x2 + 1)
            for y in range(plot.y - 1, plot.y2 + 1)} - land.taken
    lie_of_the_land(land, kept, water)
    for patch in land.surface.patches:
        patch.squares -= kept
    heart = fill(land, plot)
    track(land, (plot.x + plot.width // 2, plot.y2))
    # Nothing wild grows inside.
    land.taken |= kept
    return finish(land, site_id, kind, heart)
