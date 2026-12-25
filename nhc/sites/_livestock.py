"""The beasts of a farm: herds in the pastures, fowl about the house.

They are scenery, as furniture is, and no way is ever closed by one.
Each place draws them from an rng of its own.
"""

from __future__ import annotations

import random
from collections.abc import Iterable
from typing import Any

from nhc.dungeon.model import Decor, Level, Rect, SurfaceType, Terrain
from nhc.dungeon.placing import SIDES
from nhc.rendering.things import THINGS

Square = tuple[int, int]

# Kinds of herd: the grown ones with how common each is, one of which
# there is a single one at most, and the young.
HERDS: tuple[tuple[dict[str, int], str, str], ...] = (
    ({"sheep": 7, "black-sheep": 1}, "dog", "lamb"),
    ({"sheep": 4, "goat": 3, "black-sheep": 1}, "dog", "lamb"),
    ({"cow": 3, "brown-cow": 2}, "bull", "calf"),
    ({"brown-cow": 1}, "bull", "calf"),
    ({"goat": 1}, "donkey", ""),
    ({"pig": 1}, "", "piglets"),
    ({"horse": 3, "grey-horse": 1}, "donkey", ""),
    ({"goose": 3, "duck": 1}, "", "chicks"),
)
LARGE = frozenset({"cow", "brown-cow", "bull", "horse", "grey-horse"})
SMALL = frozenset({
    "chicken", "rooster", "chicks", "goose", "duck", "cat", "dog"})
YOUNG_SHARE = 0.25
ODD_SHARE = 0.4         # of the herds with one that is not as the rest
SQUARES_EACH = 5        # of pasture
LARGEST_HERD = 9
WAYS = ("north", "east", "south", "west")

# What may lie about a farmhouse, how likely, and how much of it.
YARD: tuple[tuple[str, float, tuple[int, int]], ...] = (
    ("chicken-coop", 0.7, (1, 1)), ("rooster", 0.8, (1, 1)),
    ("chicken", 1.0, (2, 5)), ("chicks", 0.6, (1, 1)),
    ("duck", 0.35, (2, 3)), ("goose", 0.35, (1, 3)),
    ("dog", 0.6, (1, 1)), ("cat", 0.6, (1, 1)),
    ("dung-heap", 0.6, (1, 1)), ("hay-bale", 0.6, (1, 3)),
    ("wheelbarrow", 0.5, (1, 1)), ("milk-churn", 0.5, (1, 2)),
    ("pig", 0.3, (1, 2)), ("donkey", 0.25, (1, 1)),
)
YARD_REACH = 4          # squares from a wall


def size_of(thing: str) -> float:
    """How large a beast is drawn: a hen is no sheep."""
    if thing in LARGE:
        return 1.5
    return 1.1 if thing in SMALL else 1.25


def herd(rng: random.Random, many: int) -> list[str]:
    """``many`` beasts that would graze together."""
    grown, odd, young = rng.choice(HERDS)
    kinds, weights = list(grown), list(grown.values())
    beasts = [
        young if young and i and rng.random() < YOUNG_SHARE
        else rng.choices(kinds, weights)[0]
        for i in range(many)]
    if odd and many > 2 and rng.random() < ODD_SHARE:
        beasts[-1] = odd
    return beasts


def _beast(thing: str, at: Square, rng: random.Random) -> Decor:
    return Decor(thing, *at, facing=rng.choice(WAYS), size=size_of(thing),
                 dx=rng.uniform(-0.2, 0.2), dy=rng.uniform(-0.2, 0.2))


def graze(surface: Level, field: Rect, taken: Iterable[Square] = ()) -> None:
    """Put a herd in a fenced field, off its edge."""
    rng = random.Random(f"{surface.id}:{field.x},{field.y}:herd")
    off = set(taken)
    free = {(x, y) for y in range(field.y + 1, field.y2 - 1)
            for x in range(field.x + 1, field.x2 - 1)} - off
    many = min(len(free) * 2 // 3, LARGEST_HERD,
               max(2, field.width * field.height // SQUARES_EACH))
    if many < 1:
        return
    for thing in herd(rng, many):
        if not free:
            break
        at = rng.choice(sorted(free))
        surface.decor.append(_beast(thing, at, rng))
        # A cow is longer than its square.
        free -= {at} | ({(at[0] + i, at[1] + j) for i, j in SIDES.values()}
                        if thing in LARGE else set())


def stock_yard(site: Any, keep_off: Iterable[Square] = ()) -> None:
    """Fowl, a dog, hay and dung about the buildings of a farm."""
    surface = site.surface
    rng = random.Random(f"{site.id}:barnyard")
    off = set(keep_off) | {(e.x, e.y) for e in surface.entities} | {
        s for p in surface.patches for s in p.squares}
    for d in surface.decor:
        off |= {(d.x + i, d.y + j) for i in range(-1, 2) for j in range(-1, 2)}
    walls = set().union(*(
        b.base_shape.floor_tiles(b.base_rect) for b in site.buildings))
    near = {(x + i, y + j) for x, y in walls
            for i in range(-YARD_REACH, YARD_REACH + 1)
            for j in range(-YARD_REACH, YARD_REACH + 1)}
    free = {
        (x, y) for x, y in near - walls - off
        if (tile := surface.tile_at(x, y)) is not None
        and tile.terrain is Terrain.GRASS and tile.feature is None
        and tile.surface_type in (SurfaceType.FIELD, SurfaceType.GARDEN)
        and 1 < x < surface.width - 2 and 1 < y < surface.height - 2}
    for thing, chance, (least, most) in YARD:
        if rng.random() >= chance:
            continue
        solid = THINGS[thing].solid
        # A flock keeps together.
        heart: Square | None = None
        for _ in range(rng.randint(least, most)):
            spots = sorted(s for s in free if heart is None or max(
                abs(s[0] - heart[0]), abs(s[1] - heart[1])) <= 3)
            if not spots:
                break
            at = rng.choice(spots)
            heart = heart or at
            still = thing not in SMALL and thing not in ("pig", "donkey")
            # Its front to the open, not to a wall.
            front = next((way for way, (i, j) in SIDES.items()
                          if (at[0] + i, at[1] + j) in free), "south")
            surface.decor.append(
                Decor(thing, *at, facing=front, size=1.2) if still
                else _beast(thing, at, rng))
            free -= {(at[0] + i, at[1] + j) for i in range(-1, 2)
                     for j in range(-1, 2)} if solid else {at}
