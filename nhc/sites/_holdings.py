"""What sets one farm apart from the next: a mill, a duck pond, an
orchard with its hives or a few rows of vines."""

from __future__ import annotations

import random
from collections.abc import Callable

from nhc.dungeon.model import (
    Decor, GroundPatch, Level, Rect, Terrain, Tile,
)
from nhc.dungeon.placing import Square
from nhc.sites._site import Site

NEAR_A_HOUSE = 2        # squares left about each building


def _squares(r: Rect, by: int = 0) -> set[Square]:
    return {(x, y) for x in range(r.x - by, r.x2 + by)
            for y in range(r.y - by, r.y2 + by)}


def mill(surface: Level, r: Rect, rng: random.Random) -> None:
    """On trodden ground, with the sacks that wait their turn."""
    x, y = r.x + r.width // 2, r.y + r.height // 2
    surface.decor.append(Decor("windmill", x, y, size=4.4))
    corners = [(r.x, r.y), (r.x2 - 1, r.y), (r.x, r.y2 - 1),
               (r.x2 - 1, r.y2 - 1)]
    rng.shuffle(corners)
    for thing, at in zip(("sack-pile", "millstone", "cart"), corners):
        if rng.random() < 0.8:
            surface.decor.append(Decor(thing, *at))


def pond(surface: Level, r: Rect, rng: random.Random) -> None:
    """Of ducks, who have reeds to hide in."""
    corners = {(r.x, r.y), (r.x2 - 1, r.y), (r.x, r.y2 - 1),
               (r.x2 - 1, r.y2 - 1)}
    water = sorted(_squares(r) - corners)
    for at in water:
        surface.set_tile(*at, Tile(terrain=Terrain.WATER))
    for at in rng.sample(water, rng.randint(2, 4)):
        surface.decor.append(Decor(
            rng.choice(("duck", "duck", "lily-pads")), *at,
            turn=rng.uniform(0, 360)))
    for at in sorted(corners):
        if rng.random() < 0.8:
            surface.decor.append(Decor("reeds", *at))


def orchard(surface: Level, r: Rect, rng: random.Random) -> None:
    for x in range(r.x, r.x2, 2):
        for y in range(r.y, r.y2 - 1, 2):
            surface.tile_at(x, y).feature = "tree"
    for x in range(r.x + 1, r.x2, 2):
        if rng.random() < 0.7:
            surface.decor.append(Decor("beehive", x, r.y2 - 1))


def vineyard(surface: Level, r: Rect, rng: random.Random) -> None:
    surface.patches.append(GroundPatch(
        "vineyard", _squares(r), upright=rng.random() < 0.3))
    surface.decor.append(Decor(
        rng.choice(("basket", "cart", "barrel")), r.x2, r.y))


Holding = tuple[Callable[[Level, Rect, random.Random], None],
                tuple[int, int]]
HOLDINGS: tuple[Holding, ...] = (
    (mill, (5, 5)), (pond, (6, 4)), (orchard, (7, 6)), (vineyard, (6, 5)))


def add_holdings(site: Site, keep_off: set[Square]) -> set[Square]:
    """Give a farm one or two of them. Returns the squares they take."""
    surface = site.surface
    rng = random.Random(f"{site.id}:holdings")
    taken = set(keep_off) | {
        s for p in surface.patches for s in p.squares}
    for b in site.buildings:
        taken |= _squares(b.base_rect, NEAR_A_HOUSE)
    ours: set[Square] = set()
    for put, (w, h) in rng.sample(HOLDINGS, rng.randint(1, 2)):
        spots = [
            spot for x in range(3, surface.width - w - 2)
            for y in range(3, surface.height - h - 2)
            if not _squares(spot := Rect(x, y, w, h), 1) & taken]
        if not spots:
            continue
        spot = rng.choice(spots)
        for at in _squares(spot, 1):
            surface.tile_at(*at).feature = None
        put(surface, spot, rng)
        ours |= _squares(spot, 1)
        taken |= ours
    return ours
