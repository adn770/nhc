"""What there is about a tower, a cottage or the house of a mage."""

from __future__ import annotations

import math
import random

from nhc.dungeon.model import Decor, GroundPatch, Level, Rect
from nhc.dungeon.placing import Square
from nhc.hexcrawl.model import Biome
from nhc.sites._ground import BIOME_GROUND, fence_round
from nhc.sites._livestock import size_of
from nhc.sites._plots import (
    Plot, burials, lay_plots, squares, strew, water,
)
from nhc.sites._site import Site

GREEN = frozenset({
    Biome.FOREST, Biome.GREENLANDS, Biome.HILLS, Biome.MARSH, None})


# ── a tower and its garrison ─────────────────────────────────

def camp(surface: Level, r: Rect, rng: random.Random) -> None:
    """Of those for whom there was no bed inside."""
    cx, cy = r.x + 2, r.y + 2
    surface.decor.append(Decor(
        rng.choice(("campfire", "cold-campfire")), cx, cy))
    surface.decor.append(Decor("tent", r.x, r.y, size=1.7))
    if rng.random() < 0.7:
        surface.decor.append(Decor("tent", r.x2 - 1, r.y, size=1.7))
    strew(surface, Rect(r.x, r.y + 2, r.width, r.height - 2), rng, (
        ("logs", 0.8), ("crate", 0.6), ("barrel", 0.5), ("cart", 0.4)))


def butts(surface: Level, r: Rect, rng: random.Random) -> None:
    """Where they shoot and strike at straw."""
    for x in range(r.x, r.x2, 2):
        surface.decor.append(Decor(
            rng.choice(("target", "target", "training-dummy")), x, r.y))
    surface.decor.append(Decor(
        "weapon-rack", r.x + 1, r.y2 - 1, long=2, dx=0.5))


def paddock(surface: Level, r: Rect, rng: random.Random) -> None:
    fence_round(surface, r, gap=rng.choice(("north", "south")))
    surface.decor.append(Decor(
        "trough", r.x + 1, r.y + 1, long=2, dx=0.5))
    for x in range(r.x + 1, r.x2 - 1, 2):
        beast = rng.choice(("horse", "horse", "grey-horse", "donkey"))
        surface.decor.append(Decor(
            beast, x, r.y + 3, size=size_of(beast),
            facing=rng.choice(("east", "west", "north"))))


def wood_yard(surface: Level, r: Rect, rng: random.Random) -> None:
    surface.decor.append(Decor("woodpile", r.x + 1, r.y))
    surface.decor.append(Decor("chopping-block", r.x + 1, r.y + 2))
    strew(surface, r, rng, (("logs", 0.8), ("stump", 0.7), ("stump", 0.5),
                            ("wheelbarrow", 0.4)))


# ── a cottage ────────────────────────────────────────────────

def kitchen_garden(surface: Level, r: Rect, rng: random.Random) -> None:
    surface.patches.append(GroundPatch(
        "vegetables", squares(r), upright=rng.random() < 0.5))
    surface.decor.append(Decor(
        "scarecrow", r.x + r.width // 2, r.y + r.height // 2))


def hens(surface: Level, r: Rect, rng: random.Random) -> None:
    fence_round(surface, r, gap=rng.choice(("north", "south")))
    surface.decor.append(Decor("chicken-coop", r.x + 1, r.y + 1, size=1.3))
    strew(surface, Rect(r.x + 1, r.y + 2, r.width - 2, r.height - 3), rng,
          (("chicken", 1.0), ("rooster", 0.6), ("chicks", 0.6)), 1.1)


def hives(surface: Level, r: Rect, rng: random.Random) -> None:
    for x in range(r.x, r.x2, 2):
        surface.decor.append(Decor("beehive", x, r.y + 1))
    strew(surface, r, rng, (("flowers", 1.0),) * 5)


def washing(surface: Level, r: Rect, rng: random.Random) -> None:
    surface.decor.append(Decor("clothesline", r.x + 1, r.y, size=1.5))
    surface.decor.append(Decor("well", r.x + 1, r.y + 2, size=0.8))
    strew(surface, r, rng, (("washbasin", 0.8), ("basket", 0.7)))


def one_grave(surface: Level, r: Rect, rng: random.Random) -> None:
    """Somebody from the house, who is not forgotten."""
    surface.decor.append(Decor("grave-mound", r.x + 1, r.y + 1))
    surface.decor.append(Decor("grave-cross", r.x + 1, r.y))
    strew(surface, r, rng, (("flowers", 0.9), ("flowers", 0.6)))


# ── a mage ───────────────────────────────────────────────────

def _ring(surface: Level, r: Rect, things: tuple[str, ...], many: int,
          size: float) -> None:
    out = min(r.width, r.height) / 2 - .5
    cx, cy = r.x + (r.width - 1) / 2, r.y + (r.height - 1) / 2
    for n in range(many):
        a = math.tau * n / many - math.pi / 2
        x, y = cx + out * math.cos(a), cy + out * math.sin(a)
        surface.decor.append(Decor(
            things[n % len(things)], round(x), round(y), size=size,
            dx=x - round(x), dy=y - round(y)))


def rune_ring(surface: Level, r: Rect, rng: random.Random) -> None:
    surface.decor.append(Decor(
        rng.choice(("magic-circle", "chalk-circle", "glyph")),
        r.x + 2, r.y + 2, size=1.9))
    _ring(surface, r, rng.choice((
        ("rune-stone",), ("crystal",), ("rune-stone", "crystal"),
        ("candelabrum",))), rng.randint(5, 7), 1.0)


def toadstools(surface: Level, r: Rect, rng: random.Random) -> None:
    surface.decor.append(Decor(
        "giant-mushroom", r.x + 2, r.y + 2, size=2.4))
    _ring(surface, r, ("mushroom",), rng.randint(7, 9), 0.8)


def stargazing(surface: Level, r: Rect, rng: random.Random) -> None:
    surface.patches.append(GroundPatch("crazy-paving", squares(r)))
    surface.decor.append(Decor("telescope", r.x + 2, r.y + 2, size=1.6))
    _ring(surface, r, ("stone-sphere",), rng.randint(4, 6), 0.7)
    strew(surface, r, rng, (("globe", 0.6), ("bench", 0.6)))


def hungry_plants(surface: Level, r: Rect, rng: random.Random) -> None:
    fence_round(surface, r, gap=rng.choice(("north", "south")))
    for x, y in ((1, 1), (3, 1), (2, 3)):
        surface.decor.append(Decor(
            "pitcher-plant", r.x + x, r.y + y, size=1.3))
    strew(surface, Rect(r.x + 1, r.y + 1, 3, 3), rng,
          (("bones", 0.7), ("fern", 0.8)))


def looking_pool(surface: Level, r: Rect, rng: random.Random) -> None:
    water(surface, r)
    surface.decor.append(Decor(
        rng.choice(("orb", "lotus-flower", "crystal")),
        r.x + 2, r.y + 2, size=1.3))


TOWER: tuple[Plot, ...] = (
    (camp, (5, 5)), (butts, (5, 4)), (paddock, (6, 5)), (burials, (5, 5)),
    (wood_yard, (4, 4)))
COTTAGE: tuple[Plot, ...] = (
    (wood_yard, (4, 4)), (washing, (4, 4)), (one_grave, (3, 3)))
GREEN_COTTAGE: tuple[Plot, ...] = (
    (kitchen_garden, (5, 4)), (hens, (5, 5)), (hives, (5, 3)))
MAGE: tuple[Plot, ...] = (
    (rune_ring, (5, 5)), (toadstools, (5, 5)), (stargazing, (5, 5)),
    (hungry_plants, (5, 5)), (looking_pool, (5, 5)))


def settle_in(site: Site, biome: Biome | None, mage: bool,
              garden: set[Square]) -> None:
    """Lay out the land of whoever lives there, but for the ``garden``."""
    rng = random.Random(f"{site.id}:surrounds")
    site.surface.metadata.ground = BIOME_GROUND.get(biome, "")
    if mage:
        lay_plots(site, MAGE, rng.randint(2, 3), rng, clear=1,
                  keep_off=garden)
    elif site.kind == "tower":
        lay_plots(site, TOWER, rng.randint(2, 4), rng, clear=1)
    else:
        lay_plots(site, COTTAGE + (
            GREEN_COTTAGE if biome in GREEN else ()), rng.randint(2, 4), rng,
            clear=1)
