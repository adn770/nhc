"""Pieces of the land about a building, each with a use of its own.

A plot is a function which furnishes a rectangle, with the size it asks
for. :func:`lay_plots` finds room for them.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterable, Sequence

from nhc.dungeon.model import Decor, Level, Rect, Terrain, Tile
from nhc.dungeon.placing import Square, covered
from nhc.sites._ground import beside_doors, fence_round
from nhc.sites._moat import within as inside
from nhc.sites._site import Site

Put = Callable[[Level, Rect, random.Random], None]
Plot = tuple[Put, tuple[int, int]]


def squares(r: Rect, by: int = 0) -> set[Square]:
    """Those of a rectangle, grown ``by`` so many on each side."""
    return {(x, y) for x in range(r.x - by, r.x2 + by)
            for y in range(r.y - by, r.y2 + by)}


def corners(r: Rect) -> list[Square]:
    return [(r.x, r.y), (r.x2 - 1, r.y), (r.x, r.y2 - 1),
            (r.x2 - 1, r.y2 - 1)]


def lay_plots(
    site: Site, plots: Sequence[Plot], many: int, rng: random.Random,
    *, keep_off: Iterable[Square] = (), clear: int = 2,
    within: Sequence[Square] = (),
) -> set[Square]:
    """Lay ``many`` of the ``plots`` where nothing is yet, ``clear``
    squares from every building, and inside the polygon ``within`` if
    there is one. Returns the squares they take."""
    surface = site.surface
    taken = set(keep_off) | beside_doors(site) | {
        (e.x, e.y) for e in surface.entities} | {
        s for p in surface.patches for s in p.squares} | {
        s for d in surface.decor for s in covered(d)}
    for b in site.buildings:
        taken |= squares(b.base_rect, clear)
    ours: set[Square] = set()
    for put, (w, h) in rng.sample(list(plots), min(many, len(plots))):
        spots = [
            spot for x in range(3, surface.width - w - 2)
            for y in range(3, surface.height - h - 2)
            if not squares(spot := Rect(x, y, w, h), 1) & taken
            and (not within or all(
                inside(within, i + .5, j + .5) for i, j in squares(spot, 1)))]
        if not spots:
            continue
        spot = rng.choice(spots)
        for at in squares(spot, 1):
            surface.tile_at(*at).feature = None
        put(surface, spot, rng)
        ours |= squares(spot, 1)
        taken |= ours
    return ours


def water(surface: Level, r: Rect) -> list[Square]:
    """A pool without the corners of its rectangle."""
    wet = sorted(squares(r) - set(corners(r)))
    for at in wet:
        surface.set_tile(*at, Tile(terrain=Terrain.WATER))
    return wet


def burials(surface: Level, r: Rect, rng: random.Random) -> None:
    """Those who were here before, in rows behind a fence."""
    fence_round(surface, r, gap=rng.choice(("north", "south")))
    for x in range(r.x + 1, r.x2 - 1, 2):
        for y in range(r.y + 1, r.y2 - 1, 2):
            if rng.random() < 0.85:
                surface.decor.append(Decor(
                    rng.choice(("gravestone", "grave-cross")), x, y))


def strew(surface: Level, r: Rect, rng: random.Random,
          things: Iterable[tuple[str, float]], size: float = 1.0) -> None:
    """Each of ``things`` as likely as it says, on squares of the plot
    that have none."""
    free = sorted(squares(r) - {
        s for d in surface.decor for s in covered(d)})
    rng.shuffle(free)
    for thing, likely in things:
        if free and rng.random() < likely:
            surface.decor.append(Decor(
                thing, *free.pop(), size=size, turn=rng.uniform(-20, 20)))
