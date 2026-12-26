"""What people leave about where they live: stalls on the square, barrels
and firewood by the walls, washing in the yards, a cat at a door.

Like the rest of the scenery it draws from an rng of its own, and what
is solid of it never closes a way (``settle.py``).
"""

from __future__ import annotations

import random

from nhc.dungeon.building import Building
from nhc.dungeon.model import Decor, Level, Rect, SurfaceType
from nhc.dungeon.placing import SIDES, Floor, PlacingError, Square, covered
from nhc.dungeon.placing import parse_phrase, place
from nhc.sites._ground import beside_doors
from nhc.sites._site import Site

# By the walls of a house of each kind, and of all.
BY_THE_WALL: dict[str, tuple[str, ...]] = {
    "shop": ("crate", "barrel", "sack-pile", "cart"),
    "inn": ("barrel", "bench", "woodpile", "barrel"),
    "temple": ("bench", "urn"),
    "stable": ("hay-bale", "dung-heap", "trough", "wheelbarrow"),
    "training": ("training-dummy", "target", "bench"),
    "residential": ("woodpile", "barrel", "bench", "wheelbarrow", "cat",
                    "dog", "crate", "chicken"),
}
# In the open, a step or two from the houses.
IN_THE_YARD = ("clothesline", "chicken-coop", "kennel", "beehive",
               "chicken", "goose", "hay-bale", "woodpile")
# On the great square, whatever finds a place, by what goes on there.
ON_THE_SQUARE: dict[str, tuple[str, ...]] = {
    "market": (
        "market stall long 2 at north wall",
        "market stall long 2 at south wall",
        "market stall at east wall", "market stall at west wall",
        "cart", "crate x2", "barrel x2", "bench x2", "sack pile"),
    "cattle fair": (
        "hay bale in corners", "trough long 2 at north wall",
        "trough long 2 at south wall", "cow x2", "calf", "sheep x3",
        "pig x2", "goat", "horse", "covered wagon", "dung heap x2",
        "market stall at east wall"),
    "garden": (
        "fir in corners", "bench long 2 at north wall",
        "bench long 2 at south wall", "bench at east wall",
        "bench at west wall", "flowers x8", "berry bush x2",
        "stone figure"),
    "feast": (
        "banner in corners", "table long 3 at north wall",
        "table long 3 at south wall", "cask x2", "stool x5", "harp",
        "chalk circle", "clothesline", "campfire", "bench x2"),
    "justice": (
        "gallows", "stocks x2", "banner in corners", "bench x3",
        "chopping block", "barrel"),
    "works": (
        "carved block x3", "stacked blocks x2", "rubble x2", "logs x2",
        "wheelbarrow", "winch", "cart", "workbench", "crate x2"),
}
# How often each is met.
_DAYS = ("market",) * 4 + ("garden", "garden", "feast", "cattle fair",
                           "works", "justice")
LARGE = 90              # squares, for twice as many things
MOST_BY_A_HOUSE = 3
YARD_SHARE = 0.45       # of the houses
LAMPLIT = 7             # houses in a place with lamps in its streets
LAMPS_APART = 9
# No market in a hamlet, where there is no great square either.
_ROADS = SurfaceType.STREET


def _open(surface: Level, at: Square) -> bool:
    tile = surface.tile_at(*at)
    return tile is not None and tile.walkable and not tile.feature


def _on_the_square(surface: Level, plaza: Rect, taken: set[Square],
                 rng: random.Random) -> None:
    """What goes on about the fountain: a market more often than not."""
    squares = {(x, y) for x in range(plaza.x, plaza.x2)
               for y in range(plaza.y, plaza.y2) if _open(surface, (x, y))}
    if not squares:
        return
    middle = plaza.center
    around = {(x, y) for x, y in squares
              if max(abs(x - middle[0]), abs(y - middle[1])) <= 2}
    floor = Floor(squares, (taken & squares) | around)
    day = random.Random(f"{surface.id}:square").choice(_DAYS)
    phrases = ON_THE_SQUARE[day]
    if len(squares) >= LARGE:
        phrases += tuple(w for w in phrases if " at " not in w
                         and " in " not in w)
    for words in phrases:
        try:
            put = place(parse_phrase(words), floor, rng)
        except PlacingError:
            continue
        surface.decor.extend(put)
        taken |= {s for d in put for s in covered(d)}
    # What people let fall is for the pigeons.
    flock = random.Random(f"{surface.id}:pigeons")
    free = sorted(squares - taken)
    if free:
        x, y = flock.choice(free)
        near = [s for s in free if max(abs(s[0] - x), abs(s[1] - y)) <= 2]
        for at in flock.sample(near, min(len(near), flock.randint(3, 7))):
            taken.add(at)
            surface.decor.append(Decor(
                "pigeon", *at, size=0.85, turn=flock.uniform(0, 360)))


def _by_the_walls(surface: Level, building: Building, role: str,
                  taken: set[Square], rng: random.Random) -> None:
    inside = building.base_shape.floor_tiles(building.base_rect)
    spots = []
    for x, y in sorted(inside):
        for side, (dx, dy) in SIDES.items():
            at = (x + dx, y + dy)
            if at not in inside and at not in taken and _open(surface, at) and (
                    surface.tile_at(*at).surface_type is not _ROADS):
                spots.append((at, side))
    rng.shuffle(spots)
    things = BY_THE_WALL.get(role, BY_THE_WALL["residential"])
    left = rng.randint(0, MOST_BY_A_HOUSE)
    for at, side in spots:
        if not left:
            break
        if at in taken:
            continue
        left -= 1
        taken.add(at)
        surface.decor.append(Decor(
            rng.choice(things), *at, facing=side,
            turn=rng.uniform(-8, 8)))


def _in_the_yard(surface: Level, building: Building, taken: set[Square],
                 rng: random.Random) -> None:
    r = building.base_rect
    near = [
        (x, y) for x in range(r.x - 3, r.x2 + 3)
        for y in range(r.y - 3, r.y2 + 3)
        if (x, y) not in taken and _open(surface, (x, y))
        and surface.tile_at(x, y).surface_type is not _ROADS
        and not (r.x - 1 <= x <= r.x2 and r.y - 1 <= y <= r.y2)]
    if near and rng.random() < YARD_SHARE:
        at = rng.choice(near)
        taken.add(at)
        surface.decor.append(Decor(
            rng.choice(IN_THE_YARD), *at, facing=rng.choice(list(SIDES))))


def _street_lamps(site: Site, taken: set[Square],
                  rng: random.Random) -> None:
    """Along the kerbs of a town, never two too near each other."""
    if len(site.buildings) < LAMPLIT:
        return
    surface = site.surface

    def street(x: int, y: int) -> bool:
        tile = surface.tile_at(x, y)
        return tile is not None and tile.surface_type is _ROADS

    kerbs = [(x, y) for x, y, _ in surface.iter_world()
             if street(x, y) and (x, y) not in taken
             and _open(surface, (x, y))
             and sum(street(x + i, y + j) for i, j in SIDES.values()) == 3]
    rng.shuffle(kerbs)
    lamps: list[Square] = []
    for x, y in kerbs:
        if all(max(abs(x - i), abs(y - j)) >= LAMPS_APART
               for i, j in lamps):
            lamps.append((x, y))
            taken.add((x, y))
            surface.decor.append(Decor("street-lamp", x, y, size=0.9))


def dress_streets(site: Site, roles: dict[str, str],
                  plaza: Rect | None) -> None:
    """Fill the outside of a settlement with the things of its people."""
    surface = site.surface
    rng = random.Random(f"{site.id}:street-life")
    taken = beside_doors(site) | {(e.x, e.y) for e in surface.entities} | {
        s for d in surface.decor for s in covered(d)}
    if plaza is not None:
        _on_the_square(surface, plaza, taken, rng)
    for building in site.buildings:
        role = roles.get(building.id, "residential")
        _by_the_walls(surface, building, role, taken, rng)
        _in_the_yard(surface, building, taken, rng)
    _street_lamps(site, taken, random.Random(f"{site.id}:lamps"))
