"""Great figures cut into the turf, or pressed into it.

Somebody took the grass off a hillside in the shape of a horse; somebody
else laid the corn of a field in rings. They are drawn in the words of
:mod:`nhc.dungeon.shapes`, ``0:0`` being the north-west corner of their
frame, and each has a heart: a place to stand and make a wish.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from shapely import affinity
from shapely.geometry import box
from shapely.prepared import prep

from nhc.dungeon.model import Decor, GroundPatch
from nhc.dungeon.shapes import compass, parse_shapes
from nhc.sites.wild import Country, Square


@dataclass(frozen=True)
class Figure:
    shapes: tuple[str, ...]
    heart: tuple[float, float]


def _rings() -> tuple[str, ...]:
    """Rings with smaller rounds about them, as in a field of corn."""
    middle = (8.0, 8.0)
    out = ["ring 11 9.6 at 8:8", "circle 4.4 at 8:8"]
    for turn in (0, 120, 240):
        x, y = compass(turn, 6.6, middle)
        i, j = compass(turn, 2, middle)
        out += [f"circle 2.8 at {x:.2f}:{y:.2f}",
                f"tube 0.8 through {i:.2f}:{j:.2f} {x:.2f}:{y:.2f}"]
    return tuple(out)


CUT: dict[str, Figure] = {
    "horse": Figure((
        "tube 1.5 curved through 2.4:3.2 6:4.4 11:3.4 15:4.2",
        "tube 1.1 curved through 14.6:4.2 16.6:2 18.6:2",
        "tube 0.8 through 18.5:2 19.4:3.4",
        "tube 0.8 curved through 12:3.8 14:6.4 13.2:9",
        "tube 0.8 curved through 14.6:4.4 17:6 19:5.4",
        "tube 0.8 curved through 5.4:4.2 4.6:6.8 6.4:9.2",
        "tube 0.8 curved through 3.2:3.6 2:6 0.6:8.4",
        "tube 0.6 curved through 2.6:3 1.2:2 0.6:0.6"), (17.6, 2)),
    "giant": Figure((
        "circle 3 at 7:1.6", "ellipse 4x6.4 at 7:6",
        "tube 0.9 curved through 5.6:4.2 2.8:4.8 1.6:2.2",
        "tube 1.4 through 1.6:3 1.1:0.8",
        "tube 0.9 curved through 8.4:4.2 11:5.2 12.6:7.4",
        "tube 1.1 curved through 6:8.4 5.2:11 5.6:13.4",
        "tube 1.1 curved through 8:8.4 9:11 8.6:13.4",
        "tube 0.9 through 5.6:13.2 4.2:13.4",
        "tube 0.9 through 8.6:13.2 10.2:13.4"), (7, 1.6)),
    "serpent": Figure((
        "tube 1.3 curved through 0.8:2 3.6:5.4 7:2.4 10.4:5.6 14:2.6 17:4",
        "circle 2.8 at 17.8:4.2", "tube 0.5 through 18.8:4.4 20.4:5.2",
        "tube 0.6 through 0.9:2.2 0.4:0.6"), (17.8, 4.2)),
    "sun": Figure((
        "star 12 15 7.6 at 7.5:7.5", "cut ring 7.4 6.4 at 7.5:7.5"),
        (7.5, 7.5)),
    "spiral": Figure(("spiral 1.2 14 2.6 at 7:7",), (7, 7)),
}
PRESSED: dict[str, Figure] = {
    "rings": Figure(_rings(), (8, 8)),
    "flower": Figure((
        "flower 6 13 at 6.5:6.5", "cut ring 6.2 5.2 at 6.5:6.5"),
        (6.5, 6.5)),
}


def draw(c: Country, figure: Figure, kind: str) -> Square | None:
    """Lay the figure where it spoils the least, and return the square
    of its heart; None if nowhere can."""
    rng = c.rng
    drawn = parse_shapes(figure.shapes)
    heart = affinity.translate(box(0, 0, 0.01, 0.01), *figure.heart).centroid
    turn, flip = rng.uniform(-14, 14), rng.choice((1, -1))
    middle = drawn.centroid

    def laid(geom):
        geom = affinity.scale(geom, xfact=flip, origin=middle)
        return affinity.rotate(geom, turn, origin=middle)

    drawn, heart = laid(drawn), laid(heart)
    x0, y0, x1, y1 = drawn.bounds
    spots = [(x, y) for x in range(1, int(c.w - (x1 - x0)) - 1)
             for y in range(1, int(c.h - (y1 - y0)) - 4)]
    best: tuple[int, set[Square], float, float] | None = None
    for x, y in rng.sample(spots, min(len(spots), 30)):
        dx, dy = x - x0, y - y0
        own = _squares(affinity.translate(drawn, dx, dy))
        at = (math.floor(heart.x + dx), math.floor(heart.y + dy))
        if own & (c.water | c.way) or at in c.water | c.way:
            continue
        spoilt = len(own & c.taken)
        if best is None or spoilt < best[0]:
            best = spoilt, own, dx, dy
    if best is None or best[0] > 14:
        return None
    _, own, dx, dy = best
    at = (math.floor(heart.x + dx), math.floor(heart.y + dy))
    entry = own & c.taken
    c.drain((entry | {at}) & {
        s for s in entry | {at} if c.surface.tile_at(*s).feature
        or any((d.x, d.y) == s for d in c.surface.decor)})
    c.surface.patches.append(GroundPatch(
        kind, own, shape=affinity.translate(drawn, dx, dy)))
    c.surface.decor.append(Decor("glyph", *at, size=1.2))
    c.taken |= own | {at}
    return at


def _squares(drawn) -> set[Square]:
    has = prep(drawn)
    x0, y0, x1, y1 = drawn.bounds
    return {(x, y) for x in range(math.floor(x0), math.ceil(x1))
            for y in range(math.floor(y0), math.ceil(y1))
            if has.intersects(box(x + 0.2, y + 0.2, x + 0.8, y + 0.8))}


def turf(kind: str, of: dict[str, Figure] = CUT):
    """A find: one of those figures, cut down to such ground."""
    def find(c: Country) -> None:
        draw(c, of[c.rng.choice(sorted(of))], kind)
    return find
