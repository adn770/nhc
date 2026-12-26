"""Small things to come across in open country, each a trace of somebody
or something: a homestead gone wild, a trail of dropped goods, a tree that
came down. They are named, by biome, in :mod:`nhc.sites.wild`."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nhc.sites.wild import Country


def _line(c: Country, at: tuple[int, int], reach: int,
          ) -> list[tuple[int, int]]:
    """Squares in a line that wanders, through one."""
    a = c.rng.uniform(0, math.tau)
    x, y = at[0] - reach * math.cos(a), at[1] - reach * math.sin(a)
    out: list[tuple[int, int]] = []
    for _ in range(2 * reach + 1):
        square = (round(x), round(y))
        if square not in out:
            out.append(square)
        a += c.rng.uniform(-0.3, 0.3)
        x, y = x + math.cos(a), y + math.sin(a)
    return out


def old_homestead(c: Country) -> None:
    """A hearth and a corner of wall, and the garden run wild."""
    at = c.spot(4)
    if at is None:
        return
    x, y = at
    c.ground("dirt", c.blob(at, 2.6))
    c.put("cold-hearth", x, y - 2, facing="south", size=1.3)
    for i in range(-3, 4):
        if i and c.rng.random() < 0.7:
            c.put("stone-wall", x + i, y - 3, facing="south")
        if c.rng.random() < 0.6:
            c.put("stone-wall", x - 3, y + i, facing="east")
    for _ in range(c.rng.randint(3, 6)):
        c.put(c.rng.choice(("rubble", "small-boulder", "plank")),
              x + c.rng.randint(-2, 3), y + c.rng.randint(-2, 3), jitter=0.2,
              turn=c.rng.uniform(0, 360))
    for near in sorted(c.blob((x + 3, y + 3), 2)):
        if c.rng.random() < 0.5:
            c.put("flowers", *near, jitter=0.25)
    c.surface.tile_at(x + 1, y).buried = [
        c.rng.choice(("gold", "gem_garnet", "dagger"))]


def fallen_giant(c: Country) -> None:
    """A great tree that came down, and what grows on it since."""
    at = c.spot(2)
    if at is None:
        return
    x, y = at
    c.put("fallen-tree", x, y, size=c.rng.uniform(2.6, 3.4),
          turn=c.rng.choice((-20, -8, 10, 25)))
    c.taken |= {(x + i, y) for i in (-1, 1)}
    for near in sorted(c.blob(at, 2.6)):
        if c.rng.random() < 0.35:
            c.put(c.rng.choice(("mushroom", "fern", "fern")), *near,
                  jitter=0.25)


def trail_of_goods(c: Country) -> None:
    """Somebody ran, and let go of one thing after another."""
    at = c.spot(3)
    if at is None:
        return
    line = _line(c, at, c.rng.randint(4, 6))
    goods = ["basket", "coins", "rope", "sack", "coins"]
    c.rng.shuffle(goods)
    for i, square in enumerate(line[:-1]):
        if i % 2 == 0 and goods:
            c.put(goods.pop(), *square, jitter=0.2)
        elif c.rng.random() < 0.3:
            c.put("bloodstain", *square, jitter=0.2, size=0.7)
    c.put("bones", *line[-1], holds=(c.rng.choice(
        (("gold", "3d8"), ("potion_healing", ""), ("short_sword", ""))),))


def game_trail(c: Country) -> None:
    """Prints that lead to a hole in the ground."""
    at = c.spot(3)
    if at is None:
        return
    line = _line(c, at, 6)
    for (ax, ay), (bx, by) in zip(line, line[1:]):
        c.put("paw-prints", ax, ay, jitter=0.1, size=0.8, facing=(
            ("east" if bx > ax else "west") if ax != bx
            else "south" if by > ay else "north"))
    c.put("hole", *line[-1], size=1.4)
    for near in sorted(c.blob(line[-1], 1.6)):
        if c.rng.random() < 0.3:
            c.put(c.rng.choice(("bones", "dung-heap", "small-boulder")),
                  *near, jitter=0.2)


def lookout(c: Country) -> None:
    """Somebody sat here and kept watch, day after day."""
    at = c.spot(2)
    if at is None:
        return
    x, y = at
    c.ground("dirt", c.blob(at, 1.6))
    c.put("cairn", x, y, size=1.5)
    c.put("stool", x + 1, y + 1)
    c.put("cold-campfire", x - 1, y + 1, size=1.2)
    if c.rng.random() < 0.3:
        c.put("telescope", x + 1, y - 1, turn=c.rng.uniform(0, 360))
    elif c.rng.random() < 0.6:
        c.put("spent-arrows", x + 2, y, jitter=0.2)


def picnic(c: Country) -> None:
    """A cloth on the grass. Whoever laid it is not here."""
    at = c.spot(2)
    if at is None:
        return
    x, y = at
    c.put("round-rug", x, y, size=2.2)
    c.put("basket", x + 1, y, holds=(c.rng.choice(
        (("bread", ""), ("rations", ""), ("gold", "1d6"))),))
    c.put("cushions", x - 1, y + 1, jitter=0.2)
    if c.rng.random() < 0.5:
        c.put("anthill", x - 2, y - 1, jitter=0.2)


def carcass(c: Country) -> None:
    """What the wolves left, and the crows at it."""
    at = c.spot(2)
    if at is None:
        return
    x, y = at
    c.put("bloodstain", x, y + 1, size=1.3)
    c.put("ribs", x, y, size=1.4, turn=c.rng.uniform(-40, 40))
    for near in c.rng.sample(sorted(c.blob(at, 2.6)), 3):
        c.put("crow", *near, jitter=0.2, size=0.7,
              turn=c.rng.uniform(0, 360))


def struck_tree(c: Country) -> None:
    """Where the lightning fell."""
    at = c.spot(2)
    if at is None:
        return
    c.ground("ash", c.blob(at, 2.2))
    c.put("dead-tree", *at, size=1.8)
    for near in sorted(c.blob(at, 2.2)):
        if c.rng.random() < 0.22:
            c.put(c.rng.choice(("logs", "small-boulder", "stump")), *near,
                  jitter=0.2, size=0.8)


def duel(c: Country) -> None:
    """Two that settled it here, and neither won."""
    at = c.spot(3)
    if at is None:
        return
    x, y = at
    c.ground("dirt", c.blob(at, 2.0))
    for side in (-1, 1):
        c.put("bones", x + 2 * side, y, jitter=0.15)
        c.put("fallen-arms", x + side, y, turn=c.rng.uniform(0, 360))
    c.put("skull", x, y + 1, jitter=0.3, size=0.7)
    c.surface.tile_at(x, y).buried = ["gold"]


def ant_city(c: Country) -> None:
    """One anthill after another, and nothing green between them."""
    at = c.spot(2)
    if at is None:
        return
    c.ground("dirt", c.blob(at, 3.0))
    for near in sorted(c.blob(at, 2.8)):
        if c.rng.random() < 0.35:
            c.put("anthill", *near, jitter=0.25,
                  size=c.rng.uniform(0.7, 1.7))


def ice_fishing(c: Country) -> None:
    """A hole cut in the ice, and a stool by it."""
    at = c.spot(2)
    if at is None:
        return
    x, y = at
    c.put("ice-hole", x, y, size=1.6)
    c.put("stool", x + 1, y + 1)
    c.put("basket", x + 2, y + 1, jitter=0.1)


def old_wall(c: Country) -> None:
    """A length of wall that parts nothing from nothing any more."""
    at = c.spot(4)
    if at is None:
        return
    x, y = at
    flat = c.rng.random() < 0.6
    for i in range(-5, 6):
        spot = (x + i, y) if flat else (x, y + i)
        if c.rng.random() < 0.72:
            c.put("stone-wall", *spot, facing="south" if flat else "east")
        elif c.rng.random() < 0.7:
            c.put("small-boulder", *spot, jitter=0.3)
