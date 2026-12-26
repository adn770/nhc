"""Holy and strange ground: scenes, as in ``landmarks.py``.

A shrine, a standing stone and a cairn each have several settings: a
grotto, a grove, a henge, a ship of stones.
"""

from __future__ import annotations

import math
from collections.abc import Callable

from nhc.dungeon.model import Decor
from nhc.sites._scene_help import raise_shape
from nhc.sites.places import bare_earth, pave, ring, strewn, track
from nhc.sites.wild import Country, Square

Setting = Callable[[Country, Square], None]


def holy_ground(c: Country, at: Square, tag: str) -> None:
    settings = [s for s in _SETTINGS[tag] if s not in _BROAD]
    # Few places are open enough for these; most of those have one.
    settings += [s for s in _SETTINGS[tag] if s in _BROAD
                 and _open_land(c, at, _BROAD[s])] * 4
    c.rng.choice(settings)(c, at)
    x, y = at
    if c.rng.random() < 0.55:
        track(c, (x, y + 3 if y + 3 < c.h else y))


def _open_land(c: Country, at: Square, reach: int) -> bool:
    """Whether so much about it is level and dry; if so, trees are cut."""
    about = {(at[0] + i, at[1] + j) for i in range(-reach, reach + 1)
             for j in range(-reach, reach + 1)
             if math.hypot(i, j) <= reach}
    if (not all(c.inside(s, 1) for s in about)
            or about & (c.water | c.way | c.high | c.slopes)):
        return False
    _fell(c, about)
    return True


def _fell(c: Country, squares: set[Square]) -> None:
    for square in squares:
        tile = c.surface.tile_at(*square)
        if tile and tile.feature in ("tree", "bush"):
            tile.feature = None
            c.taken.discard(square)


def _paving(c: Country, at: Square) -> None:
    """Square, round, or with stones gone."""
    x, y = at
    square = {(x + i, y + j) for i in range(-2, 3) for j in range(-2, 3)}
    cut = c.rng.choice(("square", "round", "ruined"))
    if cut == "round":
        square = {s for s in square if math.dist(s, at) < 2.5}
    elif cut == "ruined":
        square = {s for s in square
                  if math.dist(s, at) < 1.5 or c.rng.random() < 0.6}
    _lay(c, square)


def _lay(c: Country, squares: set[Square]) -> None:
    """Paving, with no other ground over it."""
    squares = squares - c.way - c.water
    _fell(c, {(x + i, y + j) for x, y in squares
              for i in (-1, 0, 1) for j in (-1, 0, 1)})
    pave(c, squares)
    c.surface.patches = [
        p for p in c.surface.patches if p.squares - squares]
    for patch in c.surface.patches:
        if not patch.relief:
            patch.squares -= squares


# ── shrines ──────────────────────────────────────────────────

def _altar(c: Country, at: Square) -> None:
    if c.rng.random() < 0.7:
        _paving(c, at)
    votive(c, at)


def votive(c: Country, at: Square) -> None:
    """What the faithful bring."""
    x, y = at
    for i in (-1, 1):
        if c.rng.random() < 0.6:
            c.put("candelabrum", x + i, y)
    strewn(c, (x, y + 1), ("flowers", "flowers", "urn"),
           c.rng.randint(2, 5), 1.2)
    how = c.rng.choice(("pillars", "trees", "stones"))
    for i, j in ((-3, -3), (3, -3), (-3, 3), (3, 3)):
        spot = (x + i, y + j)
        if how == "trees" and c.inside(spot):
            c.grow({spot}, 1.0, trees=1.0)
        elif c.rng.random() < 0.8:
            c.put({"pillars": "pillar"}.get(how, "small-boulder"), *spot)


def _offerings(c: Country, at: Square) -> None:
    x, y = at
    for i in (-1, 1):
        c.put("candelabrum", x + i, y)
    strewn(c, (x, y + 1), ("flowers", "flowers", "urn", "jar"),
           c.rng.randint(3, 6), 1.2)


def _grotto(c: Country, at: Square) -> None:
    """In the shelter of a cliff."""
    x, y = at
    half, deep = c.rng.uniform(5, 8), c.rng.uniform(4, 6.5)
    raise_shape(c, "crag", {
        (x + i, y - 1 - j) for i in range(-9, 10) for j in range(8)
        if (i / half) ** 2 + (j / deep) ** 2 < 1})
    c.ground("gravel", c.blob((x, y + 1), 3))
    _offerings(c, at)
    for side in (-1, 1):
        c.put("boulder", x + 3 * side, y, size=c.rng.uniform(1.2, 1.8))
    strewn(c, (x, y + 1), ("mushroom", "fern"), 5, 2.4)


def _spring(c: Country, at: Square) -> None:
    """By the pool where the water comes out."""
    x, y = at
    pool = {s for s in c.blob((x, y - 4), c.rng.uniform(2.6, 3.6))
            if s[1] < y - 1} - c.taken
    c.flood(pool)
    c.ground("meadow", c.blob((x, y - 2), 5.5))
    wet = sorted(pool & c.water)
    for spot in c.rng.sample(wet, min(len(wet), c.rng.randint(2, 5))):
        c.surface.decor.append(Decor(
            c.rng.choice(("lotus-leaves", "lotus-flower")), *spot))
    _offerings(c, at)
    for i in (-2, 0, 2):
        if c.rng.random() < 0.6:
            c.put("small-boulder", x + i, y - 1, jitter=0.2)


def _grove(c: Country, at: Square) -> None:
    """In a ring of trees that somebody planted, or in a wood."""
    c.ground("meadow", c.blob(at, 4))
    for spot in ring(c, at, 4, 14, gap=0.14):
        if c.inside(spot):
            c.grow([spot], 0.95, trees=1.0)
    if c.rng.random() < 0.6:
        c.grow({s for s in c.blob(at, 7.5) if math.dist(s, at) > 5
                and s[1] <= at[1] + 3}, 0.4, trees=0.75)
    _offerings(c, at)


def _avenue(c: Country, at: Square) -> None:
    """At the end of a paved way between pillars or stone figures."""
    x, y = at
    long = min(c.rng.randint(6, 9), c.h - 2 - y)
    _lay(c, {(x + i, y + j) for i in range(-2, 3) for j in range(-2, 3)}
         | {(x + i, y + j) for i in (-1, 0, 1) for j in range(3, long)
            if c.rng.random() < 0.93})
    sides = c.rng.choice(("pillar", "stone-guardian", "obelisk", "fir"))
    for j in range(3, long, 2):
        for i in (-2, 2):
            if c.rng.random() < 0.85:
                c.put(sides, x + i, y + j, size=1.3)
    _offerings(c, at)
    c.put("idol", x, y - 2, size=1.4)


def _chapel(c: Country, at: Square) -> None:
    """What is left of the walls that stood about it."""
    x, y = at
    _lay(c, {(x + i, y + j) for i in range(-2, 3) for j in range(-1, 5)
             if c.rng.random() < 0.8 or max(abs(i), abs(j)) < 2})
    for i in range(-3, 4):
        if c.rng.random() < 0.8:
            c.put("stone-wall", x + i, y - 2, facing="south", long=1)
        if abs(i) > 1 and c.rng.random() < 0.6:
            c.put("stone-wall", x + i, y + 5, facing="south", long=1)
    for j in range(-1, 5):
        for i in (-3, 3):
            if c.rng.random() < 0.65:
                c.put("stone-wall", x + i, y + j, facing="east", long=1)
    for j in (1, 3):
        for i in (-2, 2):
            c.put("pillar" if c.rng.random() < 0.6 else "rubble",
                  x + i, y + j)
    strewn(c, (x, y + 1), ("rubble", "small-boulder", "fern"), 8, 3)
    for i in (-1, 1):
        c.put("candelabrum", x + i, y)


def _crown(c: Country, at: Square) -> None:
    """On the top of a hill, to be seen from afar."""
    c.high -= (hill := c.blob(at, c.rng.uniform(4.5, 6)))
    raise_shape(c, "knoll", hill, at, kind="grass")
    for spot in ring(c, at, 2.4, c.rng.choice((4, 6, 8))):
        c.put("pillar", *spot)
    _offerings(c, at)


# ── standing stones ──────────────────────────────────────────

def _menhir(c: Country, at: Square, size: float) -> None:
    if c.rng.random() < 0.88:
        c.put("monolith" if c.rng.random() < 0.8 else "boulder", *at,
              jitter=0.15, size=size * c.rng.uniform(0.85, 1.15))


def _circle(c: Country, at: Square) -> None:
    if c.rng.random() < 0.15:
        _paving(c, at)
    for spot in ring(c, at, 3.4, c.rng.randint(6, 10)):
        _menhir(c, spot, 1.1)


def _henge(c: Country, at: Square) -> None:
    """Two rounds of stones, the inner one open to the south, within a
    ditch."""
    x, y = at
    c.ground("mud", {
        (x + i, y + j) for i in range(-8, 9) for j in range(-8, 9)
        if 6 < math.hypot(i, j) < 7.6 and not (abs(i) < 2 and j > 0)})
    for spot in ring(c, at, 5, c.rng.randint(12, 16)):
        _menhir(c, spot, 1.1)
    for spot in ring(c, at, 2.6, 5, gap=0.35):
        _menhir(c, spot, 1.7)


def _rows(c: Country, at: Square) -> None:
    """One row through it, or two that lead up to it, at any slant."""
    way = math.radians(c.rng.uniform(0, 180))
    ux, uy = math.cos(way), math.sin(way)
    lanes = c.rng.choice(((0.0,), (-1.6, 1.6), (-2.6, 0.0, 2.6)))
    for lane in lanes:
        for n in range(-10, 11, 2):
            if len(lanes) > 1 or n:
                _menhir(c, (at[0] + round(ux * n - uy * lane),
                            at[1] + round(uy * n + ux * lane)),
                        1.4 - abs(n) * 0.05)


def _spiral(c: Country, at: Square) -> None:
    """They grow smaller as they wind away from it."""
    turn, way = c.rng.uniform(0, math.tau), c.rng.choice((-1, 1))
    for n in range(20):
        reach = 2 + n * 0.27
        turn += way * 1.75 / reach
        c.put("monolith", at[0] + round(reach * math.cos(turn)),
              at[1] + round(reach * math.sin(turn)), jitter=0.1,
              size=1.6 - n * 0.045)


# ── cairns ───────────────────────────────────────────────────

def _heap(c: Country, at: Square) -> None:
    bare_earth(c, at, 2.4, "gravel")
    for spot in c.rng.sample(ring(c, at, 3, 8), c.rng.randint(1, 3)):
        c.put("cairn", *spot, jitter=0.2)
    strewn(c, at, ("small-boulder",), c.rng.randint(4, 9), 1.8)


def _summit(c: Country, at: Square) -> None:
    """On a height, with a pole that says so."""
    c.high -= (hill := c.blob(at, c.rng.uniform(4.5, 6.5)))
    rocky = c.rng.random() < 0.5
    raise_shape(c, "crag" if rocky else "knoll", hill, at,
                kind="gravel" if rocky else "grass")
    c.put("banner", at[0] + 1, at[1] - 1)
    strewn(c, at, ("small-boulder",), c.rng.randint(4, 8), 2.4)


def _line(c: Country, at: Square) -> None:
    """One of a file of them, that show a way over the land."""
    slope = c.rng.uniform(-0.5, 0.5)
    phase = c.rng.uniform(0, math.tau)
    for x in range(at[0] % 5 + 1, c.w - 2, 5):
        if abs(x - at[0]) > 2:
            y = at[1] + (x - at[0]) * slope + 1.5 * math.sin(phase + x / 5)
            c.put("cairn", x, round(y), size=c.rng.uniform(0.9, 1.3))
    bare_earth(c, at, 2, "gravel")


def _ship(c: Country, at: Square) -> None:
    """Stones in the shape of a ship, for one who had one."""
    half, beam = c.rng.randint(6, 8), c.rng.uniform(2.4, 3.0)
    slant = math.radians(c.rng.choice((0, 0, 20, -20, 90)))
    ux, uy = math.cos(slant), math.sin(slant)
    for n in range(-half, half + 1):
        wide = beam * (1 - (n / half) ** 2)
        for side in (-1, 1) if wide > 0.4 else (1,):
            c.put("monolith" if abs(n) == half else "boulder",
                  at[0] + round(ux * n - uy * wide * side),
                  at[1] + round(uy * n + ux * wide * side),
                  size=1.7 if abs(n) == half else 1.1)
    bare_earth(c, at, 2, "gravel")


def _field(c: Country, at: Square) -> None:
    """Many of them on stony ground: one for each who fell here."""
    c.ground("gravel", c.blob(at, 7))
    for spot in sorted(c.blob(at, 6.5)):
        i, j = spot[0] - at[0], spot[1] - at[1]
        if not i % 3 and not j % 2 and c.rng.random() < 0.6:
            c.put("cairn", *spot, jitter=0.35, size=c.rng.uniform(0.7, 1.2))
    if c.rng.random() < 0.6:
        c.put("grave-cross", at[0] + 2, at[1] - 1)


# ── the strange ──────────────────────────────────────────────

def crystal_bed(c: Country, at: Square) -> None:
    bare_earth(c, at, 3, "gravel")
    for _ in range(c.rng.randint(5, 11)):
        near = (at[0] + round(c.rng.gauss(0, 1.9)),
                at[1] + round(c.rng.gauss(0, 1.6)))
        c.put("crystal", *near, jitter=0.25, size=c.rng.uniform(0.7, 1.5))


def old_gate(c: Country, at: Square) -> None:
    """An arch, with the stones that hold it or held it."""
    if c.rng.random() < 0.8:
        _paving(c, at)
    things = c.rng.choice(("rune-stone", "obelisk", "pillar"))
    for spot in ring(c, at, 3, c.rng.choice((4, 6, 8))):
        c.put(things if c.rng.random() < 0.8 else "rubble", *spot)


def wonder(c: Country, at: Square) -> None:
    if c.rng.random() < 0.8:
        _paving(c, at)
    for spot in ring(c, at, 3, c.rng.choice((4, 6))):
        c.put(c.rng.choice(("pillar", "pillar", "rubble")), *spot)
    strewn(c, at, ("flowers", "rubble"), c.rng.randint(1, 5), 2)


_SETTINGS: dict[str, tuple[Setting, ...]] = {
    "shrine": (_altar, _altar, _grotto, _spring, _grove, _avenue, _chapel,
               _crown),
    "monolith": (_circle, _circle, _henge, _rows, _spiral),
    "cairn": (_heap, _summit, _line, _ship, _field),
    "crystals": (crystal_bed,), "portal": (old_gate,), "wonder": (wonder,),
}
# Those that take much room, and how much each way.
_BROAD: dict[Setting, int] = {_henge: 8, _ship: 8, _spiral: 7}
