"""Where beasts live: scenes, as in ``landmarks.py``."""

from __future__ import annotations

from nhc.dungeon.model import Decor
from nhc.hexcrawl.model import Biome
from nhc.sites._scene_help import any_side, raise_shape
from nhc.sites.places import Scene, bare_earth, prints, ring, strewn
from nhc.sites.wild import Country, Square

_LEFT = ((("gold", "3d6"),), (("rations", ""),), (("dagger", ""),))


def lair(nest: bool) -> Scene:
    """A hole that opens southwards, or a nest."""
    def scene(c: Country, at: Square, tag: str) -> None:
        x, y = at
        flat = c.biome in (Biome.MARSH, Biome.SWAMP)
        if nest:
            c.rng.choice((_ring, _twigs) if flat else
                         (_ring, _twigs, _ledge))(c, at)
            c.surface.decor.append(Decor("nest", x, y, size=2.4))
            for i in c.rng.sample((-1, 0, 1), c.rng.randint(1, 2)):
                c.put("eggs", x + i, y + 1, jitter=0.2)
        else:
            c.rng.choice((_roots, _rocks) if flat else
                         (_cave, _cave, _roots, _warren, _rocks))(c, at)
        strewn(c, (x, y + 2), ("bones", "bones", "skull"),
               c.rng.randint(2, 6), 1.7)
        if c.rng.random() < 0.7:
            prints(c, at)
        if c.rng.random() < 0.35:   # somebody who did not get away
            strewn(c, (x, y + 2), ("sack",), 1, 2, c.rng.choice(_LEFT))
    return scene


# ── holes ────────────────────────────────────────────────────

def _cliff(c: Country, x: int, foot: int, half: float, deep: float) -> None:
    raise_shape(c, "crag", {
        (x + i, foot - j) for i in range(-9, 10) for j in range(8)
        if (i / half) ** 2 + (j / deep) ** 2 < 1})


def _cave(c: Country, at: Square) -> None:
    """At the foot of a cliff, with what has fallen from it."""
    x, y = at
    bare_earth(c, (x, y + 1), c.rng.uniform(2.6, 3.6))
    _cliff(c, x + c.rng.randint(-2, 2), y - 1, c.rng.uniform(5, 8),
           c.rng.uniform(4, 6.5))
    for side in (-1, 1):
        for i in range(c.rng.randint(1, 3)):
            c.put("boulder", x + side * (2 + i), y + c.rng.randint(0, 1),
                  facing=any_side(c), size=c.rng.uniform(1.0, 1.7),
                  jitter=0.2)


def _roots(c: Country, at: Square) -> None:
    """Under a great tree that came down, in a thicket."""
    x, y = at
    bare_earth(c, at, 3)
    c.put("fallen-tree", x, y - 2, size=4.2, turn=c.rng.uniform(60, 120))
    c.taken |= {(x + i, y - 2) for i in (-2, -1, 1, 2)}
    c.put("stump", x + c.rng.choice((-2, 2)), y - 1, size=1.6)
    for spot in sorted(c.blob(at, 6)):
        if spot[1] < y + 1 and max(
                abs(spot[0] - x), abs(spot[1] - y)) > 2:
            c.grow([spot], 0.35, trees=0.5)


def _warren(c: Country, at: Square) -> None:
    """A hill with many holes; this is the one that is used."""
    x, y = at
    hill = c.blob((x, y - 1), 5.5)
    c.high -= hill              # it is one with what was there
    hill = raise_shape(c, "knoll", hill, at, kind="grass")
    bare_earth(c, at, 2)
    spots = [s for s in ring(c, (x, y - 1), 3.2, 9)
             if s in hill and max(abs(s[0] - x), abs(s[1] - y)) > 1]
    for spot in c.rng.sample(spots, min(len(spots), c.rng.randint(3, 5))):
        c.ground("mud", c.blob(spot, 1.2))
        c.put("hole", *spot, size=1.1)


def _rocks(c: Country, at: Square) -> None:
    x, y = at
    bare_earth(c, at, c.rng.uniform(2.8, 3.8))
    _stones(c, x, y, 0.92)


def _stones(c: Country, x: int, y: int, share: float) -> None:
    for i, j in ((-2, 0), (-2, -1), (-1, -2), (0, -2), (1, -2), (2, -1),
                 (2, 0), (-2, 1), (2, 1)):
        if c.rng.random() < share:
            c.put("boulder", x + i, y + j, facing=any_side(c),
                  size=c.rng.uniform(1.0, 1.6))


# ── nests ────────────────────────────────────────────────────

def _ring(c: Country, at: Square) -> None:
    bare_earth(c, at, c.rng.uniform(2.8, 3.8))
    _stones(c, *at, 0.35)


def _twigs(c: Country, at: Square) -> None:
    """Whole trees were brought to line it."""
    bare_earth(c, at, 3.4)
    for n, spot in enumerate(ring(c, at, 3, 9)):
        if c.rng.random() < 0.75:
            c.put("fallen-tree" if n % 2 else "logs", *spot, size=1.5,
                  turn=n * 40.0 + 90.0)


def _ledge(c: Country, at: Square) -> None:
    """High on a rock, from where all the land is seen."""
    x, y = at
    raise_shape(c, "crag", c.blob(at, c.rng.uniform(4.5, 6), flat=0.8), at)
    strewn(c, (x, y + 5), ("small-boulder", "rubble", "bones"), 6, 2)
