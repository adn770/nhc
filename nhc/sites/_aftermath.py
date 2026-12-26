"""Where something large happened: a battle, the fall of a giant of
stone, the ground giving off its heat. Scenes, as in ``landmarks.py``.
"""

from __future__ import annotations

import math

from nhc.dungeon.model import Decor
from nhc.hexcrawl.model import Biome
from nhc.sites._scene_help import some_of
from nhc.sites.places import pave, ring, strewn
from nhc.sites.wild import Country, Square


# ── a battle ─────────────────────────────────────────────────

def battlefield(c: Country, at: Square, tag: str) -> None:
    """Two lines that met in the middle, and what is left of them."""
    across = c.rng.random() < 0.5       # the lines lie west and east
    apart = c.rng.choice((4, 5))

    def spot(along: float, forward: float) -> Square:
        i, j = (forward, along) if across else (along, forward)
        return at[0] + round(i), at[1] + round(j)

    for forward in (-2.5, 2.5):
        c.ground("mud", c.blob(spot(c.rng.uniform(-2, 2), forward), 5))
    for side, works in zip((-1, 1), c.rng.sample(
            ("barricade", "stakes", "stone-wall"), 2)):
        bend = c.rng.uniform(0.02, 0.05)
        for along in range(-7, 8, 2):
            if c.rng.random() < 0.7:
                c.put(works, *spot(along, side * (apart + bend * along ** 2)),
                      facing="east" if across else "south")
        # Behind them, what they had brought.
        behind = side * (apart + 3)
        facing = {(True, -1): "east", (True, 1): "west",
                  (False, -1): "south", (False, 1): "north"}[across, side]
        for (thing, chance, size), along in zip(
                (("catapult", 0.4, 2.0), ("ballista", 0.35, 1.7),
                 ("tent", 0.3, 2.2), ("banner", 0.7, 1.2)),
                c.rng.sample((-6, -3, 0, 3, 6), 4)):
            if c.rng.random() < chance:
                c.put(thing, *spot(along, behind), size=size, facing=facing)
    # Thickest where they met.
    for _ in range(c.rng.randint(24, 34)):
        c.put(c.rng.choice(("bones", "bones", "skull", "fallen-arms",
                            "fallen-arms", "spent-arrows", "spent-arrows",
                            "rubble")),
              *spot(c.rng.gauss(0, 4), c.rng.gauss(0, 1.8)), jitter=0.25,
              turn=c.rng.uniform(0, 360))
    # Where the great stones came down.
    for _ in range(c.rng.randint(0, 3)):
        hole = spot(c.rng.uniform(-5, 5), c.rng.uniform(-3, 3))
        c.ground("ash", c.blob(hole, 1.6))
        c.put("boulder", *hole)
    some_of(c, at, 4, ("cart", 0.5, {"turn": 25.0}))
    # Some were buried, all together.
    grave = spot(c.rng.choice((-7, 7)), c.rng.randint(-2, 2))
    for i in range(c.rng.randint(0, 4)):
        c.put("grave-mound", grave[0] + (0 if across else i % 2),
              grave[1] + (i % 2 if across else 0) * 2)
    for _ in range(2):
        if (free := c.spot(0)) is not None:
            c.surface.tile_at(*free).buried = [c.rng.choice(
                ("shield", "sword", "helmet", "gold", "mace"))]


# ── a giant of stone ─────────────────────────────────────────

def colossus(c: Country, at: Square, tag: str) -> None:
    """It fell headlong: its feet still stand where they stood, and the
    rest of it lies between them and the head."""
    def feet(way: float) -> Square:
        # They stand side by side, so one of them comes nearer.
        return _from(at, way, 9 + 2.5 * abs(math.cos(math.radians(way))))

    ways = range(0, 360, 30)
    way = c.rng.choice([a for a in ways if c.inside(feet(a), 3)]
                       or [a for a in ways if c.inside(feet(a), 1)] or [0])
    turn = way + 90.0           # its feet towards that way
    plinth = feet(way)
    pave(c, {(plinth[0] + i, plinth[1] + j) for i in range(-3, 4)
             for j in range(-3, 4) if c.rng.random() < 0.85}
         - {(c.w // 2, j) for j in range(c.h)})
    for side in (-1, 1):
        # Side by side, whichever way it fell.
        foot = (plinth[0] + 2 * side, plinth[1])
        if _clear(c, foot, 1):
            c.surface.decor.append(Decor("stone-foot", *foot, size=2.4,
                                         facing="south"))
    chest = _from(at, way, 4.6)
    if _clear(c, chest, 1):
        c.surface.decor.append(Decor(
            "stone-torso", *chest, size=3.6, turn=turn - 180.0))
    hands = c.rng.sample((-1, 1), c.rng.randint(1, 2))
    for side in hands:
        c.put("stone-hand", *_from(_from(at, way, c.rng.uniform(2, 6)),
                                   way + 90, side * c.rng.uniform(3.6, 5)),
              size=2.2)
    for far in (2.5, 6.5, 7.5):
        c.put(c.rng.choice(("boulder", "rubble", "small-boulder")),
              *_from(at, way + c.rng.uniform(-12, 12), far),
              size=c.rng.uniform(1.0, 1.6))
    strewn(c, _from(at, way, 4), ("rubble", "small-boulder"),
           c.rng.randint(6, 12), 3.5)
    # The hall it stood before.
    for spot in c.rng.sample(ring(c, plinth, 4.5, 8), c.rng.randint(0, 4)):
        c.put("pillar", *spot)


def _clear(c: Country, at: Square, reach: int) -> bool:
    """What had grown there lies under it. Not over water or a way."""
    own = {(at[0] + i, at[1] + j) for i in range(-reach, reach + 1)
           for j in range(-reach, reach + 1)}
    if own & (c.water | c.way) or not all(c.inside(s) for s in own):
        return False
    for square in own:
        c.surface.tile_at(*square).feature = None
    c.surface.decor = [d for d in c.surface.decor if (d.x, d.y) not in own]
    c.taken |= {(x + i, y + j) for x, y in own
                for i in (-1, 0, 1) for j in (-1, 0, 1)}
    return True


def _from(at: Square, degrees: float, far: float) -> Square:
    a = math.radians(degrees)
    return (at[0] + round(far * math.cos(a)), at[1] + round(far * math.sin(a)))


# ── hot water ────────────────────────────────────────────────

def hot_spring(c: Country, at: Square, tag: str) -> None:
    """One pool runs over into the next, each smaller and cooler."""
    c.taken |= {(at[0] + i, at[1] + j) for i in (-1, 0, 1)
                for j in (-1, 0, 1)}
    ground = "grass" if c.biome is Biome.ICELANDS else "gravel"
    c.ground(ground, c.blob(at, 4))
    way, size = c.rng.uniform(0, 360), 2.4
    pool = at
    for _ in range(c.rng.randint(2, 5)):
        pool = _from(pool, way, size + 0.6)
        way += c.rng.uniform(-50, 50)
        size *= c.rng.uniform(0.7, 0.9)
        if not c.inside(pool, 2):
            break
        c.ground(ground, c.blob(pool, size + 1))
        c.put("hot-spring", *pool, size=size)
        reach = range(-1 if size > 1.5 else 0, 2 if size > 1.5 else 1)
        c.taken |= {(pool[0] + i, pool[1] + j) for i in reach for j in reach}
    for spot in ring(c, at, 2.4, 14):
        if c.rng.random() < 0.65:
            c.put("small-boulder", *spot, jitter=0.2,
                  size=c.rng.uniform(0.9, 1.4))
    if c.rng.random() < 0.35:
        c.put("geyser", *_from(at, way + 180, 5), size=1.8)
    some_of(c, at, 4, ("bench", 0.4, {"facing": "south"}),
            ("basket", 0.3, {}), ("stone-toad", 0.25, {"size": 1.4}))
    strewn(c, at, ("fern", "flowers"), 6, 3.5)
