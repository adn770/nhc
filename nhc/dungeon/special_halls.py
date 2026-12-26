"""More special rooms (``special_rooms.py`` says what they are)."""

from __future__ import annotations

import random

from nhc.dungeon.shapes import compass
from nhc.dungeon.special_room import SpecialRoom, points


def dragon_hoard(rng: random.Random, depth: int) -> SpecialRoom:
    """The heap is there, and so is the one that slept on it."""
    turn = rng.choice((-1, 1))
    return SpecialRoom(
        (19, 15), ("rough ellipse 19x14.6 at 9.5:7.5",),
        floor="cave", wear=("scratches", "ash", "cracks"),
        inlays=(("sand", (f"rough circle 9.6 at {9.5 + turn}:7.5",)),),
        things=(f"dragon-skeleton on {9.5 + turn}:7.5 size 5",
                f"coins x9 in ring 6.6 about {9.5 + turn}:7.5",
                f"open-chest on {9.5 - 5 * turn}:4.5",
                f"strongbox on {9.5 - 5 * turn}:10.5",
                "fallen-arms x3", "skull x2", "amphora x2",
                "bones x2"),
        loot=("gold", "gold", "gold", "gem", "gem", "chest", "prize"),
        guards=3)


def round_library(rng: random.Random, depth: int) -> SpecialRoom:
    """Books all round, and round again."""
    return SpecialRoom(
        (17, 17), ("circle 17 at 8.5:8.5",),
        floor=rng.choice(("oak", "herringbone", "parquet")),
        inlays=(("mosaic", ("circle 5 at 8.5:8.5",)),),
        runs=("braid 0.4 along circle 5.2 at 8.5:8.5",
              "groove along circle 12.4 at 8.5:8.5"),
        things=("globe on 8.5:8.5 size 1.6",
                "bookshelf x30 in ring 15.4 from 6 facing in",
                "bookshelf x16 in ring 9.6 from 11 facing out",
                "armchair x2 in ring 6.4 from 90 facing in",
                "ladder on 8.5:1.5", "lectern on 8.5:12.5 facing north"),
        loot=("prize", "prize", "prize"), guards=1)


def great_scales(rng: random.Random, depth: int) -> SpecialRoom:
    """Two pans and a beam. One of them has more on it."""
    low, high = rng.choice(((3.5, 15.5), (15.5, 3.5)))
    return SpecialRoom(
        (19, 15), ("circle 7 at 3.5:11.3", "circle 7 at 15.5:11.3",
                   "tube 2 through 3.5:9 3.5:3.4 15.5:3.4 15.5:9",
                   "circle 5.6 at 9.5:2.8", "tube 2 through 9.5:4 9.5:13.6",
                   "arch 5x3.6 at 9.5:13.1"),
        floor=rng.choice(("ashlar", "hopscotch")),
        inlays=(("mosaic", ("circle 4.6 at 3.5:11.3",
                            "circle 4.6 at 15.5:11.3")),),
        runs=("chain 0.35 through 3.5:4.4 3.5:8 mirrored 9.5",
              "groove along circle 4.6 at 3.5:11.3 mirrored 9.5"),
        things=(f"coins on {low}:11", f"coins on {low - 1}:12",
                f"jar on {low + 1}:12.5", f"skull on {high}:11.5 size 1.6",
                "statue on 9.5:2.5 size 1.5"),
        loot=("prize", "gold", "gem"), guards=2)


def whirlpool(rng: random.Random, depth: int) -> SpecialRoom:
    """A way winds in, a hand above the water."""
    n = rng.choice((1, 1.5))
    return SpecialRoom(
        (17, 17), ("circle 17 at 8.5:8.5",),
        floor=rng.choice(("fieldstone", "flagstone", "setts")),
        pools=(("water", ("circle 14 at 8.5:8.5",
                          "cut circle 3.6 at 8.5:8.5",
                          f"cut spiral 1.7 15 {n} at 8.5:8.5")),),
        things=("pedestal on 8.5:8.5 size 1.3",
                "rune-stone x4 in ring 15.4 from 45"),
        loot=("prize", "gem", "gold"), guards=2)


def lotus_court(rng: random.Random, depth: int) -> SpecialRoom:
    """A pond with as many petals as the room."""
    n = rng.choice((6, 8))
    return SpecialRoom(
        (17, 17), (f"flower {n} 17 at 8.5:8.5",),
        floor=rng.choice(("opus-romano", "ashlar", "mosaic")),
        pools=(("water", (f"flower {n} 10 at 8.5:8.5",
                          "cut circle 3 at 8.5:8.5")),),
        bridges=("rect 1x5 at 8.5:11.5",),
        runs=(f"groove along flower {n} 10.8 at 8.5:8.5",),
        things=("stone-toad on 8.5:8.5 size 1.4",
                f"bench x{n} in ring 14.4 facing in",
                "lotus-flower on 5.5:8.5", "lotus-leaves on 11.5:7.5",
                "lotus-leaves on 6.5:5.5", "lotus-flower on 10.5:5.5"),
        loot=("prize", "gem"), guards=1)


def frozen_hall(rng: random.Random, depth: int) -> SpecialRoom:
    """They stand as they stood, in blocks of ice."""
    return SpecialRoom(
        (17, 13), ("rough rect 16.6x12.6 at 8.5:6.5 round 3",),
        floor=rng.choice(("old-snow", "snow")), wear=("frost", "cracks"),
        inlays=(("black-glass", ("rough ellipse 9x5 at 8.5:6.5",)),),
        runs=("fissure 0.35 curved through 5:6 7.4:7 9.4:6 12:7.2",),
        things=("ice-block x6 in ring 11 from 30", "crystal x4",
                "stone-guardian on 8.5:1.5", "bones x2",
                "small-boulder x3"),
        loot=("prize", "prize", "gem"), guards=2)


def amphitheatre(rng: random.Random, depth: int) -> SpecialRoom:
    """Rows and rows of seats, and somebody's last play."""
    return SpecialRoom(
        (19, 14), ("wedge 19 at 9.5:4.5 from 90 to 270",
                   "rect 13x4.5 at 9.5:2.3"),
        floor=rng.choice(("ashlar", "flagstone")),
        inlays=(("walnut", ("rect 9x3 at 9.5:2.4",)),
                ("mosaic", ("wedge 7 at 9.5:4.5 from 90 to 270",))),
        runs=tuple(f"groove along wedge {d} at 9.5:4.5 from 90 to 270"
                   for d in (10, 13, 16)),
        things=("bench x4 in ring 11.6 about 9.5:4.5 from 135 to 225 facing in",
                "bench x6 in ring 14.8 about 9.5:4.5 from 115 to 245 facing in",
                "throne on 9.5:1.5", "skull on 8.5:2.5",
                "fallen-arms on 10.5:3.5", "brazier on 3.5:1.5",
                "brazier on 15.5:1.5"),
        loot=("chest", "prize", "gold"), guards=2)


def great_fish(rng: random.Random, depth: int) -> SpecialRoom:
    """The rock closed over it, and it was hollow."""
    ribs = tuple(
        f"pipe 0.35 curved through {x}:{6.5 - h:.1f} {x + 0.6}:6.5 "
        f"{x}:{6.5 + h:.1f}"
        for x, h in ((5.5, 4.2), (7.5, 5), (9.5, 5), (11.5, 4.3), (13.5, 3)))
    return SpecialRoom(
        (21, 13), ("lens 17x12 at 8.7:6.5",
                   "polygon 14.6:6.5 20.6:1.6 18.8:6.5 20.6:11.4"),
        floor="scales", wear=("mold", "puddles"), runs=ribs,
        things=("idol on 3.5:5.5", "barrel x2", "wreckage", "fishing-net",
                "bones x3", "eggs"),
        loot=("chest", "gem", "gold"), guards=2)


def star_map(rng: random.Random, depth: int) -> SpecialRoom:
    """The sky is on the floor, with its stars joined by lines."""
    sky = [compass(a + rng.uniform(-14, 14), r, (7.5, 7.5))
           for a, r in zip(range(0, 360, 40),
                           (5.4, 3.2, 5.2, 3.6, 5.6, 3, 5.2, 3.8, 5))]
    cut = rng.randint(3, 5)
    return SpecialRoom(
        (15, 15), ("circle 15 at 7.5:7.5",), floor="black-glass",
        wear=("scratches",),
        inlays=(("chalk", tuple(
            f"star {rng.choice((4, 5, 6))} {rng.uniform(0.9, 1.5):.1f} 0.4 "
            f"at {x:.1f}:{y:.1f}" for x, y in sky)),),
        runs=(f"stripe 0.12 through {points(sky[:cut + 1])}",
              f"stripe 0.12 through {points(sky[cut + 1:])}",
              "braid 0.5 along circle 13.6 at 7.5:7.5"),
        things=("telescope on 7.5:7.5 size 1.5", "stool on 7.5:8.5",
                "candelabrum x4 in ring 14 from 45"),
        loot=("prize", "gem"), guards=1)


def great_bell(rng: random.Random, depth: int) -> SpecialRoom:
    """As a bell is, from the crown to the clapper."""
    return SpecialRoom(
        (15, 17), ("arch 9x11 at 7.5:6.8",
                   "polygon 3.4:9.6 11.6:9.6 14.6:13.6 0.4:13.6",
                   "circle 4.4 at 7.5:14.6"),
        floor=rng.choice(("setts", "ashlar", "flagstone")),
        runs=("braid 0.6 through 2.6:11.6 12.4:11.6",
              "groove through 3.4:8.6 11.6:8.6",
              "chain 0.35 through 7.5:2.4 7.5:12.4"),
        things=("bell on 7.5:6.5 size 2.2", "gong on 7.5:14.5 size 1.2",
                "rope on 4.5:7.5", "candelabrum on 1.5:12.5",
                "candelabrum on 13.5:12.5"),
        loot=("prize", "gold"), guards=2)


def retort(rng: random.Random, depth: int) -> SpecialRoom:
    """A flask with a long neck, that drips into another."""
    return SpecialRoom(
        (19, 15), ("circle 9 at 4.8:9.8",
                   "tube 2.6 curved through 5:7 7.4:2.6 11.4:2.4 15:6 15.4:9",
                   "circle 6.6 at 15.4:11"),
        floor=rng.choice(("ashlar", "hex-plate", "opus-reticulatum")),
        pools=(("water", ("circle 3.4 at 15.4:11.2",)),),
        runs=("pipe 0.35 curved through 5:5.4 7.4:1.8 11.6:1.5 15.9:5.4",
              "runes 0.6 along circle 6.2 at 4.8:9.8"),
        things=("cauldron on 4.5:9.5 size 1.6", "alchemy-table on 2.5:7.5",
                "jar-shelf x2", "hanging-herbs"),
        loot=("prize", "prize", "gold"), guards=1)


