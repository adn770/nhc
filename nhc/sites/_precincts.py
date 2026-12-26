"""The grounds of a temple: an avenue to its door or columns about its
court, and in the open the places where its people pray, walk and lie.
"""

from __future__ import annotations

import math
import random

from nhc.dungeon.model import (
    Decor, GroundPatch, Level, Rect, SurfaceType,
)
from nhc.dungeon.placing import SIDES, Square
from nhc.hexcrawl.model import Biome
from nhc.sites._ground import BIOME_GROUND
from nhc.sites._parterres import quarters
from nhc.sites._plots import Plot, burials, lay_plots, squares, water
from nhc.sites._site import Site

COURT = 2               # squares of paving about the temple
AVENUE = 0.6            # else there are columns
LINED_WITH = ("statue", "obelisk", "brazier", "stone-guardian", "urn")
GREEN = frozenset({Biome.FOREST, Biome.GREENLANDS, Biome.HILLS, None})


# ── what is in the open ──────────────────────────────────────

def pool(surface: Level, r: Rect, rng: random.Random) -> None:
    """Still water, with flowers on it and somebody of stone who looks."""
    water(surface, r)
    middle = r.y + r.height // 2
    for x in range(r.x + 1, r.x2 - 1):
        if surface.metadata.ground != "snow" and rng.random() < 0.5:
            surface.decor.append(Decor(
                rng.choice(("lotus-leaves", "lotus-flower", "lily-pads")),
                x, middle + rng.choice((-1, 0, 1)),
                turn=rng.uniform(0, 360)))
    surface.decor.append(Decor(
        rng.choice(("statue", "stone-toad", "stone-figure")),
        r.x + r.width // 2, r.y - 1))


def stones(surface: Level, r: Rect, rng: random.Random) -> None:
    """A ring older than the temple, about an altar."""
    cx, cy = r.x + r.width // 2, r.y + r.height // 2
    many = rng.randint(6, 9)
    out = r.width / 2 - .5
    for n in range(many):
        a = math.tau * n / many
        x, y = cx + out * math.cos(a), cy + out * math.sin(a)
        surface.decor.append(Decor(
            "rune-stone" if n % 3 == 0 else "monolith",
            round(x), round(y), size=1.3, dx=x - round(x), dy=y - round(y)))
    surface.decor.append(Decor("altar", cx, cy))


def garden(surface: Level, r: Rect, rng: random.Random) -> None:
    quarters(surface, r, rng.choice(("urn", "statue", "washbasin")))


def orchard(surface: Level, r: Rect, rng: random.Random) -> None:
    """Trees in rows, and the hives of whoever makes the candles."""
    for x in range(r.x, r.x2, 2):
        for y in range(r.y, r.y2 - 1, 2):
            surface.tile_at(x, y).feature = "tree"
    for x in range(r.x + 1, r.x2, 2):
        surface.decor.append(Decor("beehive", x, r.y2 - 1))


PLACES: tuple[Plot, ...] = (
    (pool, (7, 4)), (burials, (7, 5)), (stones, (7, 7)))
GREEN_PLACES: tuple[Plot, ...] = ((garden, (7, 7)), (orchard, (7, 6)))


# ── the way in ───────────────────────────────────────────────

def _side_of(site: Site, door: Square) -> Square:
    """Which way one leaves by a door."""
    r = site.buildings[0].base_rect
    x, y = door
    if y < r.y or y >= r.y2:
        return SIDES["north" if y < r.y else "south"]
    if x < r.x or x >= r.x2:
        return SIDES["west" if x < r.x else "east"]
    # In a corner cut off: by the nearer side.
    cx, cy = x - r.x - r.width / 2, y - r.y - r.height / 2
    if abs(cx) > abs(cy):
        return SIDES["west" if cx < 0 else "east"]
    return SIDES["north" if cy < 0 else "south"]


def _avenue(site: Site, thing: str) -> set[Square]:
    """A paved way from the door out of the map, lined on both sides.
    Returns what it takes up."""
    surface = site.surface
    door = next(iter(site.building_doors))
    dx, dy = _side_of(site, door)
    way, (x, y) = [], door
    while 0 <= x < surface.width and 0 <= y < surface.height:
        way.append((x, y))
        x, y = x + dx, y + dy
    broad = {(x + dy * i, y + dx * i) for x, y in way for i in (-1, 0, 1)}
    beyond = {s for s in broad
              if 0 <= s[0] < surface.width and 0 <= s[1] < surface.height
              and surface.tile_at(*s).surface_type
              is not SurfaceType.FLAGSTONE
              and s not in squares(site.buildings[0].base_rect)}
    for at in beyond:
        surface.tile_at(*at).feature = None
    surface.patches.append(GroundPatch("gravel", beyond))
    for n in range(COURT + 2, len(way) - 1, 3):
        for side in (-2, 2):
            x, y = way[n][0] + dy * side, way[n][1] + dx * side
            surface.tile_at(x, y).feature = None
            surface.decor.append(Decor(thing, x, y))
    return broad | {(x + dy * i, y + dx * i) for x, y in way
                    for i in (-3, -2, 2, 3)}


def _columns(site: Site) -> None:
    """Pillars along the edge of the court, but before the door."""
    surface = site.surface
    r = site.buildings[0].base_rect
    x0, y0 = r.x - COURT, r.y - COURT
    x1, y1 = r.x2 + COURT - 1, r.y2 + COURT - 1
    clear = {(x + i, y + j) for x, y in site.building_doors
             for i in range(-2, 3) for j in range(-2, 3)}
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            if (x not in (x0, x1) and y not in (y0, y1)
                    or (x - x0) % 2 or (y - y0) % 2 or (x, y) in clear):
                continue
            tile = surface.tile_at(x, y)
            if tile.surface_type is SurfaceType.FLAGSTONE:
                surface.decor.append(Decor("pillar", x, y, size=0.8))


def lay_precinct(site: Site, biome: Biome | None) -> bool:
    """Dress the grounds of a temple. True if there is a way in already."""
    surface = site.surface
    surface.metadata.ground = BIOME_GROUND.get(biome, "")
    rng = random.Random(f"{site.id}:precinct")
    taken: set[Square] = set()
    avenue = bool(site.building_doors) and rng.random() < AVENUE
    if avenue:
        taken = _avenue(site, rng.choice(LINED_WITH))
    else:
        _columns(site)
    places = PLACES + (GREEN_PLACES if biome in GREEN else ())
    # Clear of the court and its border of flowers.
    lay_plots(site, places, rng.randint(2, 4), rng, keep_off=taken,
              clear=COURT + 2)
    return avenue
