"""Scenery for the small sites: trees, rocks and the like, as decor.

Every function draws from an rng of its own, seeded by the site's id,
so that adding scenery never moves what a caller's rng decides. What is
solid among it blocks in play, but never closes a way (``settle.py``).
"""

from __future__ import annotations

import random

from nhc.dungeon.building import Building
from nhc.dungeon.model import Decor, Level, SurfaceType, Terrain
from nhc.dungeon.placing import Floor, PlacingError, parse_phrase, place
from nhc.sites._site import Enclosure, Site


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


def strew(
    surface: Level, site_id: str, centre: tuple[int, int],
    things: tuple[str, ...], count: int,
) -> None:
    """More of the same around a centrepiece, thinning outwards."""
    rng = random.Random(f"{site_id}:strewn")
    cx, cy = centre
    taken = {(d.x, d.y) for d in surface.decor} | {centre}
    for _ in range(count):
        x = cx + round(rng.gauss(0, 1.6))
        y = cy + round(rng.gauss(0, 1.3))
        if (x, y) in taken or not (1 <= x < surface.width - 1
                                   and 1 <= y < surface.height - 1):
            continue
        taken.add((x, y))
        surface.decor.append(Decor(
            rng.choice(things), x, y, dx=rng.uniform(-0.25, 0.25),
            dy=rng.uniform(-0.25, 0.25)))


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


def breach(enclosure: Enclosure, site_id: str) -> None:
    """Bring down pieces of a wall, clear of its gates and corners."""
    rng = random.Random(f"{site_id}:breach")
    corners = enclosure.polygon
    for edge, (ax, ay) in enumerate(corners):
        bx, by = corners[(edge + 1) % len(corners)]
        length = abs(bx - ax) + abs(by - ay)
        at = 0.0
        while True:
            at += rng.uniform(2.5, 5.5)
            half = rng.uniform(0.4, 1.3)
            if at + half > length - 1.2:
                break
            t = at / length
            x, y = ax + (bx - ax) * t, ay + (by - ay) * t
            if all(abs(x - gx) + abs(y - gy) > n + half + 1
                   for gx, gy, n in enclosure.gates):
                enclosure.gaps.append((edge, t, half))
            at += half


def scatter_rubble(surface: Level, site_id: str, building: Building) -> None:
    """Fallen stones in and around a roofless building, and what grows
    over them."""
    rng = random.Random(f"{site_id}:rubble")
    inside = building.base_shape.floor_tiles(building.base_rect)
    taken = {(d.x, d.y) for d in surface.decor}
    r = building.base_rect
    for y in range(r.y - 2, r.y2 + 2):
        for x in range(r.x - 2, r.x2 + 2):
            tile = surface.tile_at(x, y)
            if tile is None or tile.feature or (x, y) in taken:
                continue
            roll = rng.random()
            chance = 0.40 if (x, y) in inside else 0.22
            if roll > chance:
                continue
            thing = rng.choices(
                ("rubble", "small-boulder", "bush", "boulder"),
                weights=(6, 2, 3, 1))[0]
            surface.decor.append(Decor(
                thing, x, y, dx=rng.uniform(-0.2, 0.2),
                dy=rng.uniform(-0.2, 0.2)))


def furnish_yard(site: Site) -> None:
    """A garrison's yard: a well, a drill ground, carts and stores."""
    surface = site.surface
    rng = random.Random(f"{site.id}:yard")
    busy = {(e.x, e.y) for e in surface.entities} | {
        (x + i, y + j) for x, y in site.building_doors
        for i in range(-2, 3) for j in range(-2, 3)}
    open_yard = {
        (x, y) for x, y, tile in surface.iter_world()
        if tile.terrain is Terrain.FLOOR and not tile.feature}
    edge = max(b.base_rect.x2 for b in site.buildings) + 2
    drill = {s for s in open_yard if s[0] >= edge}
    stores = open_yard - drill
    for squares, phrases in (
        (drill, ("well at centre", "training dummy in rows 4x2",
                 "target along east wall x3", "weapon rack at north wall")),
        (stores, ("cart x2", "woodpile long 2", "sack pile x3", "barrel x3",
                  "crate x3", "trough long 2", "hayrick")),
    ):
        if not squares:
            continue
        floor = Floor(squares, busy & squares)
        for words in phrases:
            try:
                surface.decor.extend(place(parse_phrase(words), floor, rng))
            except PlacingError:
                continue
