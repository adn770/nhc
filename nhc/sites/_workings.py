"""Where people take from the land what they need: stone, wood and coal;
and where others lie in wait for them. Scenes, as in ``landmarks.py``.
"""

from __future__ import annotations

import math

from nhc.dungeon.model import GroundPatch
from nhc.sites._scene_help import any_side, one_of, some_of
from nhc.sites.places import bare_earth, ring, strewn, track
from nhc.sites.wild import Country, Square


# ── stone ────────────────────────────────────────────────────

def quarry(c: Country, at: Square, tag: str) -> None:
    """A hill cut open in steps, or a pit sunk in the ground."""
    if c.rng.random() < 0.65:
        _cut_hill(c, at)
    else:
        _pit(c, at)
    x, y = at
    _cut_blocks(c, (x + c.rng.choice((-4, 3)), y + 1))
    strewn(c, (x, y + 1), ("rubble", "small-boulder", "small-boulder"),
           c.rng.randint(4, 8), 2.4)
    some_of(c, at, 2.4, ("cart", 0.7, {"facing": "west", "size": 1.5}),
            ("ore", 0.6, {}), ("ladder", 0.5, {}), ("crate", 0.5, {}),
            ("grindstone", 0.3, {}),
            ("square-pillar", 0.6, {"facing": "east"}))
    track(c, (x, min(y + 3, c.h - 1)))


def _raise(c: Country, relief: str, squares: set[Square],
           heart: Square | None = None) -> set[Square]:
    """Ground of a given shape, that nothing is on but the ``heart``."""
    squares = c.whole({
        s for s in squares
        if c.inside(s) and s not in c.water | c.way | c.high})
    if len(squares) < 12:
        return set()
    c.surface.patches.append(GroundPatch(
        "gravel", squares, soft=True, relief=relief))
    for square in squares - {heart}:
        c.surface.tile_at(*square).feature = None
    c.surface.decor = [d for d in c.surface.decor
                       if (d.x, d.y) not in squares]
    edge = {(x, y) for x, y in squares if any(
        s not in squares
        for s in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))}
    c.slopes |= edge
    c.high |= squares
    c.taken |= edge
    return squares


def _cut_hill(c: Country, at: Square) -> None:
    """Steps to the north, each with its face to who comes in."""
    x, y = at
    c.ground("gravel", c.blob(at, 5.5))
    foot, half = y - 3, c.rng.uniform(6, 8)
    lean = c.rng.uniform(-0.25, 0.25)
    for _ in range(c.rng.randint(1, 3)):
        deep = c.rng.randint(5, 7)
        # Two arms come forward at the sides, about the floor.
        shape = {
            (x + i, j) for i in range(-round(half), round(half) + 1)
            for j in range(foot - deep, foot + 4)
            if j <= foot + round(3 * (abs(i) / half) ** 3 + lean * i)
            and ((i / half) ** 2 + ((j - foot) / deep) ** 2 < 1.3)}
        c.high -= shape
        if not _raise(c, "crag", shape):
            return
        foot, half = foot - 3, half - c.rng.uniform(1.5, 2.5)


def _pit(c: Country, at: Square) -> None:
    """Dug down, with a floor that one can still walk into."""
    c.ground("gravel", c.blob(at, 6))
    _raise(c, "hollow", c.blob((at[0], at[1] - 1), 5.4), at)


def _cut_blocks(c: Country, at: Square) -> None:
    """Ready to be carted away, in rows."""
    for j in range(2):
        for i in range(c.rng.randint(1, 3)):
            c.put("carved-block" if c.rng.random() < 0.15 else
                  c.rng.choice(("stacked-blocks", "square-pillar")),
                  at[0] + i, at[1] + 2 * j)


# ── wood ─────────────────────────────────────────────────────

def felled_wood(c: Country, at: Square, tag: str) -> None:
    """A clearing that eats its way into a wood."""
    c.ground("forest-floor", c.blob(at, 6.5))
    towards = c.rng.uniform(math.pi, math.tau)      # not where one comes in
    for x, y in sorted(c.blob(at, 9.5)):
        if (x, y) in c.taken:
            continue
        far = math.dist((x, y), at)
        way = math.cos(math.atan2(y - at[1], x - at[0]) - towards)
        edge = 6.5 - 2.5 * way
        if far > edge and way > -0.4:
            if c.rng.random() < 0.55:
                c.grow([(x, y)], 1.0, trees=0.85)
        elif far > 2 and c.rng.random() < 0.05 + 0.13 * max(0, way):
            c.put("stump", x, y, jitter=0.25,
                  size=c.rng.uniform(0.9, 1.4))
    # The last to fall lie side by side, as they were felled.
    turn = c.rng.uniform(-25, 25)
    for i in range(c.rng.randint(1, 3)):
        c.put("fallen-tree", at[0] + round(3.5 * math.cos(towards)),
              at[1] + round(2.5 * math.sin(towards)) + 2 * i - 1,
              size=2.2, turn=turn + c.rng.uniform(-8, 8))
    some_of(c, at, 3, ("logs", 0.9, {"size": 1.6, "facing": any_side(c)}),
            ("tent", 0.8, {"size": 2.2, "facing": "south"}),
            ("cold-campfire", 0.7, {}), ("grindstone", 0.6, {}),
            ("chopping-block", 0.7, {}), ("woodpile", 0.5, {"long": 2}),
            ("cart", 0.5, {"facing": "east", "size": 1.4}))
    track(c, (at[0], min(at[1] + 2, c.h - 1)))


def charcoal(c: Country, at: Square, tag: str) -> None:
    """Heaps of wood under turf, that smoulder for days: here one, there
    the black round where the last one was."""
    c.ground("grass", c.blob(at, 6))
    c.ground("ash", c.blob(at, 2.8))
    spots = ring(c, at, 5, 6)
    c.rng.shuffle(spots)
    for n, (x, y) in enumerate(spots[:c.rng.randint(2, 4)]):
        if not c.inside((x, y), 2) or (x, y) in c.taken:
            continue
        c.ground("ash", c.blob((x, y), 2.2))
        if n % 2 == 0:
            c.put("charcoal-kiln", x, y, size=c.rng.uniform(1.8, 2.4))
        elif c.rng.random() < 0.7:
            c.put(c.rng.choice(("logs", "sack-pile")), x, y, size=1.3)
    for x, y in sorted(c.blob(at, 8)):
        if math.dist((x, y), at) > 5 and c.rng.random() < 0.12:
            c.put("stump", x, y, jitter=0.25)
    some_of(c, at, 3, ("woodpile", 0.9, {"long": 2}), ("logs", 0.8, {
        "size": 1.4}), ("sack-pile", 0.7, {}), ("basket", 0.5, {}),
            ("tent", 0.5, {"size": 2.0, "facing": "south"}))
    track(c, (at[0], min(at[1] + 3, c.h - 1)))


# ── those who take from the others ───────────────────────────

def outlaws(c: Country, at: Square, tag: str) -> None:
    """Behind a barricade, under a rock, deep in a thicket or within the
    walls of what was a house; and a chest that is not theirs."""
    x, y = at
    bare_earth(c, at, 4.4)
    c.rng.choice((_barricade, _under_a_rock, _thicket, _old_walls))(c, at)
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


def _barricade(c: Country, at: Square) -> None:
    for spot in ring(c, at, 5, 20, gap=0.3):
        if c.rng.random() < 0.6:
            c.put(c.rng.choice(("barricade", "stakes", "boulder")), *spot,
                  turn=math.degrees(math.atan2(
                      spot[1] - at[1], spot[0] - at[0])) + 90)


def _under_a_rock(c: Country, at: Square) -> None:
    x, foot = at[0], at[1] - 5
    half = c.rng.uniform(6, 9)
    _raise(c, "crag", {
        (x + i, foot - j) for i in range(-9, 10) for j in range(0, 6)
        if (i / half) ** 2 + (j / 5.5) ** 2 < 1})
    strewn(c, (x, foot + 2), ("small-boulder", "boulder"), 4, 3)


def _thicket(c: Country, at: Square) -> None:
    for x, y in sorted(c.blob(at, 8.5)):
        dx, dy = x - at[0], y - at[1]
        if math.hypot(dx, dy) > 5 and not (dy > 0 and abs(dx) < 2):
            c.grow([(x, y)], 0.6, trees=0.6)


def _old_walls(c: Country, at: Square) -> None:
    """Of stone, and with holes that nobody mends."""
    x, y = at
    for dy in (-5, 4):
        for i in range(-5, 5, 3):
            if c.rng.random() < (0.85 if dy < 0 else 0.45):
                c.put("stone-wall", x + i + 1, y + dy, long=3,
                      facing="south")
    for dx in (-6, 6):
        for j in range(-4, 4, 3):
            if c.rng.random() < 0.7:
                c.put("stone-wall", x + dx, y + j + 1, long=3,
                      facing="east")
    strewn(c, at, ("rubble",), 5, 4)
