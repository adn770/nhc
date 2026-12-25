"""Mills, barrows, springs: the places that need more than a stone.

Each is a row of :data:`LANDMARKS`: the scene laid out round its heart,
here or in ``sights.py`` (as in ``places.py``), the tag of the heart, by
which one uses it (``FEATURE_THINGS``, ``core/actions/_outdoors.py``),
and who may be there. To add one: a member of ``MinorFeatureType``, a
row here, a place in the pools of ``hexcrawl/_flowers.py``, a mark in
``crates/nhc-render/src/hexmap/marks.rs`` and its texts.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass

from nhc.dungeon.model import Decor, GroundPatch, Rect
from nhc.hexcrawl.model import Biome, MinorFeatureType as Minor
from nhc.sites._ground import fence_round
from nhc.sites import sights
from nhc.sites._livestock import herd, size_of
from nhc.sites._placement import squares_about
from nhc.sites._scene_help import (
    any_side, bed_of, field_near, nearest_water, one_of, some_of,
)
from nhc.sites._site import Site
from nhc.sites._skeletons import lay_bones
from nhc.sites._types import SiteTier
from nhc.sites._webs import hang_webs, web_wood
from nhc.sites.figures import CUT, draw
from nhc.sites.places import (
    Scene, assemble_place, assemble_plot, bare_earth, begin, finish,
    lie_of_the_land, pave, prints, ring, strewn, track,
)
from nhc.sites.wild import Country, Square


@dataclass(frozen=True)
class Landmark:
    tag: str
    scene: Scene | None = None
    room: int = 4
    # Or a fenced plot, with what fills it, and its widths and heights.
    fill: Callable[[Country, Rect], Square] | None = None
    sizes: tuple[range, range] = (range(14, 22), range(10, 15))
    beside: str = ""        # "road", "water"
    theme: str = "wilderness"
    # Who may be there: friends or foes, never both.
    folk: tuple[str, ...] = ()
    foes: tuple[str, ...] = ()
    chance: float = 0.5
    most: int = 1


def assemble_landmark(
    site_id: str, rng: random.Random, *, feature: Minor,
    biome: Biome = Biome.GREENLANDS, tier: SiteTier = SiteTier.SMALL,
    road: bool = False, water: str = "",
) -> Site:
    mark = LANDMARKS[feature]
    road = road or mark.beside == "road"
    if mark.beside == "water":
        water = water or "river"
    how = {"biome": biome, "tier": tier, "road": road, "water": water,
           "theme": mark.theme}
    if feature is Minor.HILL_FIGURE:
        return _figure(site_id, rng, mark.tag, **how)
    if feature is Minor.BARROW_FIELD:
        return _barrows(site_id, rng, mark.tag, **how)
    if mark.fill is not None:
        return assemble_plot(site_id, rng, kind="landmark", fill=mark.fill,
                             sizes=mark.sizes, **how)
    return assemble_place(
        site_id, rng, kind="landmark", tag=mark.tag, scene=mark.scene,
        room=mark.room, beside=mark.beside, **how)


def landmark_folk(
    site: Site, rng: random.Random, feature: Minor,
) -> list[tuple[str, Square]]:
    """Who is there, near the heart of it, if anybody is."""
    mark = LANDMARKS[feature]
    kinds = mark.folk or mark.foes
    if not kinds or rng.random() >= mark.chance:
        return []
    reach = max(3, mark.room)
    spots = squares_about(site.surface, site.heart, reach)
    kind = rng.choice(kinds)        # a band is of one kind
    count = min(len(spots), rng.randint(1, mark.most))
    return [(kind, at) for at in rng.sample(spots, count)]


# ── people ───────────────────────────────────────────────────

def watchpost(c: Country, at: Square, tag: str) -> None:
    """A tower of poles inside a stockade."""
    bare_earth(c, at, 3.6, "dirt")
    thing = c.rng.choice(("stakes", "stakes", "barricade"))
    for spot in ring(c, at, 4, 22, gap=0.16):
        if c.rng.random() < 0.9:
            c.put(thing, *spot, turn=math.degrees(math.atan2(
                spot[1] - at[1], spot[0] - at[0])) + 90)
    some_of(c, at, 2.4, ("tent", 0.7, {"size": 2.0, "facing": "south"}),
          ("cold-campfire", 0.7, {}), ("weapon-rack", 0.5, {}),
          ("crate", 0.6, {"holds": one_of(c, ("rations", ""), ("arrows", ""),
                                         ("lamp_oil", ""))}),
          ("bell", 0.4, {}), ("banner", 0.5, {}))


def windmill(c: Country, at: Square, tag: str) -> None:
    x, y = at
    bare_earth(c, at, 3.4, "dirt")
    c.taken |= {(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)}
    some_of(c, at, 3.2, ("sack-pile", 0.9, {}), ("cart", 0.6, {
        "facing": "east", "size": 1.5}), ("millstone", 0.5, {}),
          ("sack", 0.6, {}), ("horse", 0.3, {"facing": "west"}))
    for _ in range(c.rng.randint(1, 3)):
        field_near(c, at, c.rng.choice(("wheat", "wheat", "stubble")))
    track(c, (x, min(y + 3, c.h - 1)))


def vines(c: Country, plot: Rect) -> Square:
    """Rows of vines, with a lane across, where the vat stands."""
    lane = plot.y + plot.height // 2
    own = {(x, y) for x in range(plot.x + 1, plot.x2 - 1)
           for y in range(plot.y + 1, plot.y2 - 1)}
    c.ground("grass", {(x, y) for x in range(plot.x, plot.x2)
                       for y in range(plot.y, plot.y2)})
    for rows in ({s for s in own if s[1] < lane},
                 {s for s in own if s[1] > lane}):
        c.surface.patches.append(GroundPatch("vineyard", rows))
    heart = (plot.x + c.rng.randint(4, plot.width - 5), lane)
    c.surface.tile_at(*heart).feature = "vat"
    for thing in c.rng.sample(("basket", "basket", "cart", "barrel",
                               "ladder", "scarecrow"), 4):
        c.put(thing, plot.x + c.rng.randint(1, plot.width - 2), lane)
    _enclose(c, plot, c.rng.choice(("stone-wall", "stone-wall", "hedge")))
    return heart


def flock(c: Country, plot: Rect) -> Square:
    heart = (plot.x + plot.width // 2, plot.y + plot.height // 2)
    c.surface.tile_at(*heart).feature = "manger"
    c.ground("grass" if c.rng.random() < 0.5 else "meadow",
             {(x, y) for x in range(plot.x, plot.x2)
              for y in range(plot.y, plot.y2)})
    c.taken.add(heart)
    for beast in herd(c.rng, c.rng.randint(4, 10)):
        c.put(beast, c.rng.randint(plot.x + 1, plot.x2 - 2),
              c.rng.randint(plot.y + 1, plot.y2 - 2), facing=any_side(c),
              size=size_of(beast))
    c.put("hayrick", plot.x + 1, plot.y + 1, size=1.5)
    if c.rng.random() < 0.6:
        c.put("kennel", plot.x2 - 2, plot.y + 1)
    _enclose(c, plot, c.rng.choice(("stone-wall", "fence", "fence")))
    return heart


def _enclose(c: Country, plot: Rect, thing: str) -> None:
    fence_round(c.surface, plot, gap="south",
                gap_at=plot.x + plot.width // 2, thing=thing)


def apiary(c: Country, at: Square, tag: str) -> None:
    c.ground("meadow", c.blob(at, c.rng.uniform(4.5, 6)))
    rows, wide = c.rng.choice(((1, 3), (2, 2), (2, 3), (3, 2)))
    for j in range(rows):
        for i in range(-wide, wide + 1):
            c.put("beehive", at[0] + i * 2,
                  at[1] - 2 * j, jitter=0.1)
    strewn(c, at, ("flowers",), 16, 3)
    some_of(c, at, 3.4, ("bench", 0.6, {"facing": "south"}),
          ("jar", 0.5, {"holds": (("honeycomb", ""),)}))


def felled_wood(c: Country, at: Square, tag: str) -> None:
    """Where there was a wood, stumps."""
    c.ground("forest-floor", c.blob(at, 6))
    for spot in sorted(c.blob(at, 6.5)):
        if c.rng.random() < 0.15:
            c.put("stump", *spot, jitter=0.25, size=c.rng.uniform(0.9, 1.4))
    some_of(c, at, 3, ("logs", 0.9, {"size": 1.6, "facing": any_side(c)}),
          ("tent", 0.8, {"size": 2.2, "facing": "south"}),
          ("cold-campfire", 0.7, {}), ("grindstone", 0.6, {}),
          ("fallen-tree", 0.7, {"size": 2.2, "facing": any_side(c)}),
          ("cart", 0.5, {"facing": "east", "size": 1.4}))


def charcoal(c: Country, at: Square, tag: str) -> None:
    """Heaps of wood under turf, that smoulder for days."""
    c.ground("ash", c.blob(at, c.rng.uniform(4, 5.5)))
    spots = ring(c, at, 4, 7)
    for spot in c.rng.sample(spots, c.rng.randint(0, 2)):
        c.put("charcoal-kiln", *spot, size=c.rng.uniform(1.8, 2.4))
    some_of(c, at, 3, ("woodpile", 0.9, {"long": 2}), ("logs", 0.8, {
        "size": 1.4}), ("sack-pile", 0.7, {}), ("basket", 0.5, {}),
          ("tent", 0.5, {"size": 2.0, "facing": "south"}))


def quarry(c: Country, at: Square, tag: str) -> None:
    """A face of rock to the north, and what was cut from it."""
    x, y = at
    c.ground("gravel", c.blob(at, 5.5))
    for deep, reach in enumerate((4.6, 3.6)):
        for turn in range(200, 341, 11 if deep else 9):
            a = math.radians(turn + c.rng.uniform(-3, 3))
            c.put("boulder", x + round(reach * 1.3 * math.cos(a)),
                  y + round(reach * math.sin(a)),
                  size=c.rng.uniform(1.0, 1.7 - 0.5 * deep), jitter=0.15,
                  facing=any_side(c))
    strewn(c, (x, y + 1), ("rubble", "small-boulder", "small-boulder"),
           c.rng.randint(5, 10), 2.4)
    some_of(c, at, 2.4, ("cart", 0.6, {"facing": "west", "size": 1.5}),
          ("ore", 0.6, {}), ("ladder", 0.5, {}), ("crate", 0.5, {}),
          ("square-pillar", 0.6, {"facing": "east"}))


def hanging_place(c: Country, at: Square, tag: str) -> None:
    bare_earth(c, at, 2.4, "dirt")
    x, y = at
    for i in c.rng.sample((-3, 3), c.rng.randint(0, 2)):
        c.put("gallows", x + i, y, size=1.8)
    strewn(c, (x, y + 1), ("bones", "skull", "rope"),
           c.rng.randint(1, 5), 1.8)
    some_of(c, at, 3, ("cage", 0.6, {}), ("dead-tree", 0.6, {"size": 2.2}),
          ("grave-mound", 0.7, {}), ("grave-mound", 0.5, {}),
          ("stocks", 0.4, {}))


def wagon(c: Country, at: Square, tag: str) -> None:
    """It went no further, and somebody has been through it since."""
    bare_earth(c, at, 2.6, "dirt")
    strewn(c, at, ("crate", "barrel", "sack", "basket", "rubble"),
           c.rng.randint(4, 8), 2, one_of(
               c, ("gold", "3d6"), ("rope", ""), ("potion_healing", ""),
               ("rations", "")))
    if c.rng.random() < 0.6:
        strewn(c, at, ("bones", "skull", "bloodstain"), 3, 2)
    if c.rng.random() < 0.5:
        prints(c, at)


def outlaws(c: Country, at: Square, tag: str) -> None:
    """Tents behind a barricade, and a chest that is not theirs."""
    x, y = at
    bare_earth(c, at, 4.4)
    for spot in ring(c, at, 5, 20, gap=0.3):
        if c.rng.random() < 0.6:
            c.put(c.rng.choice(("barricade", "stakes", "boulder")), *spot,
                  turn=math.degrees(math.atan2(spot[1] - y, spot[0] - x)) + 90)
    for i, j, facing in c.rng.sample(
            ((-3, 0, "east"), (3, 0, "west"), (0, -3, "south")),
            c.rng.randint(2, 3)):
        c.put("tent", x + i, y + j, size=2.2, facing=facing)
    c.put("chest", x + c.rng.choice((-2, 2)), y - 2, facing="south",
          holds=(("gold", c.rng.choice(("4d6", "6d6"))),) + one_of(
              c, ("potion_healing", ""), ("gem_garnet", ""),
              ("ring_protection", ""), ("short_sword", ""),
              ("scroll_sleep", "")))
    some_of(c, at, 2, ("logs", 0.7, {}), ("cask", 0.6, {}),
          ("cage", 0.3, {}), ("sack-pile", 0.5, {}))


# ── what others left ─────────────────────────────────────────

# How a barrow has come down to us → its door, and how many there are of
# each kind in ten.
DOORS = {"sealed": "barrow-door", "open": "open-barrow-door",
         "covered": "turf-door", "fallen": "barrow-pit"}
STATES = ("sealed",) * 4 + ("open",) * 3 + ("covered",) * 2 + ("fallen",)


# What lies about them where no heather grows.
_MOOR = {Biome.ICELANDS: ("gravel",), Biome.DEADLANDS: ("mud", "gravel"),
         Biome.MOUNTAIN: ("grass",)}


def raise_mound(c: Country, door: Square, wide: float, state: str,
                *, heart: bool = False) -> set[Square]:
    """A round barrow with its door to the south, and the squares that
    it takes. The door of the ``heart`` is drawn by its tag."""
    x, y = door
    # The door stands in the rim of it; a fallen one is entered by its top.
    middle = y if state == "fallen" else y - wide * 0.43
    own = {(i, j) for i in range(x - 6, x + 7) for j in range(y - 9, y + 7)
           if math.dist((i, j), (x, middle)) <= wide / 2 + 0.3}
    c.taken.discard(door)
    c.surface.decor.append(Decor(
        c.covered("fallen-barrow" if state == "fallen" else "barrow-mound"),
        x, y, dy=middle - y, size=wide))
    if not heart:
        c.put(DOORS[state], x, y, size=max(1.2, wide / 4.4))
    own |= {(x + i, y + 1) for i in (-1, 0, 1)}
    c.taken |= own
    if state == "open":
        # What the robbers threw out, and what they left behind.
        for i in (-1, 1):
            if c.rng.random() < 0.6:
                c.put(c.rng.choice(("rubble", "bones", "urn", "skull")),
                      x + i, y + 2, jitter=0.2)
    return own


def barrow(c: Country, at: Square, tag: str) -> None:
    """One mound by itself, with a stone upon it and a slab for a door."""
    x, y = at
    wide = c.rng.uniform(6.2, 7.6)
    c.ground(_MOOR.get(c.biome, ("heath",))[0], c.blob((x, y - 2), 5))
    raise_mound(c, at, wide, "sealed", heart=True)
    for i in (-1, 1):
        c.put("monolith", x + i, y + 2, size=1.1)
        if c.rng.random() < 0.7:
            c.put("urn", x + 2 * i, y + 2, holds=one_of(
                c, ("gold", "2d6"), ("gem_garnet", ""), ("candles", "")))
    if c.rng.random() < 0.5:
        c.put("skull", x, y + 3)


def battlefield(c: Country, at: Square, tag: str) -> None:
    c.ground("mud", c.blob(at, 6))
    for spot in sorted(c.blob(at, 7.5)):
        if c.rng.random() < 0.13:
            c.put(c.rng.choice(("bones", "bones", "skull", "stakes",
                                "rubble")), *spot, jitter=0.25)
    line = c.rng.choice((-3, 3))
    for i in range(-5, 6, 2):
        if c.rng.random() < 0.55:
            c.put("barricade", at[0] + i, at[1] + line)
    some_of(c, at, 4, ("catapult", 0.4, {"size": 2.0, "facing": any_side(c)}),
          ("cart", 0.5, {"turn": 25.0}),
          ("banner", 0.6, {"turn": c.rng.uniform(-40, 40)}),
          ("grave-mound", 0.6, {}), ("grave-mound", 0.5, {}))
    for _ in range(2):
        if (spot := c.spot(0)) is not None:
            c.surface.tile_at(*spot).buried = [c.rng.choice(
                ("shield", "sword", "helmet", "gold", "mace"))]


def colossus(c: Country, at: Square, tag: str) -> None:
    """The head lies where it fell; the feet still stand."""
    x, y = at
    side = c.rng.choice((-1, 1))
    pave(c, {(x + i - 6 * side, y + j) for i in range(-1, 2)
             for j in range(-1, 2) if c.rng.random() < 0.8}
         - {(c.w // 2, j) for j in range(c.h)})
    for j in (-1, 1):
        c.put("pedestal", x - 6 * side, y + j, size=1.8)
    # The body, in pieces between them.
    for i, thing, size in ((-4, "boulder", 1.7), (-3, "rubble", 1.4),
                           (-2, "boulder", 1.9)):
        c.put(thing, x + i * side, y + c.rng.randint(-1, 1), size=size)
    strewn(c, at, ("rubble", "small-boulder"), c.rng.randint(5, 10), 3)
    for spot in c.rng.sample(ring(c, at, 5, 8), c.rng.randint(0, 3)):
        c.put("pillar", *spot)


def stone_people(c: Country, at: Square, tag: str) -> None:
    """Statues that nobody carved: running, or with a hand up."""
    if c.rng.random() < 0.5:
        pave(c, {s for s in c.blob(at, 4) if c.rng.random() < 0.6})
    for _ in range(c.rng.randint(6, 11)):
        near = (at[0] + round(c.rng.gauss(0, 3)),
                at[1] + round(c.rng.gauss(0, 2.4)))
        c.put(c.rng.choice(("statue", "stone-figure", "stone-guardian")),
              *near, jitter=0.15, size=c.rng.uniform(0.9, 1.2),
              holds=one_of(c, ("gold", "2d6"), ("dagger", ""), ("torch", ""))
              if c.rng.random() < 0.3 else ())
    strewn(c, at, ("rubble", "small-boulder", "bones"), 6, 3)
    if c.rng.random() < 0.6:
        prints(c, at)


def witches(c: Country, at: Square, tag: str) -> None:
    bare_earth(c, at, 3.2)
    lights = c.rng.choice((3, 5, 6, 7))
    for spot in ring(c, at, 2.6, lights):
        c.put(c.rng.choice(("candelabrum", "candelabrum", "skull")), *spot)
    for spot in ring(c, at, 4.4, c.rng.randint(5, 9)):
        c.put(c.rng.choice(("dead-tree", "rune-stone", "monolith")), *spot,
              size=1.4, jitter=0.2)
    some_of(c, at, 3.6, ("cauldron", 0.8, {}), ("jar", 0.5, {}),
          ("cage", 0.4, {}), ("mushroom", 0.8, {}), ("mushroom", 0.8, {}))


def hedge_maze(c: Country, at: Square, tag: str) -> None:
    """One way in, from the south, and one way to the middle."""
    wide = tall = 4         # cells to each side of the middle, by twos
    x0, y0 = at[0] - wide, at[1] - tall
    n = wide + 1            # cells in a row, two squares apart
    cells = {(i, j) for i in range(n) for j in range(n)}
    middle = (n // 2, n // 2)
    shut = {(x, y) for x in range(-1, 2 * n) for y in range(-1, 2 * n)}
    todo, seen = [middle], {middle}
    shut.discard((2 * middle[0], 2 * middle[1]))
    far, deepest = middle, 0
    while todo:
        i, j = todo[-1]
        near = [(i + a, j + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))
                if (i + a, j + b) in cells - seen]
        # The middle has one door.
        if not near or ((i, j) == middle and len(seen) > 1):
            todo.pop()
            continue
        nxt = c.rng.choice(near)
        shut -= {(i + nxt[0], j + nxt[1]), (2 * nxt[0], 2 * nxt[1])}
        seen.add(nxt)
        todo.append(nxt)
        if nxt[1] == n - 1 and len(todo) > deepest:
            far, deepest = nxt, len(todo)
    shut.discard((2 * far[0], 2 * n - 1))
    hedge = {(x0 + i, y0 + j) for i, j in shut}
    inside = {(x0 + i, y0 + j) for i in range(-2, 2 * n + 1)
              for j in range(-2, 2 * n + 1)}
    own = {s for s in inside if c.inside(s)}
    c.drain((own & (c.water | c.way)) - {at})
    c.surface.decor = [d for d in c.surface.decor if (d.x, d.y) not in own]
    for spot in own - {at}:
        c.surface.tile_at(*spot).feature = None
    c.ground("gravel", own - hedge)
    c.taken |= own
    for spot in hedge:
        if c.inside(spot):
            c.surface.tile_at(*spot).blocked = True
    c.surface.decor += _hedges(hedge & own)
    dead_ends = [s for s in sorted(own - hedge - {at}) if sum(
        (s[0] + a, s[1] + b) in hedge
        for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))) == 3]
    for spot in c.rng.sample(dead_ends, min(2, len(dead_ends))):
        c.surface.decor.append(Decor("urn", *spot, holds=one_of(
            c, ("gold", "3d6"), ("gem_topaz", ""), ("potion_healing", ""),
            ("scroll_teleportation", ""))))


def _hedges(squares: set[Square]) -> list[Decor]:
    """Hedges along rows and columns, of eight squares at most."""
    out: list[Decor] = []
    done: set[Square] = set()
    for flat in (True, False):
        a, b = (1, 0) if flat else (0, 1)
        for x, y in sorted(squares):
            if (x - a, y - b) in squares and (x - a, y - b) not in done:
                continue
            run = [(x, y)]
            while (run[-1][0] + a, run[-1][1] + b) in squares and (
                    len(run) < 8):
                run.append((run[-1][0] + a, run[-1][1] + b))
            if len(run) < 2 and (flat or run[0] in done):
                continue
            if run[0] in done and run[-1] in done and len(run) == 2:
                continue
            middle, half = (len(run) - 1) // 2, (len(run) - 1) % 2 / 2
            i, j = run[middle]
            out.append(Decor(
                "hedge", i, j, facing="" if flat else "east", long=len(run),
                dx=half * a, dy=half * b))
            if flat:
                done |= set(run)
    return out


def _barrows(site_id: str, rng: random.Random, tag: str, *, biome: Biome,
             tier: SiteTier, road: bool, water: str, theme: str) -> Site:
    """A bare moor with the barrows of a people nobody remembers."""
    land = begin(site_id, rng, biome, tier, road, water, theme)
    for _ in range(rng.randint(2, 4)):
        land.ground(rng.choice(_MOOR.get(biome, ("heath", "heath", "meadow"))),
                    land.blob(land.anywhere(), rng.uniform(4, 8)))
    heart = land.room_for(5)
    raise_mound(land, heart, 7.6, "sealed", heart=True)
    land.surface.tile_at(*heart).feature = tag
    for _ in range(rng.randint(11, 16)):
        wide = rng.choice((4.2, 5.0, 5.0, 5.8, 6.6))
        reach = math.ceil(wide / 2)
        for _ in range(60):
            x = rng.randint(reach + 1, land.w - reach - 2)
            y = rng.randint(2 * reach + 1, land.h - reach - 3)
            # Not one against another: there is a path between them.
            if land.is_free(x, y - reach, reach + 1):
                state = rng.choice(STATES)
                raise_mound(land, (x, y - reach if state == "fallen" else y),
                            wide, state)
                break
    for _ in range(rng.randint(3, 6)):
        if (spot := land.spot(0)) is not None:
            land.put(rng.choice(("monolith", "small-boulder", "bones",
                                 "grave-mound")), *spot)
    site = finish(land, site_id, "landmark", heart)
    for tile in land.surface.iter_tiles():
        if tile.feature == "tree":      # nothing hides the barrows
            tile.feature = None
    return site


def _figure(site_id: str, rng: random.Random, tag: str, *, biome: Biome,
            tier: SiteTier, road: bool, water: str, theme: str) -> Site:
    """A hillside with a horse, a giant or a sun cut into its turf."""
    land = begin(site_id, rng, biome, tier, road, water, theme)
    kind = {Biome.SANDLANDS: "gravel", Biome.ICELANDS: "gravel",
            Biome.DRYLANDS: "sand"}.get(biome, "chalk")
    heart = None
    for name in rng.sample(sorted(CUT), len(CUT)):
        if heart := draw(land, CUT[name], kind):
            break
    if heart is None:
        heart = land.room_for(2)
        own = land.blob(heart, 1.6) | {heart}
        land.surface.patches.append(GroundPatch(kind, own, soft=True))
        land.taken |= own
    else:       # the tag draws it
        land.surface.decor = [d for d in land.surface.decor
                              if (d.x, d.y) != heart]
    land.surface.tile_at(*heart).feature = tag
    cut = land.surface.patches[-1]
    lie_of_the_land(land, set(), water)
    for patch in land.surface.patches:
        if patch is not cut:
            patch.squares -= cut.squares
    return finish(land, site_id, "landmark", heart)


# ── nature ───────────────────────────────────────────────────

def hot_spring(c: Country, at: Square, tag: str) -> None:
    c.taken |= {(at[0] + i, at[1] + j) for i in (-1, 0, 1)
                for j in (-1, 0, 1)}
    c.ground("grass" if c.biome is Biome.ICELANDS else "gravel",
             c.blob(at, 4))
    for spot in ring(c, at, 2.4, 14):
        if c.rng.random() < 0.65:
            c.put("small-boulder", *spot, jitter=0.2,
                  size=c.rng.uniform(0.9, 1.4))
    for spot in c.rng.sample(ring(c, at, 4, 8), c.rng.randint(1, 3)):
        c.put("hot-spring", *spot, size=c.rng.uniform(1.0, 1.7))
    strewn(c, at, ("fern", "flowers"), 5, 3)


def great_tree(c: Country, at: Square, tag: str) -> None:
    """Nothing else grows in its shade but mushrooms."""
    c.ground("forest-floor", c.blob(at, 4.4))
    c.taken |= {(at[0] + i, at[1] + j) for i in (-1, 0, 1)
                for j in (-1, 0, 1)}
    strewn(c, at, ("mushroom", "fern", "flowers"), c.rng.randint(6, 12), 3)
    kept = c.rng.choice(("offerings", "bench", "graves", "none"))
    if kept == "offerings":
        some_of(c, at, 2.8, *((thing, 0.8, {}) for thing in (
            "candelabrum", "urn", "candelabrum", "idol")))
    elif kept == "bench":
        some_of(c, at, 2.8, ("bench", 1, {"facing": "south"}),
              ("table", 0.6, {}))
    elif kept == "graves":
        some_of(c, at, 3, *[("gravestone", 0.7, {})] * 4)


def crater(c: Country, at: Square, tag: str) -> None:
    """Burnt earth, a rim of stones, and what was near thrown outwards."""
    x, y = at
    reach = c.rng.uniform(3.2, 4.4)
    c.ground("dirt", c.blob(at, reach + 1.4))
    c.ground("ash", c.blob(at, reach - 0.8))
    for spot in ring(c, at, reach, 26):
        if c.rng.random() < 0.6:
            c.put(c.rng.choice(("small-boulder", "small-boulder", "boulder",
                                "rubble")), *spot, jitter=0.25)
    thrown = "fallen-tree" if c.biome in (
        Biome.FOREST, Biome.GREENLANDS, Biome.HILLS) else "rubble"
    for spot in c.rng.sample(ring(c, at, reach + 2, 12), 5):
        c.put(thrown, *spot, size=1.6, facing="south", turn=math.degrees(
            math.atan2(spot[1] - y, spot[0] - x)))
    strewn(c, at, ("crystal", "rubble"), c.rng.randint(1, 4), 1.4)


def skeleton(c: Country, at: Square, tag: str) -> None:
    """A whole one, longer than a house, with its skull at the heart."""
    # The land may have had a smaller one already: one is enough.
    c.surface.decor[:] = [
        d for d in c.surface.decor if not d.thing.endswith("-skeleton")]
    lay_bones(c, at, (12.0, 11.0, 10.0, 9.0, 8.0, 7.0, 6.0, 5.0, 4.0))
    strewn(c, at, ("bones", "small-boulder"), c.rng.randint(3, 7), 2.6)
    if c.rng.random() < 0.5:    # somebody sleeps under the ribs
        some_of(c, at, 3, ("cold-campfire", 0.9, {}), ("sack", 0.8, {
            "holds": one_of(c, ("gold", "3d6"), ("rations", ""))}))


def oasis(c: Country, at: Square, tag: str) -> None:
    x, y = at
    c.ground("grass", c.blob((x, y - 2), 6.5))
    pool = c.blob((x + c.rng.randint(-1, 1), y - 3), c.rng.uniform(2, 2.8))
    c.flood({s for s in pool if s[1] < y - 1})
    if not c.water:
        c.flood({(x, y - 3), (x + 1, y - 3)})
    c.grow(set(c.shore()), 0.45, trees=0.85)
    c.grow([s for s in ring(c, at, 5, 14) if c.inside(s)], 0.4, trees=0.9)
    if not any(t.feature == "tree" for t in c.surface.iter_tiles()):
        c.grow([s for s in ring(c, at, 3, 9) if c.inside(s)], 1.0, trees=1.0)
    c.reeds(0.3)
    some_of(c, at, 2.2, ("tent", 0.7, {"size": 2.0, "facing": "south"}),
          ("rug", 0.5, {}), ("amphora", 0.7, {}), ("sack-pile", 0.5, {}))


def beasts(c: Country, at: Square, kinds: tuple[str, ...],
           count: int) -> None:
    """Small ones, looking every way."""
    for spot in c.rng.sample(ring(c, at, 3, 12), count):
        c.put(c.rng.choice(kinds), *spot, jitter=0.25, size=0.65,
              turn=c.rng.uniform(0, 360))


def lotus_pond(c: Country, at: Square, tag: str) -> None:
    """A still pond that somebody once set toads of stone to watch."""
    x, y = at
    pool = c.blob((x + c.rng.randint(-1, 1), y - 5),
                  c.rng.uniform(3.6, 4.6), flat=0.75)
    pool = {s for s in pool if s[1] < y - 1}
    c.flood(pool)
    if not c.water & pool:
        c.flood({(x + i, y - 3) for i in (-1, 0, 1)})
    c.taken |= {(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)}
    for i in (-3, 3):
        if c.rng.random() < 0.7:
            c.put("stone-toad", x + i, y, size=1.4)
    c.lotus(0.4)
    c.reeds(0.35)
    strewn(c, at, ("fern", "flowers"), 4, 3)
    beasts(c, at, ("frog", "frog", "toad"), c.rng.randint(3, 6))


def navetas(c: Country, at: Square, tag: str) -> None:
    """The tombs of the first people here, like ships turned over."""
    x, y = at
    c.taken |= {(x + i, y + j) for i in (-1, 0, 1) for j in (-2, -1, 0, 1)}
    c.ground(_MOOR.get(c.biome, ("heath",))[0], c.blob(at, 5))
    side = c.rng.choice((-1, 1))
    if c.rng.random() < 0.6:
        c.put("talayotic-table", x + 4 * side, y + c.rng.randint(-1, 2), size=2.2)
    if c.rng.random() < 0.6:
        c.put("naveta", x - 5 * side, y - c.rng.randint(0, 2),
              size=c.rng.uniform(2.2, 3.0), turn=c.rng.uniform(-25, 25))
    for spot in c.rng.sample(ring(c, at, 5, 12), c.rng.randint(3, 6)):
        c.put("monolith", *spot, jitter=0.2, size=c.rng.uniform(0.9, 1.4))
    strewn(c, at, ("small-boulder", "small-boulder", "rubble"),
           c.rng.randint(6, 10), 3.4)
    beasts(c, at, ("lizard",), c.rng.randint(0, 2))


def strange_blocks(c: Country, at: Square, tag: str) -> None:
    """Nobody knows who left them, nor how they were brought."""
    c.taken |= {(at[0] + i, at[1] + j) for i in (-1, 0, 1)
                for j in (-1, 0, 1)}
    if c.rng.random() < 0.6:
        pave(c, {s for s in c.blob(at, 4) if c.rng.random() < 0.7})
    blocks = ("carved-block", "stacked-blocks", "stone-sphere",
              "carved-block", "stone-figure")
    count = c.rng.randint(4, 8)
    for spot in ring(c, at, c.rng.uniform(3.4, 4.4), count):
        if c.rng.random() < 0.85:
            c.put(c.rng.choice(blocks), *spot, size=c.rng.uniform(1.2, 1.8))
    strewn(c, at, ("small-boulder", "rubble"), c.rng.randint(3, 6), 3)
    beasts(c, at, ("lizard",), c.rng.randint(0, 2))


def tar_pits(c: Country, at: Square, tag: str) -> None:
    c.ground("mud", c.blob(at, 5))
    c.taken |= {(at[0] + i, at[1] + j) for i in (-1, 0, 1)
                for j in (-1, 0, 1)}
    for spot in c.rng.sample(ring(c, at, 4, 9), c.rng.randint(2, 4)):
        c.put("tar-pool", *spot, size=c.rng.uniform(1.2, 2.0),
              turn=c.rng.uniform(0, 90))
    strewn(c, at, ("bones", "skull", "bones", "dead-tree"),
           c.rng.randint(4, 8), 3)
    if c.rng.random() < 0.4:
        c.put("ribs", at[0] + c.rng.choice((-3, 3)), at[1] - 2, size=1.8)


def frozen_pool(c: Country, at: Square, tag: str) -> None:
    c.taken |= {(at[0] + i, at[1] + j) for i in (-1, 0, 1)
                for j in (-1, 0, 1)}
    c.ground("gravel", c.blob(at, 3.6))
    strewn(c, at, ("small-boulder", "reeds", "small-boulder"), 7, 2.8)
    some_of(c, at, 2.8, ("stool", 0.7, {}), ("basket", 0.5, {
        "holds": (("fish", ""),)}), ("fishing-net", 0.5, {}),
          ("crystal", 0.6, {"size": 1.3}), ("crystal", 0.5, {}))


def webs(c: Country, at: Square, tag: str) -> None:
    """Wrapped trees with webs between them, and bundles in the webs."""
    c.ground("forest-floor", c.blob(at, 7))
    c.taken |= {(at[0] + i, at[1] + j) for i in (-1, 0, 1)
                for j in (-1, 0, 1)}
    stand = web_wood(c, at, c.rng.uniform(6, 8), c.rng.randint(9, 15))
    hang_webs(c, at, c.rng.randint(5, 9), 3.4)
    # What was caught hangs by the trees.
    for tree in c.rng.sample(stand, min(len(stand), c.rng.randint(2, 5))):
        side = c.rng.choice(((1, 0), (-1, 0), (0, 1), (0, -1)))
        c.put("cocoon", tree[0] + side[0], tree[1] + side[1],
              turn=c.rng.uniform(-50, 50), size=c.rng.uniform(0.9, 1.3))
    beasts(c, at, ("spider",), c.rng.randint(2, 5))
    strewn(c, at, ("bones", "bones", "skull"),
           c.rng.randint(3, 6), 3)


# ── on the river ─────────────────────────────────────────────

def watermill(c: Country, at: Square, tag: str) -> None:
    """A mill, and the race that takes the river to its wheel."""
    x, y = at
    c.taken |= {(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)}
    race = x + 2        # its wheel is at its eastern end
    bed = [wet for column, wet in c.water if column == race]
    if bed:
        near = min(bed, key=lambda wet: abs(wet - y))
        end = y + 2 if near < y else y - 2
        c.flood((race, wet) for wet in range(min(near, end),
                                             max(near, end) + 1))
    bare_earth(c, at, 3, "dirt")
    some_of(c, at, 3, ("sack-pile", 0.9, {}), ("millstone", 0.7, {}),
          ("cart", 0.6, {"facing": "east", "size": 1.5}),
          ("woodpile", 0.5, {"long": 2}), ("goat", 0.4, {}))
    field_near(c, at, c.rng.choice(("wheat", "vegetables")))


def beavers(c: Country, at: Square, tag: str) -> None:
    """A dam of trunks, a pond behind it, and gnawed stumps."""
    x, y = at
    near = nearest_water(c, at)
    top, bottom = bed_of(c, near)
    middle = (near[0] + 4 * c.rng.choice((-1, 1)), (top + bottom) // 2)
    c.flood(c.blob(middle, 3.4) - {(x, y)})
    for wet in range(top, bottom + 1):
        c.surface.decor.append(Decor(
            "logs", near[0], wet, facing="east", size=1.4,
            turn=c.rng.uniform(-20, 20)))
    for spot in sorted(c.blob(at, 4)):
        if c.rng.random() < 0.16:
            c.put(c.rng.choice(("stump", "stump", "fallen-tree")), *spot,
                  jitter=0.2, facing=any_side(c))
    c.reeds(0.3)


def ferry(c: Country, at: Square, tag: str) -> None:
    """A rope over the water, a raft on it, and a bell to call with."""
    x, y = at
    bare_earth(c, at, 2, "dirt")
    near = nearest_water(c, at)
    bed = bed_of(c, near)
    middle = (bed[0] + bed[1]) // 2
    c.surface.decor.append(Decor(
        "jetty", near[0], bed[1] if y > bed[1] else bed[0],
        facing="south" if y > bed[1] else "north", deep=2))
    if (near[0] + 1, middle) in c.water:
        c.surface.decor.append(Decor("raft", near[0] + 1, middle, size=1.8))
    if (near[0] - 2, middle) in c.water and c.rng.random() < 0.6:
        c.surface.decor.append(Decor("boat", near[0] - 2, middle, size=1.7))
    some_of(c, at, 2.2, ("bench", 0.7, {"facing": "south"}),
          ("rope", 0.6, {}), ("crate", 0.6, {}), ("sign", 0.7, {}),
          ("fishing-net", 0.5, {}))


def waterfall(c: Country, at: Square, tag: str) -> None:
    """The river drops between rocks, and there is a cleft beside it."""
    x, y = at
    near = nearest_water(c, at)
    bed = bed_of(c, near)
    tall = min(8, bed[1] - bed[0] + 1)
    c.surface.decor.append(Decor(
        "cascade", near[0], (2 * bed[0] + tall - 1) // 2, facing="east",
        long=tall, dy=0.0 if tall % 2 else 0.5))
    for i in range(-3, 4):
        for j in (bed[0] - 1, bed[1] + 1, bed[0] - 2, bed[1] + 2):
            if c.rng.random() < 0.6 - 0.12 * abs(i):
                c.put("boulder", near[0] + i, j, jitter=0.2,
                      size=c.rng.uniform(1.1, 1.8), facing=any_side(c))
    for spot in ring(c, at, 1.5, 8, gap=0.4):
        c.put("boulder", *spot, size=1.2, facing=any_side(c))
    strewn(c, at, ("fern", "small-boulder", "fern"), 7, 3)


LANDMARKS: dict[Minor, Landmark] = {
    Minor.WATCHPOST: Landmark(
        "watchtower", watchpost, 5, folk=("town_guard",), most=2),
    Minor.WINDMILL: Landmark(
        "windmill", windmill, theme="settlement", folk=("farmhand",
                                                        "villager")),
    Minor.VINEYARD: Landmark(
        "vat", fill=vines, theme="settlement", folk=("farmhand",), most=2),
    Minor.APIARY: Landmark("beehive", apiary, folk=("villager", "hermit")),
    Minor.SHEEPFOLD: Landmark("manger", fill=flock, folk=("farmhand",)),
    Minor.WOODCUTTERS: Landmark(
        "woodpile", felled_wood, folk=("farmhand",), most=3),
    Minor.CHARCOAL_KILN: Landmark(
        "charcoal_kiln", charcoal, folk=("villager",)),
    Minor.QUARRY: Landmark("ore", quarry, 5, folk=("farmhand",), most=2,
                           chance=0.35),
    Minor.GALLOWS: Landmark(
        "gallows", hanging_place, 3, beside="road",
        foes=("ill_omen_bird", "zombie"), chance=0.3),
    Minor.BROKEN_WAGON: Landmark(
        "wagon", wagon, 3, beside="road", foes=("bandit", "wolf", "goblin"),
        chance=0.35, most=2),
    Minor.OUTLAW_CAMP: Landmark(
        "campfire", outlaws, 5, foes=("bandit", "bandit", "goblin", "orc"),
        chance=0.9, most=4),
    Minor.BARROW: Landmark(
        "barrow", barrow, 6, theme="crypt", foes=("skeleton", "zombie"),
        most=2),
    Minor.BARROW_FIELD: Landmark(
        "barrow", room=9, theme="crypt",
        foes=("skeleton", "skeleton", "zombie", "ghoul"), chance=0.7,
        most=4),
    Minor.BATTLEFIELD: Landmark(
        "standard", battlefield, 5, foes=("skeleton", "zombie", "ghoul"),
        most=3),
    Minor.FALLEN_COLOSSUS: Landmark(
        "stone_head", colossus, 5, folk=("pilgrim",), chance=0.3),
    Minor.LABYRINTH: Landmark("maze_heart", hedge_maze, 6),
    Minor.HILL_FIGURE: Landmark("turf_eye", folk=("pilgrim",), chance=0.3),
    Minor.STONE_GARDEN: Landmark(
        "stone_one", stone_people, 5, foes=("cockatrice",), chance=0.3),
    Minor.WITCH_CIRCLE: Landmark(
        "witch_circle", witches, 5, theme="sacred", foes=("witch",),
        chance=0.35),
    Minor.HOT_SPRING: Landmark("hot_spring", hot_spring,
                               folk=("campsite_traveller",), chance=0.3),
    Minor.GREAT_TREE: Landmark("great_tree", great_tree,
                               folk=("hermit", "pilgrim"), chance=0.3),
    Minor.FALLEN_STAR: Landmark("fallen_star", crater, 5,
                                foes=("gray_ooze",), chance=0.25),
    Minor.GIANT_BONES: Landmark("giant_skull", skeleton, 5),
    Minor.OASIS: Landmark("campfire", oasis, 6,
                          folk=("campsite_traveller",), chance=0.6),
    Minor.LOTUS_POND: Landmark("pond_toad", lotus_pond, 6,
                               folk=("hermit", "pilgrim"),
                               chance=0.25),
    Minor.NAVETA: Landmark("naveta", navetas, 5, theme="crypt",
                           foes=("skeleton", "zombie"), chance=0.3, most=2),
    Minor.STRANGE_BLOCKS: Landmark("black_cube", strange_blocks, 5,
                                   folk=("pilgrim",), chance=0.2),
    Minor.TAR_PIT: Landmark("tar_pool", tar_pits),
    Minor.FROZEN_POOL: Landmark("ice_hole", frozen_pool,
                                folk=("hermit",), chance=0.3),
    Minor.WEB_THICKET: Landmark("cocoon", webs, 7,
                                foes=("giant_tarantula",), chance=0.4),
    Minor.WATERMILL: Landmark(
        "watermill", watermill, 2, beside="water", theme="settlement",
        folk=("villager", "farmhand")),
    Minor.BEAVER_DAM: Landmark("beaver_lodge", beavers, 3, beside="water"),
    Minor.FERRY: Landmark("ferry_bell", ferry, 2, beside="water",
                          folk=("campsite_traveller",), chance=0.6),
    Minor.WATERFALL: Landmark("cleft", waterfall, 2, beside="water"),
    # Those of ``sights.py``.
    Minor.MINE: Landmark("mine_mouth", sights.mine, 5, folk=("farmhand",),
                         chance=0.3, most=2),
    Minor.CARAVAN: Landmark(
        "campfire", sights.caravan, 6,
        folk=("campsite_traveller", "merchant"), chance=0.9, most=3),
    Minor.BEACON: Landmark("beacon", sights.beacon, 4, folk=("town_guard",),
                           chance=0.4),
    Minor.SALT_PANS: Landmark("salt_heap", sights.salt_pans, 6,
                              folk=("farmhand",), most=2),
    Minor.SNOW_HUTS: Landmark("snow_hut", sights.snow_huts, 5,
                              folk=("campsite_traveller", "hermit"), most=2),
    Minor.TREE_HOUSE: Landmark("tree_house", sights.tree_house, 5,
                               folk=("hermit",), chance=0.4),
    Minor.TOLL_GATE: Landmark(
        "toll_bar", sights.toll_gate, 2, beside="road",
        foes=("bandit", "bandit", "ogre"), chance=0.7, most=3),
    Minor.STONE_SHIP: Landmark("mast_stone", sights.stone_ship, 6,
                               folk=("pilgrim",), chance=0.25),
    Minor.TOTEMS: Landmark("totem", sights.totems, 5, theme="sacred",
                           folk=("hermit", "pilgrim"), chance=0.25),
    Minor.AQUEDUCT: Landmark("stone_basin", sights.aqueduct, 6),
    Minor.DROWNED_CHAPEL: Landmark(
        "drowned_altar", sights.drowned_chapel, 6, theme="sacred",
        foes=("frogman", "zombie"), chance=0.4, most=2),
    Minor.STRANDED_SHIP: Landmark(
        "shipwreck", sights.stranded_ship, 6, foes=("skeleton", "giant_rat"),
        chance=0.35, most=3),
    Minor.SKY_BURIAL: Landmark(
        "sky_bier", sights.sky_burial, 5, theme="crypt",
        foes=("ill_omen_bird",), chance=0.5, most=3),
    Minor.SCARECROW_FIELD: Landmark(
        "watcher", fill=sights.scarecrows, foes=("ill_omen_bird",),
        chance=0.35, most=3),
    Minor.PETRIFIED_WOOD: Landmark("stone_trunk", sights.stone_wood, 6,
                                   foes=("basilisk",), chance=0.15),
    Minor.GEYSERS: Landmark("geyser", sights.geysers, 6),
    Minor.MUSHROOM_WOOD: Landmark(
        "giant_mushroom", sights.mushroom_wood, 6,
        foes=("mycelian", "violet_fungus", "shrieker"), chance=0.4, most=2),
    Minor.GIANT_HIVE: Landmark("great_hive", sights.great_hive, 4,
                               foes=("giant_bee",), chance=0.6, most=3),
    Minor.CARNIVOROUS_GARDEN: Landmark(
        "pitcher_plant", sights.hungry_garden, 5,
        foes=("carnivorous_flower",), chance=0.5, most=2),
    Minor.STONE_ARCH: Landmark("rock_arch", sights.stone_arch, 5,
                               folk=("campsite_traveller",), chance=0.3),
    Minor.FROZEN_BEAST: Landmark("frozen_beast", sights.frozen_beast, 5,
                                 folk=("campsite_traveller",), chance=0.3),
    Minor.GOLD_WASHERS: Landmark("sluice", sights.gold_washers, 3,
                                 beside="water", folk=("farmhand",), most=2),
    Minor.FISHING_CAMP: Landmark("fish_rack", sights.fishers, 3,
                                 beside="water", folk=("villager",), most=2),
    Minor.WASHING_PLACE: Landmark("wash_tub", sights.washers, 3,
                                  beside="water", folk=("washerwoman",),
                                  chance=0.7, most=3),
}
