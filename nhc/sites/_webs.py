"""Woods that spiders have taken: dead trees wrapped in silk, tied to one
another, and what was caught between them."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from nhc.dungeon.model import Decor

if TYPE_CHECKING:
    from nhc.sites.wild import Country, Square

_OPEN = ("orb-web", "orb-web", "torn-web", "sheet-web")
_APART = 2.6            # squares between two trees: one goes through
_TIED = 5.8             # as far as a curtain is hung


def web_wood(c: Country, at: Square, reach: float, trees: int) -> list[Square]:
    """Wrapped trees about a square that stays open, with curtains from
    one to another. Where the trees are."""
    stand: list[Square] = []
    for _ in range(trees * 12):
        if len(stand) == trees:
            break
        a = c.rng.uniform(0, math.tau)
        r = reach * math.sqrt(c.rng.uniform(0.2, 1.0))
        spot = (round(at[0] + r * math.cos(a)), round(at[1] + r * math.sin(a)))
        if (math.dist(spot, at) < 2.5 or not c.inside(spot, 1)
                or spot in c.water or spot in c.way
                or any(math.dist(spot, s) < _APART for s in stand)):
            continue
        if c.put("webbed-tree", *spot, size=c.rng.uniform(1.9, 2.8),
                 turn=c.rng.uniform(0, 360)):
            stand.append(spot)
    _tie(c, at, stand)
    return stand


def _tie(c: Country, at: Square, stand: list[Square]) -> None:
    """Each tree to its nearest ones, and never across the heart."""
    tied: list[tuple[Square, Square]] = []
    pairs = sorted(
        (math.dist(a, b), a, b) for i, a in enumerate(stand)
        for b in stand[:i])
    count = dict.fromkeys(stand, 0)
    for far, a, b in pairs:
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        if (far > _TIED or count[a] > 1 or count[b] > 1
                or math.dist((mx, my), at) < 1.6
                or any(_cross(a, b, *other) for other in tied)
                or c.rng.random() < 0.15):
            continue
        x, y = round(mx), round(my)
        c.surface.decor.append(Decor(
            "web-curtain", x, y, size=far, dx=mx - x, dy=my - y,
            turn=math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 360))
        tied.append((a, b))
        count[a] += 1
        count[b] += 1


def _cross(a: Square, b: Square, p: Square, q: Square) -> bool:
    def side(u: Square, v: Square, w: Square) -> int:
        return (v[0] - u[0]) * (w[1] - u[1]) - (v[1] - u[1]) * (w[0] - u[0])

    if {a, b} & {p, q}:
        return False
    return (side(a, b, p) * side(a, b, q) < 0
            and side(p, q, a) * side(p, q, b) < 0)


def hang_webs(c: Country, at: Square, count: int, spread: float) -> None:
    """Webs of every shape about a square."""
    for n in range(count):
        near = (at[0] + round(c.rng.gauss(0, spread)),
                at[1] + round(c.rng.gauss(0, spread)))
        if near == at:
            continue
        # One of them is somebody's home.
        thing = "funnel-web" if n == 0 else c.rng.choice(_OPEN)
        c.put(thing, *near, size=c.rng.uniform(1.2, 2.3), jitter=0.2)
