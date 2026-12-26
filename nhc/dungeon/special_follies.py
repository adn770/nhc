"""Special rooms in the shape of things (``special_rooms.py``)."""

from __future__ import annotations

import math
import random

from nhc.dungeon.special_room import Chamber, SpecialRoom


def great_turtle(rng: random.Random, depth: int) -> SpecialRoom:
    """The plates of its shell are laid in the floor."""
    plates = tuple(
        f"hexagon 2.7 at {9.5 + 3.1 * math.sin(math.radians(a)):.2f}:"
        f"{9.5 - 3.1 * math.cos(math.radians(a)):.2f}"
        for a in range(30, 390, 60))
    return SpecialRoom(
        (19, 19), ("ellipse 12.6x13.4 at 9.5:9.5", "ellipse 4.2x5 at 9.5:2.5",
                   "ellipse 5.4x3 at 3:4.8 turn 40 mirrored 9.5",
                   "ellipse 5x2.8 at 3.4:14.8 turn -40 mirrored 9.5",
                   "triangle 3.4 at 9.5:17 turn 180"),
        floor=rng.choice(("fieldstone", "scales", "grass")),
        inlays=(("mosaic", ("hexagon 2.7 at 9.5:9.5", *plates)),),
        runs=("groove along ellipse 10.6x11.4 at 9.5:9.5",
              "groove along hexagon 2.7 at 9.5:9.5",
              *(f"groove along {p}" for p in plates)),
        things=("altar on 9.5:9.5", "candelabrum on 8.5:2.5",
                "candelabrum on 10.5:2.5"),
        loot=("prize", "prize", "gold"), guards=2)


def great_mask(rng: random.Random, depth: int) -> SpecialRoom:
    """One comes in by the mouth, as a rule, and the eyes are lit."""
    fire = depth >= 3
    return SpecialRoom(
        (17, 19), ("arch 15x9 at 8.5:4.6", "ellipse 15x19 at 8.5:9.3"),
        floor=rng.choice(("ashlar", "black-glass", "opus-reticulatum")),
        inlays=(("mosaic", ("triangle 3.4 at 8.5:9.2",)),),
        pools=(("lava" if fire else "water",
                ("lens 4.4x2.5 at 5:6.6 turn 10 mirrored 8.5",)),
               ("chasm", ("crescent 7.4 at 8.5:12.8 turn 270",))),
        runs=("groove curved through 2.6:4.9 4.8:3.7 7.4:4.7 mirrored 8.5",
              "groove along triangle 3.4 at 8.5:9.2",
              "runes 0.5 curved through 4:2.4 8.5:1.3 13:2.4"),
        things=("brazier on 1.8:9.5", "brazier on 15.2:9.5"),
        loot=("prize", "gem", "gold"), guards=2)


def great_scorpion(rng: random.Random, depth: int) -> SpecialRoom:
    """Whoever built it left the best of it in the sting."""
    return SpecialRoom(
        (19, 21), ("ellipse 7x9 at 9.5:11",
                   "tube 2.2 curved through 8:8 4.6:7.4 3.4:4.6 mirrored 9.5",
                   "crescent 5.4 at 3.6:3.2 turn 180 mirrored 9.5",
                   "tube 1.5 curved through 7:11 3.6:10.4 1.4:12.4 "
                   "mirrored 9.5",
                   "tube 1.5 curved through 7.4:13 4.4:13.6 2.6:16.4 "
                   "mirrored 9.5",
                   "tube 2.6 curved through 9.5:14 9.5:17.6 12.6:19.4 "
                   "16:18.4 16.6:15.6",
                   "drop 3.6 at 16.6:14.4"),
        floor=rng.choice(("sand", "scales", "dirt")), wear=("sand",),
        runs=("groove along ellipse 5x7 at 9.5:11",),
        things=("stone-figure on 9.5:8.5", "ribs", "bones x3"),
        loot=("prize", "gem", "gold"), guards=2)


def giants_kitchen(rng: random.Random, depth: int) -> SpecialRoom:
    """Everything is where it should be, and four times too large."""
    return SpecialRoom(
        (17, 13), ("rect 17x13 at 8.5:6.5 round 1",),
        floor=rng.choice(("flagstone", "setts", "crazy-paving")),
        wear=("stains", "ash"),
        things=("cauldron on 3.5:3.5 size 3.4", "round-table on 10.5:7.5 "
                "size 4.2", "stool on 14.5:7.5 size 1.9",
                "stool on 10.5:10.9 size 1.9", "cask on 15:2.4 size 2",
                "cask on 12.6:2.4 size 2", "skull on 2.5:10.5 size 1.8",
                "chopping-block on 5.5:10.5 size 1.7",
                "hanging-meat along north wall x2"),
        loot=("chest", "gold", "prize"), guards=2)


def island_keep(rng: random.Random, depth: int) -> SpecialRoom:
    """A tower in a lake, indoors, with one bridge to it."""
    return SpecialRoom(
        (19, 19), (rng.choice(("octagon 19 at 9.5:9.5",
                               "circle 19 at 9.5:9.5")),),
        floor=rng.choice(("ashlar", "setts", "flagstone")),
        pools=(("water", ("ring 14.6 8.4 at 9.5:9.5",)),),
        bridges=("rect 1x3.8 at 9.5:15.4",),
        runs=("kerb along circle 14.8 at 9.5:9.5",
              "kerb along circle 8.2 at 9.5:9.5"),
        things=("statue on 5.5:17.5 facing north",
                "statue on 13.5:17.5 facing north"),
        chambers=(Chamber(
            ("circle 5.4 at 9.5:9.5",), (9.5, 12.2), floor="mosaic",
            style="iron", shut="door_locked",
            things=("throne on 9.5:8.5", "candelabrum on 8.5:9.5",
                    "candelabrum on 10.5:9.5"),
            loot=("prize", "prize", "gem"), guards=1),),
        loot=("gold",), guards=1)


def sand_trap(rng: random.Random, depth: int) -> SpecialRoom:
    """What lives at the bottom has no need to go anywhere."""
    return SpecialRoom(
        (17, 17), ("rough circle 17 at 8.5:8.5",), floor="sand",
        wear=("ripples",),
        inlays=(("dirt", ("rough circle 7.6 at 8.5:8.5",)),),
        runs=("groove along rough circle 13.4 at 8.5:8.5",
              "groove along rough circle 10.4 at 8.5:8.5",
              "groove along rough circle 7.6 at 8.5:8.5",
              "groove along rough circle 5 at 8.5:8.5"),
        things=("spiked-pit on 8.5:8.5 size 2.8", "bones x4", "skull x2",
                "fallen-arms on 11.5:10.5", "ribs"),
        loot=("arms", "gold", "gold"), guards=2)


def great_lute(rng: random.Random, depth: int) -> SpecialRoom:
    """With the wind in the right quarter, it still plays."""
    strings = tuple(
        f"cable 0.12 through {8.5 + 0.36 * n:.2f}:2.4 "
        f"{8.5 + 0.62 * n:.2f}:18.2" for n in (-1.5, -0.5, 0.5, 1.5))
    return SpecialRoom(
        (17, 21), ("ellipse 11x9.6 at 8.5:15.8", "ellipse 8.4x7 at 8.5:9.9",
                   "rect 2.8x8 at 8.5:4.4", "rect 5.6x2.6 at 8.5:1.5"),
        floor=rng.choice(("oak", "walnut", "parquet")),
        inlays=(("black-glass", ("circle 3.8 at 8.5:13.4",)),),
        runs=("braid 0.4 along circle 3.8 at 8.5:13.4", *strings,
              "groove through 5.4:18.2 11.6:18.2"),
        things=("harp on 5.5:16.5", "chair on 11.5:16.5",
                "candelabrum on 5.5:9.5", "candelabrum on 11.5:9.5"),
        loot=("prize", "prize", "gold"), guards=2)


def snowflake(rng: random.Random, depth: int) -> SpecialRoom:
    """Six arms, and no two such rooms alike, they say."""
    long, wide = rng.uniform(4.6, 5.6), rng.uniform(5.6, 6.6)
    return SpecialRoom(
        (21, 21), ("hexagon 7.6 at 10.5:10.5",
                   "rect 2.2x10 at 10.5:5.6 x6 about 10.5:10.5",
                   f"rect {long:.1f}x1.7 at 10.5:4.4 x6 about 10.5:10.5",
                   f"rect {wide:.1f}x1.5 at 10.5:6.7 x6 about 10.5:10.5"),
        floor=rng.choice(("snow", "chalk", "old-snow")), wear=("frost",),
        inlays=(("ashlar", ("star 6 6.2 3 at 10.5:10.5",)),),
        runs=("groove along star 6 6.2 3 at 10.5:10.5",),
        things=("ice-block on 10.5:10.5 size 1.6",
                "crystal x6 in ring 5 from 30"),
        loot=("prize", "gem", "gem"), guards=2)
