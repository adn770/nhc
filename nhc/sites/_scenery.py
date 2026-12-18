"""Scenery for the small sites: trees, rocks and the like, as decor.

Every function draws from an rng of its own, seeded by the site's id,
so that adding scenery never moves what a caller's rng decides. Decor
neither blocks nor does anything in play.
"""

from __future__ import annotations

import random

from nhc.dungeon.model import Decor, Level, SurfaceType, Terrain


def _taken(surface: Level) -> set[tuple[int, int]]:
    """Squares the scenery leaves alone: things, and the way in."""
    taken = {(d.x, d.y) for d in surface.decor}
    path = surface.width // 2
    for x, y, tile in surface.iter_world():
        if tile.feature:
            taken |= {(x + i, y + j)
                      for i in range(-2, 3) for j in range(-2, 3)}
        elif (tile.terrain is Terrain.WALL
              or tile.surface_type is not SurfaceType.FIELD
              or (abs(x - path) <= 1 and y >= surface.height - 5)):
            taken.add((x, y))
    return taken


def scatter_wild(
    surface: Level, site_id: str, *, density: float = 0.5,
) -> None:
    """A ragged belt of trees, bushes and stones around a clearing.

    ``density`` is the chance of something standing on an outermost
    square; it falls off towards the middle.
    """
    rng = random.Random(f"{site_id}:wild")
    taken = _taken(surface)
    for y in range(1, surface.height - 1):
        for x in range(1, surface.width - 1):
            edge = min(x, y, surface.width - 1 - x,
                       surface.height - 1 - y)
            roll = rng.random()
            kind = rng.random()
            if edge > 3 or (x, y) in taken:
                continue
            if roll >= density / edge:
                continue
            thing = ("tree" if kind < 0.45 else
                     "bush" if kind < 0.85 else
                     "boulder" if kind < 0.93 else "small-boulder")
            surface.decor.append(Decor(thing, x, y))


def mushroom_ring(
    surface: Level, site_id: str, centre: tuple[int, int],
) -> None:
    """A fairy ring around the middle mushroom."""
    rng = random.Random(f"{site_id}:ring")
    cx, cy = centre
    for i, j in ((0, -2), (1, -2), (2, -1), (2, 0), (2, 1), (1, 2),
                 (0, 2), (-1, 2), (-2, 1), (-2, 0), (-2, -1), (-1, -2)):
        x, y = cx + i, cy + j
        if not (1 <= x < surface.width - 1
                and 1 <= y < surface.height - 1):
            continue
        surface.decor.append(Decor(
            "mushroom", x, y, dx=rng.uniform(-0.2, 0.2),
            dy=rng.uniform(-0.2, 0.2)))


def rocks_around(
    surface: Level, site_id: str, centre: tuple[int, int],
) -> None:
    """Rocks on three sides of a den's mouth; it opens southwards."""
    rng = random.Random(f"{site_id}:rocks")
    cx, cy = centre
    for i, j in ((-2, 0), (-2, -1), (-1, -2), (0, -2), (1, -2), (2, -1),
                 (2, 0), (-2, 1), (2, 1)):
        surface.decor.append(Decor(
            "boulder", cx + i, cy + j,
            facing=rng.choice(("north", "south", "east", "west")),
            size=rng.uniform(1.0, 1.5)))
