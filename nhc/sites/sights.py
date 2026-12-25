"""The scenes of the second round of landmarks: see ``landmarks.py``."""

from __future__ import annotations

import math

from nhc.dungeon.model import Decor, GroundPatch, Rect
from nhc.hexcrawl.model import Biome
from nhc.sites._ground import fence_round
from nhc.sites._scene_help import (
    any_side, bed_of, nearest_water, one_of, some_of,
)
from nhc.sites.places import bare_earth, pave, prints, ring, strewn, track
from nhc.sites.wild import Country, Square


def _keep(c: Country, at: Square, wide: int, tall: int = 0) -> None:
    """Squares that a large thing covers."""
    tall = tall or wide
    c.taken |= {(at[0] + i, at[1] + j) for i in range(-wide, wide + 1)
                for j in range(-tall, tall + 1)}


def _near(c: Country, at: Square, wide: float, tall: float) -> Square:
    return (at[0] + round(c.rng.gauss(0, wide)),
            at[1] + round(c.rng.gauss(0, tall)))


def _towards(spot: Square, at: Square) -> float:
    """The turn that lays a thing pointing at a square."""
    return math.degrees(math.atan2(at[1] - spot[1], at[0] - spot[0]))


# ── people ───────────────────────────────────────────────────

def mine(c: Country, at: Square, tag: str) -> None:
    """The mouth of it in a cliff, and a track down which the ore comes."""
    x, y = at
    c.raise_ground("crag", (x, y - 3), c.rng.uniform(4.6, 5.4))
    _keep(c, at, 1)
    c.ground("gravel", c.blob((x, y + 3), 4))
    for turn in range(170, 371, 14):
        a = math.radians(turn + c.rng.uniform(-4, 4))
        c.put("boulder", x + round(3 * math.cos(a)),
              y + round(2.6 * math.sin(a)), size=c.rng.uniform(1.2, 2.0),
              jitter=0.2, facing=any_side(c))
    long = c.rng.randint(3, 4)
    for j in range(2, 2 + long):
        c.put("rails", x, y + j, facing="east")
    c.put("mine-cart", x, y + 2 + long, facing="east", size=1.3)
    strewn(c, (x, y + 3), ("rubble", "small-boulder", "ore"),
           c.rng.randint(4, 8), 2.4)
    some_of(c, (x, y + 2), 3, ("timber-prop", 0.7, {"turn": 20.0}),
            ("crate", 0.6, {"holds": one_of(
                c, ("torch", ""), ("rope", ""), ("pickaxe", ""))}),
            ("wheelbarrow", 0.6, {}), ("tent", 0.5, {
                "size": 2.0, "facing": "south"}))


def caravan(c: Country, at: Square, tag: str) -> None:
    """Wagons drawn up in a ring, and the beasts beside them."""
    x, y = at
    bare_earth(c, at, 5, "dirt")
    dry = c.biome in (Biome.DRYLANDS, Biome.SANDLANDS)
    beast = "camel" if dry else c.rng.choice(("donkey", "grey-horse"))
    for spot in ring(c, at, 4.4, c.rng.randint(4, 6), gap=0.25):
        c.put("covered-wagon", *spot, size=2.0, turn=_towards(spot, at))
    for spot in c.rng.sample(ring(c, at, 6.2, 12), c.rng.randint(3, 5)):
        c.put(beast, *spot, size=1.7, facing=any_side(c), jitter=0.2)
    some_of(c, at, 2.4, ("round-rug", 0.8, {"size": 1.6}),
            ("cushions", 0.7, {}), ("amphora", 0.6, {}),
            ("market-stall", 0.6, {"facing": "south"}),
            ("sack-pile", 0.7, {}), ("chest", 0.3, {"facing": "south"}),
            ("lantern", 0.6, {}))


def beacon(c: Country, at: Square, tag: str) -> None:
    """Wood piled up to be seen from afar, and who keeps it dry."""
    _keep(c, at, 1)
    c.ground("gravel", c.blob(at, 3.6))
    for spot in ring(c, at, 3, 14, gap=0.2):
        if c.rng.random() < 0.7:
            c.put("boulder" if c.rng.random() < 0.4 else "small-boulder",
                  *spot, jitter=0.2)
    some_of(c, at, 4.2, ("woodpile", 0.9, {"long": 2}), ("logs", 0.7, {
        "size": 1.4}), ("tent", 0.7, {"size": 2.2, "facing": "south"}),
            ("horse", 0.4, {"facing": "west", "size": 1.4}),
            ("banner", 0.5, {}), ("barrel", 0.5, {}))


def salt_pans(c: Country, at: Square, tag: str) -> None:
    """Shallow basins in rows, where the sun leaves the salt."""
    x, y = at
    rows, wide = c.rng.choice(((2, 2), (2, 3), (3, 2)))
    c.ground("dirt", {(x + i, y + j) for i in range(-2 * wide - 2,
                                                    2 * wide + 3)
                      for j in range(-2 * rows - 2, 3)})
    for j in range(1, rows + 1):
        for i in range(-wide, wide + 1):
            if c.rng.random() < 0.9:
                c.put("salt-pan", x + 2 * i, y - 2 * j, size=1.9)
    for spot in c.rng.sample(ring(c, (x, y + 1), 3, 9), 2):
        c.put("salt-heap", *spot, size=c.rng.uniform(1.0, 1.6))
    some_of(c, (x, y + 1), 2.4, ("wheelbarrow", 0.8, {}),
            ("sack-pile", 0.8, {}), ("sack", 0.6, {}), ("basket", 0.5, {}))


def snow_huts(c: Country, at: Square, tag: str) -> None:
    """Houses of snow about a fire, with their doors to it."""
    x, y = at
    _keep(c, at, 1)
    c.ground("old-snow", c.blob(at, 6))
    fire = (x, y + 4) if c.inside((x, y + 4), 2) else (x, y + 2)
    c.put("cold-campfire", *fire, size=1.3)
    for i, j, facing in c.rng.sample(
            ((-4, 1, "east"), (4, 1, "west"), (-4, 4, "east"),
             (4, 4, "west")), c.rng.randint(1, 3)):
        c.put("igloo", x + i, y + j, size=c.rng.uniform(2.2, 2.8),
              facing=facing)
    some_of(c, fire, 2, ("fish-rack", 0.8, {"size": 1.6}),
            ("dog", 0.7, {}), ("dog", 0.5, {}), ("fishing-net", 0.5, {}),
            ("basket", 0.5, {"holds": (("fish", ""),)}), ("logs", 0.4, {}))
    prints(c, fire)


def tree_house(c: Country, at: Square, tag: str) -> None:
    """A hut up in the boughs, in a ring of lesser trees."""
    _keep(c, at, 1)
    c.ground("forest-floor", c.blob(at, 5))
    c.grow([s for s in ring(c, at, 4, 14) if c.inside(s)], 0.6, trees=0.9)
    some_of(c, at, 2.6, ("rope", 0.7, {}), ("basket", 0.6, {"holds": one_of(
        c, ("apple", ""), ("rations", ""), ("twine", ""))}),
            ("cold-campfire", 0.6, {}), ("stump", 0.7, {}),
            ("jar", 0.4, {}), ("woodpile", 0.4, {"long": 2}))
    strewn(c, at, ("mushroom", "fern", "flowers"), c.rng.randint(4, 8), 3)


def toll_gate(c: Country, at: Square, tag: str) -> None:
    """A bar by the road, and those who say that one must pay."""
    x, y = at
    bare_earth(c, at, 3, "dirt")
    c.taken |= {(x - 1, y), (x + 1, y)}
    for i in (-4, -3, 3, 4):
        if c.rng.random() < 0.85:
            c.put(c.rng.choice(("barricade", "stakes")), x + i, y)
    c.put("strongbox", x + c.rng.choice((-2, 2)), y - 1, facing="south",
          holds=(("gold", c.rng.choice(("3d6", "4d6"))),))
    some_of(c, (x, y - 2), 2.4, ("tent", 0.9, {
        "size": 2.2, "facing": "south"}), ("table", 0.6, {}),
            ("stool", 0.6, {}), ("banner", 0.6, {}), ("barrel", 0.6, {}),
            ("cold-campfire", 0.5, {}))


# ── what others left ─────────────────────────────────────────

def stone_ship(c: Country, at: Square, tag: str) -> None:
    """Stones set in the shape of a ship, tallest at stem and stern."""
    x, y = at
    long, wide = c.rng.uniform(5.4, 6.6), c.rng.uniform(2.4, 3.2)
    c.ground("grass" if c.biome is not Biome.ICELANDS else "gravel",
             c.blob(at, 6, flat=0.6))
    count = c.rng.randint(9, 11)
    for side in (-1, 1):
        for n in range(count):
            t = 2 * n / (count - 1) - 1
            spot = (x + round(long * t),
                    y + round(side * wide * (1 - t * t)))
            if abs(t) == 1 or c.rng.random() < 0.9:
                c.put("monolith" if abs(t) > 0.7 else "boulder", *spot,
                      size=0.9 + 0.8 * abs(t) ** 3, jitter=0.1)
    some_of(c, at, 1.4, ("urn", 0.6, {"holds": one_of(
        c, ("gold", "2d6"), ("gem_garnet", ""))}), ("skull", 0.4, {}),
            ("flowers", 0.7, {}))


def totems(c: Country, at: Square, tag: str) -> None:
    """Carved posts in a row or a half ring, that look at one."""
    x, y = at
    bare_earth(c, at, 3.4, "dirt")
    c.taken |= {(x + i, y) for i in (-1, 1)}
    if c.rng.random() < 0.5:
        spots = [(x + i, y + c.rng.randint(0, 1))
                 for i in (-5, -3, 3, 5)]
    else:
        spots = ring(c, at, 4, c.rng.randint(5, 7), gap=0.4)
    for spot in spots:
        if c.rng.random() < 0.85:
            c.put("totem", *spot, size=c.rng.uniform(1.4, 2.0))
    some_of(c, (x, y + 2), 1.6, ("cold-campfire", 0.8, {}),
            ("candelabrum", 0.4, {}), ("bones", 0.6, {}),
            ("skull", 0.5, {}), ("idol", 0.3, {}))
    strewn(c, at, ("flowers", "small-boulder"), c.rng.randint(2, 6), 3)


def aqueduct(c: Country, at: Square, tag: str) -> None:
    """Arches from side to side of the land, where they still stand;
    under one of them the water drips."""
    x, y = at
    line = y - 2
    kept = {x // 2, x // 2 - 1}
    for n in range(c.w // 2):
        i = 2 * n + (x % 2)
        if (i, line) in c.way or (i, line) in c.water:
            continue
        if n in kept or c.rng.random() < 0.6:
            if c.put("aqueduct", i, line, size=2.0):
                c.taken.add((i + 1, line))
        elif c.rng.random() < 0.7:
            c.put(c.rng.choice(("rubble", "boulder", "square-pillar")),
                  i, line, jitter=0.2, size=c.rng.uniform(1, 1.5))
    c.ground("grass", c.blob(at, 2.6))
    strewn(c, at, ("fern", "puddle", "reeds", "small-boulder"),
           c.rng.randint(4, 8), 1.8)


def drowned_chapel(c: Country, at: Square, tag: str) -> None:
    """Only the altar is still dry, and what leads to it."""
    x, y = at
    dry = {(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)}
    way = {(x, j) for j in range(y, c.h)}
    c.taken |= dry | way
    pave(c, {s for s in dry | {(x, y + 2), (x, y + 3)}
             if s == at or c.rng.random() < 0.85})
    pool = {s for s in c.blob(at, 5.4) if s[1] < c.h - 3}
    # Pillars down both sides of the nave stand in it.
    posts = [(x + i, y + j) for i in (-3, 3) for j in (-3, -1, 1, 3)]
    c.flood(pool | {s for s in posts if c.inside(s, 3)} - dry)
    for spot in posts:
        if c.inside(spot) and c.rng.random() < 0.8:
            c.surface.decor.append(Decor(
                c.rng.choice(("pillar", "pillar", "rubble")), *spot))
    for i in (-1, 1):
        if c.rng.random() < 0.6:
            c.surface.decor.append(Decor(
                c.rng.choice(("candelabrum", "urn")), x + i, y))
    for spot in sorted(c.water & pool):
        if c.rng.random() < 0.07:
            c.surface.decor.append(Decor("lily-pads", *spot))
    c.reeds(0.35)


def stranded_ship(c: Country, at: Square, tag: str) -> None:
    """The sea, or the river, went away and left it."""
    _keep(c, at, 2, 3)
    if c.biome is not Biome.ICELANDS:
        c.ground("sand" if c.biome is not Biome.MARSH else "mud",
                 c.blob(at, 6))
    strewn(c, at, ("crate", "barrel", "plank", "rope", "small-boulder"),
           c.rng.randint(5, 9), 4, one_of(
               c, ("gold", "3d6"), ("lamp_oil", ""), ("spyglass", ""),
               ("grappling_hook", "")))
    some_of(c, at, 5, ("anchor", 0.9, {"size": 1.6}), ("raft", 0.4, {
        "size": 1.6}), ("fishing-net", 0.6, {}), ("skull", 0.5, {}),
            ("cold-campfire", 0.5, {}), ("ribs", 0.3, {"size": 1.6}))


def sky_burial(c: Country, at: Square, tag: str) -> None:
    """The dead lie on trestles, nearer to the birds."""
    c.ground("gravel", c.blob(at, 5))
    apart = c.rng.choice((3, 4))
    for j in (-3, 0, 3):
        for i in range(-2, 3):
            if (i or j) and c.rng.random() < 0.55:
                c.put("sky-bier", at[0] + apart * i, at[1] + j, size=1.7,
                      turn=c.rng.uniform(-9, 9))
    strewn(c, at, ("bones", "skull", "small-boulder"),
           c.rng.randint(3, 7), 3)
    some_of(c, at, 2, ("banner", 0.6, {}), ("urn", 0.6, {"holds": one_of(
        c, ("gold", "2d6"), ("incense", ""))}), ("cairn", 0.5, {}))


def scarecrows(c: Country, plot: Rect) -> Square:
    """Nobody reaps here any more, and there are too many of them; all
    look at the one in the middle."""
    own = {(x, y) for x in range(plot.x + 1, plot.x2 - 1)
           for y in range(plot.y + 1, plot.y2 - 1)}
    c.surface.patches.append(GroundPatch(
        c.rng.choice(("stubble", "stubble", "wheat")), own))
    heart = (plot.x + plot.width // 2, plot.y + plot.height // 2)
    c.surface.tile_at(*heart).feature = "watcher"
    c.taken.add(heart)
    for x in range(plot.x + 2, plot.x2 - 2, 3):
        for y in range(plot.y + 2, plot.y2 - 2, 3):
            if math.dist((x, y), heart) > 1.5 and c.rng.random() < 0.8:
                c.put("scarecrow", x, y, size=1.4, jitter=0.2,
                      turn=_towards((x, y), heart) - 90)
    strewn(c, heart, ("bones", "skull", "sack"), c.rng.randint(1, 4), 2.5,
           one_of(c, ("gold", "2d6"), ("dagger", "")))
    before = len(c.surface.decor)
    fence_round(c.surface, plot, gap="south",
                gap_at=plot.x + plot.width // 2, thing="fence")
    for lost in c.rng.sample(c.surface.decor[before:], 1):
        c.surface.decor.remove(lost)
    return heart


# ── nature ───────────────────────────────────────────────────

def stone_wood(c: Country, at: Square, tag: str) -> None:
    """A wood that fell so long ago that it is stone."""
    _keep(c, at, 1)
    c.ground("gravel", c.blob(at, 6))
    lie = c.rng.uniform(0, 180)     # the same wind brought them down
    for _ in range(c.rng.randint(6, 10)):
        c.put("stone-trunk", *_near(c, at, 4.5, 3),
              size=c.rng.uniform(1.5, 2.6), turn=lie + c.rng.gauss(0, 18))
    strewn(c, at, ("rubble", "small-boulder", "stump"),
           c.rng.randint(5, 10), 4)
    if c.rng.random() < 0.5:
        strewn(c, at, ("crystal",), 3, 2.5)


def geysers(c: Country, at: Square, tag: str) -> None:
    _keep(c, at, 1)
    c.ground("gravel", c.blob(at, 5.5))
    for spot in c.rng.sample(ring(c, at, 4, 9), c.rng.randint(3, 5)):
        c.put("geyser", *spot, size=c.rng.uniform(1.2, 2.1), jitter=0.2)
    for spot in c.rng.sample(ring(c, at, 2.6, 10), c.rng.randint(2, 4)):
        c.put("hot-spring" if c.rng.random() < 0.5 else "puddle", *spot,
              size=c.rng.uniform(0.9, 1.3))
    strewn(c, at, ("small-boulder", "crack"), c.rng.randint(4, 8), 3.5)


def mushroom_wood(c: Country, at: Square, tag: str) -> None:
    """Mushrooms as tall as trees, with small ones at their feet."""
    _keep(c, at, 1)
    c.ground("forest-floor", c.blob(at, 6))
    for spot in c.rng.sample(ring(c, at, 3.4, 9) + ring(c, at, 5.4, 12),
                             c.rng.randint(8, 13)):
        c.put("giant-mushroom", *spot, size=c.rng.uniform(1.2, 2.6),
              jitter=0.3)
    strewn(c, at, ("mushroom", "mushroom", "fern", "eggs"),
           c.rng.randint(8, 14), 4)


def great_hive(c: Country, at: Square, tag: str) -> None:
    """Hung from a dead tree, over more flowers than there should be."""
    x, y = at
    _keep(c, at, 1)
    c.ground("meadow", c.blob(at, 5.5))
    c.put("dead-tree", x, y - 2, size=3.0)
    strewn(c, at, ("flowers",), c.rng.randint(14, 22), 3.4)
    some_of(c, at, 3, ("bones", 0.6, {}), ("jar", 0.6, {
        "holds": (("honeycomb", ""),)}), ("beehive", 0.3, {}),
            ("skull", 0.3, {}))


def hungry_garden(c: Country, at: Square, tag: str) -> None:
    """Plants that do not wait for the rain."""
    _keep(c, at, 1)
    c.ground("mud", c.blob(at, 5))
    for spot in c.rng.sample(ring(c, at, 2.8, 9) + ring(c, at, 4.6, 12),
                             c.rng.randint(6, 10)):
        c.put("pitcher-plant", *spot, size=c.rng.uniform(1.0, 1.9),
              jitter=0.25)
    strewn(c, at, ("flowers", "fern", "bones", "lily-pads"),
           c.rng.randint(7, 12), 3)
    strewn(c, at, ("sack",), 1, 2, one_of(
        c, ("gold", "3d6"), ("healing_herbs", ""), ("short_sword", "")))


def stone_arch(c: Country, at: Square, tag: str) -> None:
    """The wind made it, and people have slept under it ever since."""
    x, y = at
    _keep(c, at, 2, 1)
    c.ground("sand" if c.biome is Biome.SANDLANDS else "gravel",
             c.blob(at, 5))
    for side in (-1, 1):
        for n in range(c.rng.randint(2, 4)):
            c.put("boulder", x + side * (3 + n), y + c.rng.randint(-1, 1),
                  size=max(0.8, 1.9 - 0.35 * n), jitter=0.25,
                  facing=any_side(c))
    some_of(c, (x, y + 2), 1.6, ("cold-campfire", 0.8, {}),
            ("rune-stone", 0.3, {}), ("sack", 0.4, {}), ("bones", 0.4, {}))
    strewn(c, at, ("small-boulder", "rubble"), c.rng.randint(4, 8), 3.5)


def frozen_beast(c: Country, at: Square, tag: str) -> None:
    """Something with tusks, whole, in the clearest ice."""
    _keep(c, at, 1)
    c.ground("old-snow", c.blob(at, 5.5))
    for spot in c.rng.sample(ring(c, at, 3.2, 10), c.rng.randint(3, 6)):
        c.put(c.rng.choice(("crystal", "boulder", "boulder")), *spot,
              size=c.rng.uniform(1.1, 1.9), jitter=0.2)
    some_of(c, at, 4, ("tent", 0.6, {"size": 2.0, "facing": "south"}),
            ("crate", 0.6, {"holds": one_of(
                c, ("pickaxe", ""), ("torch", ""), ("rations", ""))}),
            ("ladder", 0.5, {}), ("cold-campfire", 0.6, {}),
            ("ribs", 0.4, {"size": 1.6}))


# ── on the river ─────────────────────────────────────────────

def _landing(c: Country, at: Square) -> tuple[Square, bool]:
    """The wet square nearest to a place, by its bank, and whether the
    place is south of it."""
    near = nearest_water(c, at)
    top, bottom = bed_of(c, near)
    below = at[1] > bottom
    return (near[0], bottom if below else top), below


def gold_washers(c: Country, at: Square, tag: str) -> None:
    """Troughs for the gravel of the river, and heaps of what is left."""
    bare_earth(c, at, 3.4, "gravel")
    for spot in c.rng.sample(ring(c, at, 2.4, 8), 2):
        c.put("sluice", *spot, size=1.8, facing=any_side(c))
    strewn(c, at, ("small-boulder", "rubble"), c.rng.randint(5, 9), 2.4)
    some_of(c, at, 3.6, ("tent", 0.9, {"size": 2.2, "facing": "south"}),
            ("wheelbarrow", 0.8, {}), ("cold-campfire", 0.6, {}),
            ("crate", 0.5, {"holds": one_of(
                c, ("shovel", ""), ("gold", "2d6"), ("rations", ""))}),
            ("donkey", 0.4, {"size": 1.4}))


def fishers(c: Country, at: Square, tag: str) -> None:
    """Fish hung up to dry, a boat, and nets to mend."""
    bare_earth(c, at, 3, "dirt")
    (x, bank), below = _landing(c, at)
    c.surface.decor.append(Decor(
        "jetty", x, bank, facing="south" if below else "north", deep=2))
    if (x + 2, bank) in c.water:
        c.surface.decor.append(Decor("boat", x + 2, bank, size=1.7))
    for spot in c.rng.sample(ring(c, at, 2.4, 8), c.rng.randint(1, 3)):
        c.put("fish-rack", *spot, size=1.6, facing=c.rng.choice(
            ("south", "east")))
    some_of(c, at, 3.4, ("fishing-net", 0.9, {"size": 1.4}),
            ("tent", 0.7, {"size": 2.2, "facing": "south"}),
            ("basket", 0.8, {"holds": (("fish", ""),)}),
            ("barrel", 0.6, {}), ("cat", 0.6, {}),
            ("cold-campfire", 0.5, {}), ("gull", 0.8, {}),
            ("gull", 0.5, {}), ("gull", 0.4, {}))


def washers(c: Country, at: Square, tag: str) -> None:
    """Stones to beat the linen on, and lines to dry it."""
    c.ground("grass", c.blob(at, 4))
    (x, bank), below = _landing(c, at)
    side = 1 if below else -1
    for i in (-1, 0, 1):
        c.put("small-boulder", x + i, bank + side, size=1.2)
    for spot in c.rng.sample(ring(c, at, 3, 9), c.rng.randint(3, 5)):
        c.put("clothesline", *spot, size=1.8)
    some_of(c, at, 1.8, ("washbasin", 0.8, {}), ("basket", 0.9, {}),
            ("basket", 0.5, {"holds": (("soap", ""),)}),
            ("bench", 0.6, {"facing": "south"}), ("stool", 0.5, {}))
    track(c, (at[0], min(at[1] + 2, c.h - 1)))
