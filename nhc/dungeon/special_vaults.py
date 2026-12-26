"""And more special rooms (``special_rooms.py`` says what they are)."""

from __future__ import annotations

import math
import random

from nhc.dungeon.special_room import Chamber, SpecialRoom


def well_of_greed(rng: random.Random, depth: int) -> SpecialRoom:
    """A chest in the middle of nothing, and a plank by the wall."""
    n = rng.choice((8, 10, 12))
    return SpecialRoom(
        (15, 15), (f"flower {n} 15 at 7.5:7.5",),
        floor=rng.choice(("ashlar", "opus-romano", "pinwheel")),
        pools=(("chasm", ("rough circle 5.4 at 7.5:7.5",)),),
        rocks=((7, 7),),
        runs=("runes 0.6 along circle 7.6 at 7.5:7.5",
              f"groove along flower {n} 12 at 7.5:7.5"),
        things=("plank on 3.5:4.5", "skull x2",
                "candelabrum x4 in ring 10.4 from 45"),
        loot=("gold",), guards=1)


def burning_islands(rng: random.Random, depth: int) -> SpecialRoom:
    """Three rocks in a lake of fire, for whoever has the planks."""
    return SpecialRoom(
        (19, 15), ("rough ellipse 19x14.6 at 9.5:7.5",), floor="cave",
        wear=("ash", "cracks"),
        pools=(("lava", ("rough ellipse 12.4x7.4 at 9.5:7.5",)),),
        rocks=((9, 5), (5, 8), (12, 9)),
        things=("plank on 2.5:5.5", "plank on 9.5:13.5",
                "small-boulder x3", "ribs", "bones x2"),
        loot=("gem", "gold"), guards=2)


def great_squid(rng: random.Random, depth: int) -> SpecialRoom:
    """Eight arms, and each one ends in something."""
    lean = rng.choice((-1, 1))
    cx, cy = 10.5, 10.5
    arms = []
    for n in range(8):
        at = math.radians(22.5 + 45 * n)
        bent = at + lean * 0.42
        x, y = (cx + 6 * math.sin(at), cy - 6 * math.cos(at))
        u, v = (cx + 9.4 * math.sin(bent), cy - 9.4 * math.cos(bent))
        arms.append(f"tube 2.1 curved through {cx}:{cy} "
                    f"{x:.2f}:{y:.2f} {u:.2f}:{v:.2f}")
    return SpecialRoom(
        (21, 21), ("circle 9 at 10.5:10.5", *arms),
        floor=rng.choice(("scales", "membrane", "fieldstone")),
        wear=("puddles",),
        pools=(("water", ("circle 3.6 at 10.5:10.5",)),),
        things=("magic-circle on 10.5:10.5 size 3",
                "stone-figure x4 in ring 7 from 0 facing in"),
        loot=("prize", "prize", "gem", "gold"), guards=2)


def great_anchor(rng: random.Random, depth: int) -> SpecialRoom:
    """How it came to be down here, nobody has ever said."""
    return SpecialRoom(
        (17, 19), ("ring 6 1.8 at 8.5:3", "rect 2.6x13 at 8.5:11",
                   "rect 9x2.2 at 8.5:7.1",
                   "tube 2.8 curved through 1.6:12 3.4:15.8 8.5:17.2 "
                   "13.6:15.8 15.4:12"),
        floor=rng.choice(("ribbed-plate", "flagstone", "setts")),
        runs=("chain 0.5 through 8.5:6 8.5:16.6",),
        things=("barrel on 2.5:12.5", "fishing-net on 14.5:13.5",
                "rope on 5.5:7.5", "crate on 11.5:7.5"),
        loot=("chest", "prize", "gold"), guards=2)


def bat_cave(rng: random.Random, depth: int) -> SpecialRoom:
    """They hang from the ceiling till somebody comes in with a light."""
    return SpecialRoom(
        (17, 13), ("rough ellipse 12x12 at 6.5:6.5",
                   "rough ellipse 9x7 at 12.4:7.5"),
        floor="cave", wear=("cracks", "puddles"),
        inlays=(("mud", ("rough ellipse 6x5 at 6.5:6.5",)),),
        things=("ceiling-hole on 6.5:6.5 size 2.2", "pipistrelle x7",
                "dung-heap x2", "stalagmite x5", "bones x2"),
        loot=("gem", "prize"), guards=2)


def smugglers_den(rng: random.Random, depth: int) -> SpecialRoom:
    """All that never paid any toll."""
    return SpecialRoom(
        (15, 11), ("rect 9x10.6 at 4.7:5.5", "arch 8x10.6 at 10.6:5.5 turn 90"),
        floor=rng.choice(("pine", "weathered-wood")),
        things=("trapdoor on 10.5:5.5 size 1.5", "crate x4 in corner nw",
                "barrel x3 in corner sw", "sack x2", "tankards on 6.5:5.5",
                "round-table on 6.5:5.5", "stool on 5.5:5.5",
                "stool on 7.5:5.5", "ladder on 4.5:1.5", "lantern on 8.5:2.5"),
        loot=("gold", "chest", "arms"), guards=3)


def great_moth(rng: random.Random, depth: int) -> SpecialRoom:
    """Four wings with an eye on each."""
    ring = "circle 2.4 at 4:4.6 mirrored 9.5"
    low = "circle 1.8 at 5.4:11 mirrored 9.5"
    return SpecialRoom(
        (19, 15), ("ellipse 9.6x7.4 at 5:4.6 turn 20 mirrored 9.5",
                   "ellipse 6.6x6.4 at 5.8:10.8 mirrored 9.5",
                   "ellipse 3.4x12 at 9.5:7.6"),
        floor=rng.choice(("oak", "parquet", "dirt")),
        inlays=(("mosaic", (ring, low)),),
        runs=(f"braid 0.4 along {ring}", f"groove along {low}",
              "groove along circle 4 at 4:4.6 mirrored 9.5"),
        things=("cocoon on 9.5:3.5 size 1.6", "cocoon on 9.5:11.5",
                "orb-web x2", "candelabrum on 9.5:7.5"),
        loot=("prize", "prize", "gem"), guards=2)


def stone_comb(rng: random.Random, depth: int) -> SpecialRoom:
    """Three cells about a hive, and what was laid in them."""
    full = rng.choice((0, 120, 240))
    cells = []
    for turn in (0, 120, 240):
        x, y = math.sin(math.radians(turn)), -math.cos(math.radians(turn))
        kept = turn == full
        cells.append(Chamber(
            (f"hexagon 4.9 at {8.5 + 5.6 * x:.2f}:{8.5 + 5.6 * y:.2f}",),
            (8.5 + 3 * x, 8.5 + 3 * y), floor="opus-reticulatum",
            shut="door_locked" if kept else "door_closed",
            things=("cocoon at centre" if kept else "eggs at centre",),
            loot=("prize", "gold") if kept else ()))
    return SpecialRoom(
        (17, 17), ("circle 17 at 8.5:8.5",),
        floor=rng.choice(("sand", "hopscotch", "chalk")),
        runs=("groove along hexagon 5 at 8.5:8.5",),
        things=("great-hive on 8.5:8.5 size 1.6",),
        chambers=tuple(cells), loot=("gem",), guards=2)
