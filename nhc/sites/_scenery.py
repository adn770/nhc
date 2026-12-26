"""Scenery for the small sites: trees, rocks and the like, as decor.

Every function draws from an rng of its own, seeded by the site's id,
so that adding scenery never moves what a caller's rng decides. What is
solid among it blocks in play, but never closes a way (``settle.py``).
"""

from __future__ import annotations

import random

from nhc.dungeon.building import Building
from nhc.dungeon.model import Decor, GroundPatch, Level, SurfaceType, Terrain
from nhc.dungeon.placing import Floor, PlacingError, parse_phrase, place
from nhc.sites._site import Enclosure, Site
from nhc.sites._wards import open_ground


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
    # The largest open ground is for the drill.
    roofs = {s for b in site.buildings
             for s in b.base_shape.floor_tiles(b.base_rect)}
    drill = open_ground({
        (x, y) for x, y in open_yard
        if not any((x + i, y + j) in roofs
                   for i in range(-1, 2) for j in range(-1, 2))})
    stores = open_yard - drill
    # Trodden ground to drill on, off the walls.
    trodden = {s for s in drill if {
        (s[0] + i, s[1] + j) for i in range(-1, 2)
        for j in range(-1, 2)} <= drill}
    if trodden:
        # No paving there.
        for at in trodden:
            tile = surface.tile_at(*at)
            tile.terrain, tile.surface_type = Terrain.GRASS, SurfaceType.NONE
        surface.patches.append(GroundPatch(
            rng.choice(("dirt", "gravel")), trodden))
    # The large ones first, with room all about them.
    for thing, size, squares in (("ballista", 1.6, drill),
                                 ("catapult", 1.8, stores)):
        roomy = sorted(s for s in squares if {
            (s[0] + i, s[1] + j) for i in range(-1, 2)
            for j in range(-1, 2)} <= squares - busy)
        if roomy:
            x, y = rng.choice(roomy)
            surface.decor.append(Decor(
                thing, x, y, size=size, facing=rng.choice(("north", "east"))))
            busy |= {(x + i, y + j) for i in range(-1, 2)
                     for j in range(-1, 2)}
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
