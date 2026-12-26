"""Camps, each after those who pitched it: scenes, as in
``landmarks.py``."""

from __future__ import annotations

from collections.abc import Callable

from nhc.hexcrawl.model import Biome
from nhc.sites._scene_help import (
    fell, nearest_water, open_land, some_of,
)
from nhc.sites.places import bare_earth, ring, strewn
from nhc.sites.wild import Country, Square

Setting = Callable[[Country, Square], None]


def camp(c: Country, at: Square, tag: str) -> None:
    kinds = list(_OF_LAND.get(c.biome, _ANYWHERE))
    if _soldiers in kinds and not open_land(c, at, 9):
        kinds.remove(_soldiers)
    if c.water:
        kinds += [_fishers] * 3
    c.rng.choice(kinds)(c, at)


def _travellers(c: Country, at: Square) -> None:
    """Tents about a fire: a lone traveller's, or a whole company's."""
    x, y = at
    tents = c.rng.choice((1, 2, 2, 3, 4))
    bare_earth(c, at, 2.5 + 0.7 * tents)
    spots = [(-4, 0, "east"), (0, -4, "south"), (4, 0, "west"),
             (-3, -3, "south"), (3, -3, "south")]
    pitched: list[Square] = []
    for i, j, facing in c.rng.sample(spots, len(spots)):
        clear = all(max(abs(i - a), abs(j - b)) > 2 for a, b in pitched)
        if len(pitched) < tents and clear and c.is_free(x + i, y + j, 1):
            c.put("tent", x + i, y + j, facing=facing, size=2.6)
            pitched.append((i, j))
    for thing, i, j, how in (
            ("logs", -2, 1, {"size": 1.4}), ("stump", 2, -1, {}),
            ("stump", 1, 2, {})):
        if c.rng.random() < 0.65:
            c.put(thing, x + i, y + j, **how)
    stores = [("crate", {}), ("barrel", {}), ("sack-pile", {}),
              ("woodpile", {"long": 2}), ("cart", {"facing": "east"}),
              ("horse", {"facing": "west"})]
    for thing, how in c.rng.sample(stores, min(tents, 3)):
        near = c.rng.choice(ring(c, at, 4, 9))
        if c.is_free(*near, 1):
            c.put(thing, *near, **how)


def _seats(c: Country, at: Square) -> None:
    for x, y in c.rng.sample(ring(c, at, 2, 7), c.rng.randint(2, 4)):
        c.put(c.rng.choice(("stump", "logs")), x, y)


def _caravan(c: Country, at: Square) -> None:
    """Wagons drawn up in a ring, the beasts on the lee side."""
    bare_earth(c, at, 5.5, "dirt")
    dry = c.biome is Biome.DRYLANDS or c.biome is Biome.SANDLANDS
    beast = "camel" if dry else c.rng.choice(("horse", "donkey"))
    count = c.rng.randint(3, 5)
    for n, spot in enumerate(ring(c, at, 5, count + 1, gap=0.2)):
        if n < count and c.is_free(*spot, 1):
            side = spot[0] - at[0]
            c.put("covered-wagon", *spot, size=2.6, facing=(
                "north" if abs(side) >= abs(spot[1] - at[1]) else "east"))
            c.taken |= {(spot[0] + i, spot[1] + j)
                        for i in (-1, 0, 1) for j in (-1, 0, 1)}
    side = c.rng.choice((-1, 1))
    for i in range(c.rng.randint(2, 4)):
        c.put(beast, at[0] + side * (8 + i % 2 * 2), at[1] - 2 + 2 * (i // 2),
              jitter=0.3, size=1.5,
              facing=c.rng.choice(("east", "west", "north")))
    strewn(c, at, ("crate", "barrel", "sack-pile", "basket"), 5, 2.8)
    _seats(c, at)


def _soldiers(c: Country, at: Square) -> None:
    """Tents in rows behind stakes, and all in its place."""
    x, y = at
    c.ground("dirt", {(x + i, y + j) for i in range(-7, 8)
                      for j in range(-6, 5)})
    for j in (-4, 3):
        for i in (-5, -2, 2, 5):
            if c.is_free(x + i, y + j, 1) and c.rng.random() < 0.9:
                c.put("tent", x + i, y + j, size=2.2,
                      facing="south" if j < 0 else "north")
                c.taken |= {(x + i + a, y + j + b)
                            for a in (-1, 0, 1) for b in (-1, 0, 1)}
    for i in range(-8, 9, 2):
        for j in (-7, 6):
            if abs(i) > 1 and c.rng.random() < 0.9:
                c.put("stakes", x + i, y + j, facing="south")
    for j in range(-5, 5, 2):
        for i in (-9, 9):
            c.put("stakes", x + i, y + j, facing="east")
    c.put("banner", x, y - 3, size=1.3)
    for thing, i in zip(c.rng.sample(
            ("weapon-rack", "training-dummy", "target", "armor-stand",
             "barrel", "crate"), 4), (-6, -4, 4, 6)):
        c.put(thing, x + i, y)
    _seats(c, at)


def _shepherds(c: Country, at: Square) -> None:
    """One tent, a dog, and the fold where the flock is for the night."""
    x, y = at
    bare_earth(c, at, 2.6, "dirt")
    # The fold goes where there is most ground for it.
    side = max((1, -1), key=lambda s: sum(
        c.inside((x + 7 * s + i, y + j), 1)
        and (x + 7 * s + i, y + j) not in c.water | c.way
        for i in range(-3, 4) for j in range(-3, 4)))
    if c.is_free(x - 3 * side, y - 1, 1):
        c.put("tent", x - 3 * side, y - 1, size=2.4,
              facing="east" if side > 0 else "west")
    c.put("dog", x + side, y + 1)
    fold, reach = (x + 7 * side, y), 3
    fell(c, {(fold[0] + i, fold[1] + j) for i in range(-4, 5)
             for j in range(-4, 5)})
    for i in range(-reach, reach + 1):
        for j in (-reach, reach):
            c.put("fence", fold[0] + i, fold[1] + j, facing="south", long=1)
        # The way in is towards the fire.
        for j, there in ((-reach, i), (reach, i)):
            if abs(i) < reach and not (j == -reach * side and not there):
                c.put("fence", fold[0] + j, fold[1] + there, facing="east",
                      long=1)
    for i in range(-2, 3):
        for j in range(-2, 3):
            if c.rng.random() < 0.45:
                c.put("lamb" if c.rng.random() < 0.2 else
                      "black-sheep" if c.rng.random() < 0.15 else "sheep",
                      fold[0] + i, fold[1] + j, jitter=0.25,
                      facing=c.rng.choice(("east", "west", "south")))
    _seats(c, at)


def _hunters(c: Country, at: Square) -> None:
    """Skins on their frames, and meat out of reach of the beasts."""
    bare_earth(c, at, 4)
    spots = ring(c, at, 4, 9)
    c.rng.shuffle(spots)
    for spot in spots[:c.rng.randint(1, 2)]:
        if c.is_free(*spot, 1):
            c.put("tent", *spot, size=2.4, facing="south")
    some_of(c, at, 3, ("tanning-frame", 1.0, {"size": 1.5}),
            ("tanning-frame", 0.6, {"size": 1.5}),
            ("hanging-meat", 0.9, {}), ("chopping-block", 0.6, {}),
            ("spent-arrows", 0.5, {}), ("dog", 0.6, {}),
            ("basket", 0.5, {}))
    strewn(c, at, ("bones",), c.rng.randint(1, 4), 3.5)
    _seats(c, at)


def _fishers(c: Country, at: Square) -> None:
    """Their catch drying, and the boat drawn up."""
    bare_earth(c, at, 3.4, "sand")
    for spot in ring(c, at, 4, 7)[:3]:
        if c.is_free(*spot, 1):
            c.put("tent", *spot, size=2.4, facing="south")
            break
    some_of(c, at, 3, ("fish-rack", 1.0, {"size": 1.7}),
            ("fish-rack", 0.6, {"size": 1.7}), ("fishing-net", 0.9, {}),
            ("basket", 0.8, {}), ("cask", 0.6, {}))
    wet = nearest_water(c, at)
    beach = [s for s in ring(c, wet, 1.5, 8)
             if c.inside(s, 1) and s not in c.water]
    if beach:
        c.put("boat", *c.rng.choice(beach), size=2.4,
              facing=c.rng.choice(("north", "east")))
    _seats(c, at)


def _snow_huts(c: Country, at: Square) -> None:
    for spot in c.rng.sample(ring(c, at, 5, 7), c.rng.randint(2, 4)):
        if c.inside(spot, 2) and c.is_free(*spot, 1):
            c.put("igloo", *spot, size=2.8, facing="south")
            c.taken |= {(spot[0] + i, spot[1] + j)
                        for i in (-1, 0, 1) for j in (-1, 0, 1)}
    some_of(c, at, 3, ("fish-rack", 0.8, {"size": 1.6}),
            ("tanning-frame", 0.6, {"size": 1.4}), ("dog", 0.8, {}),
            ("dog", 0.6, {}), ("sack", 0.5, {}))
    _seats(c, at)


_ANYWHERE: tuple[Setting, ...] = (
    _travellers, _travellers, _caravan, _soldiers, _shepherds, _hunters)
_OF_LAND: dict[Biome, tuple[Setting, ...]] = {
    Biome.FOREST: (_travellers, _soldiers, _hunters, _hunters),
    Biome.MOUNTAIN: (_travellers, _shepherds, _hunters),
    Biome.SANDLANDS: (_travellers, _caravan, _caravan, _soldiers),
    Biome.DRYLANDS: (_travellers, _caravan, _caravan, _soldiers),
    Biome.DEADLANDS: (_travellers, _caravan, _soldiers),
    Biome.ICELANDS: (_travellers, _hunters, _snow_huts, _snow_huts),
    Biome.MARSH: (_travellers, _hunters),
    Biome.SWAMP: (_travellers, _hunters),
}
