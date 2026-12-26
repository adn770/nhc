"""Special rooms: the ones a floor is remembered for.

Each is a small plan of its own, in the words that authored decks use
(:mod:`nhc.dungeon.shapes`, :mod:`nhc.dungeon.placing`), so its walls
can follow any curve. ``0:0`` is the north-west corner of its frame.
A maker draws one, a little different every time; where it goes on a
floor, and which way it is turned, is up to ``generators/_special.py``.

The name of a room and what one sees on walking in are in the locales,
under ``special_room.<id>``.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass

from nhc.dungeon import special_follies as follies
from nhc.dungeon import special_halls as halls
from nhc.dungeon import special_vaults as vaults
from nhc.dungeon.shapes import compass, smooth
from nhc.dungeon.special_room import Chamber, SpecialRoom
from nhc.dungeon.special_room import points as _points

# ── The rooms ────────────────────────────────────────────────

def rotunda(rng: random.Random, depth: int) -> SpecialRoom:
    d = rng.choice((13, 15))
    c = d / 2
    core = rng.choice((5, 7)) if d == 15 else 5
    grave = rng.random() < 0.5
    return SpecialRoom(
        (d, d), (f"circle {d} at {c}:{c}",),
        floor=rng.choice(("mosaic", "opus-romano", "pinwheel")),
        things=(f"pillar x{8 if d == 13 else 10} in ring {d - 2.4:g} "
                "from 22",),
        chambers=(Chamber(
            (f"circle {core} at {c}:{c}",), (c, c + core / 2),
            floor="ashlar", shut=rng.choice(("door_closed", "door_locked")),
            things=(("sarcophagus" if grave else "statue") + " at centre "
                    "size 1.5", "candelabrum at north wall"),
            loot=("chest", "gold", "prize"), guards=int(grave)),),
        guards=2)


def star_chamber(rng: random.Random, depth: int) -> SpecialRoom:
    n = rng.choice((5, 6, 8))
    return SpecialRoom(
        (15, 15), (f"star {n} 15 8.4 at 7.5:7.5",),
        floor=rng.choice(("black-glass", "ashlar", "hopscotch")),
        inlays=(("mosaic", (f"star {n} 9.4 5.2 at 7.5:7.5",)),),
        runs=(f"groove along star {n} 9.4 5.2 at 7.5:7.5",
              "runes 0.6 along circle 4.8 at 7.5:7.5"),
        things=("magic-circle on 7.5:7.5 size 4",
                f"rune-stone x{n} in ring 9.6 facing in",
                f"candelabrum x{n} in ring 6.4 from {180 / n:g}"),
        loot=("prize",), guards=2)


def chasm_hall(rng: random.Random, depth: int) -> SpecialRoom:
    wide = rng.choice((3, 4))
    sway = rng.uniform(0.4, 1.2)
    return SpecialRoom(
        (17, 11), ("rough ellipse 18x12 at 8.5:5.5",),
        floor=rng.choice(("cave", "flagstone")),
        pools=(("chasm", (
            f"rough tube {wide + 1} curved through {8.5 - sway:.2f}:0 "
            f"8.5:3 {8.5 + sway:.2f}:6 8.5:11",)),),
        bridges=(f"rect {wide + 4}x1 at 8.5:5.5",),
        runs=("fissure 0.3 through 6:2.5 4:3.4 2.6:2.8",
              "fissure 0.3 through 11:8.5 13:7.8 14.6:8.4"),
        things=("stalagmite x3", "boulder", "bones x2"),
        loot=("chest", "gold"), guards=2)


def cistern(rng: random.Random, depth: int) -> SpecialRoom:
    w = rng.choice((13, 16))
    pillars = tuple(
        f"cut circle 1.5 at {x}:{y}"
        for x in ([3.5, 6.5, 9.5] + ([12.5] if w == 16 else []))
        for y in (3.5, 6.5))
    return SpecialRoom(
        (w, 10), (f"rect {w}x10 at {w / 2}:5 round 2.5", *pillars),
        floor="brick",
        pools=(("water", (f"rect {w - 3}x7 at {w / 2}:5 round 2",)),),
        runs=("pipe 0.4 through 0.5:2.5 0.5:7.5",
              f"pipe 0.4 through {w - 0.5}:2.5 {w - 0.5}:7.5"),
        things=("floor-grate x2", "urn x2"),
        loot=("gold", "prize"), guards=1)


def chapel_of_apses(rng: random.Random, depth: int) -> SpecialRoom:
    return SpecialRoom(
        (13, 15), ("rect 7x12 at 6.5:9", "circle 7 at 6.5:3.5",
                   "circle 5 at 2.5:6.5 mirrored 6.5",
                   "circle 5 at 2.5:11.5 mirrored 6.5"),
        floor=rng.choice(("opus-romano", "hopscotch", "flagstone")),
        inlays=(("mosaic", ("rect 3x8 at 6.5:8.5 hollow 0.5",)),),
        runs=("braid 0.5 along circle 5 at 6.5:3.5",),
        things=("altar on 6.5:2.5 size 1.6",
                "rug on 6.5:8.5 long 1 deep 6", "bell on 9.5:4.5",
                "statue on 1.5:6.5 size 1.2", "statue on 11.5:6.5 size 1.2",
                "baptismal-font on 1.5:11.5 size 1.2",
                "sarcophagus on 11.5:11.5",
                "candelabrum on 4.5:2.5", "candelabrum on 8.5:2.5",
                "bench on 4.5:8.5", "bench on 8.5:8.5",
                "bench on 4.5:10.5", "bench on 8.5:10.5"),
        loot=("gold", "prize"), guards=2)


def serpent_gallery(rng: random.Random, depth: int) -> SpecialRoom:
    line = [(2.5, 2.5), (6, 2), (8.5, 5.5), (11, 9), (14.5, 8.5)]
    path = _points(line)
    return SpecialRoom(
        (17, 11), (f"tube 4 curved through {path}",
                   "circle 5 at 14.5:8.5"),
        floor="scales",
        things=("idol on 15.5:8.5 size 1.6 facing west",
                "brazier on 14.5:6.5", "eggs x3", "bones x3", "torn-web"),
        loot=("chest", "prize"), guards=2)


def petal_crypt(rng: random.Random, depth: int) -> SpecialRoom:
    n = rng.choice((4, 6))
    ring = 9.6 if n == 4 else 10.6
    return SpecialRoom(
        (15, 15), (f"flower {n} 15 at 7.5:7.5",),
        floor=rng.choice(("mosaic", "opus-reticulatum")),
        inlays=(("black-glass", (f"flower {n} 6 at 7.5:7.5",)),),
        runs=(f"groove along flower {n} 6 at 7.5:7.5",),
        things=("obelisk on 7.5:7.5 size 1.6",
                f"sarcophagus x{n} in ring {ring} facing in", "gong",
                f"brazier x{n} in ring 4.6 from {180 / n:g}"),
        loot=("gold", "gold", "prize"), guards=2)


def fighting_pit(rng: random.Random, depth: int) -> SpecialRoom:
    walls = tuple(
        f"cut ring 9.6 8.8 at 7.5:7.5 from {a + 16} to {a + 74}"
        for a in (0, 90, 180, 270))
    return SpecialRoom(
        (15, 15), ("circle 15 at 7.5:7.5", *walls),
        floor="sand", wear=("blood", "footprints"),
        runs=("chain 0.2 through 7.5:7.5 7.5:4.4 x4 about 7.5:7.5",),
        things=("bones x3 in ring 4 from 30", "weapon-rack on 7.5:1.2",
                "bench on 1.4:7.5 facing east", "bench on 13.6:7.5 facing "
                "west", "bloodstain on 7.5:7.5 size 1.6"),
        loot=("chest", "gold"), guards=3)


def orrery(rng: random.Random, depth: int) -> SpecialRoom:
    turns = [rng.randrange(360) for _ in range(3)]
    return SpecialRoom(
        (13, 13), ("circle 13 at 6.5:6.5",),
        floor="black-glass",
        inlays=(("mosaic", ("star 8 3.4 1.6 at 6.5:6.5",)),),
        runs=tuple(f"stripe along circle {d} at 6.5:6.5"
                   for d in (4, 6.6, 9.2)),
        things=("globe on 6.5:6.5 size 1.8",
                f"orb x1 in ring 4 from {turns[0]} size 0.7",
                f"orb x1 in ring 6.6 from {turns[1]}",
                f"orb x1 in ring 9.2 from {turns[2]} size 1.3",
                "telescope on 6.5:1.5", "bookshelf on 6.5:12.4 facing north"),
        loot=("prize",), guards=1)


def gear_hall(rng: random.Random, depth: int) -> SpecialRoom:
    n = rng.choice((8, 10, 12))
    return SpecialRoom(
        (15, 15), (f"gear {n} 15 11.4 at 7.5:7.5",),
        floor=rng.choice(("tread-plate", "grating", "deck-plate")),
        runs=("pipe 0.5 curved through 3.5:5 5.5:3 9.5:3 11.5:5",
              "track along circle 7.4 at 7.5:7.5"),
        things=("gears on 7.5:7.5 size 2.6", "gears on 5.7:6.6 size 1.4",
                "gears on 9.4:8.6 size 1.4", "winch on 7.5:12.5",
                "workbench on 3.5:9.5 facing east", "bellows on 11.5:9.5",
                "fan on 9.5:12.5"),
        loot=("prize", "gold"), guards=2)


def fallen_pod(rng: random.Random, depth: int) -> SpecialRoom:
    return SpecialRoom(
        (15, 11), ("rough ellipse 15.6x11.6 at 7.5:5.5",),
        floor="cave", wear=("ash", "cracks", "scratches"),
        runs=("fissure 0.3 through 1.6:5.5 2.6:5.2 3.2:5.7",),
        things=("wreckage x4", "crack x3", "metal-plate x2", "loose-cables"),
        chambers=(Chamber(
            ("ellipse 9x5 at 7.5:5.5",), (12, 5.5), floor="hex-plate",
            walls="bulkhead", style="sliding",
            things=("console on 4.5:5.5 facing east",
                    "cryo-pod on 6.5:4.5", "open-pod on 6.5:6.5",
                    "data-bank on 8.5:4.5", "light-strip on 8.5:6.5"),
            loot=("prize", "prize", "gem"), guards=1),),
        guards=1)


def great_eye(rng: random.Random, depth: int) -> SpecialRoom:
    """Two arcs that meet in the corners of the eye."""
    lids = [(17 * i / 24, 5.5 - 5.4 * math.sin(math.pi * i / 24) ** 0.8)
            for i in range(25)]
    lids += [(x, 11 - y) for x, y in reversed(lids[1:-1])]
    ember = depth >= 5 and rng.random() < 0.5
    return SpecialRoom(
        (17, 11), (f"polygon {_points(lids)}",),
        floor=rng.choice(("opus-spicatum", "ashlar", "black-glass")),
        pools=(("lava" if ember else "water",
                ("ring 7 2.8 at 8.5:5.5",)),),
        bridges=("rect 7x1 at 8.5:5.5",) if ember else (),
        things=("idol on 8.5:5.5 size 1.4", "candelabrum on 2.5:5.5",
                "candelabrum on 14.5:5.5"),
        loot=("prize", "gem"), guards=2)


def skull_cave(rng: random.Random, depth: int) -> SpecialRoom:
    fire = depth >= 3
    # A round crown, cheekbones, and a jaw
    head = [(6.5, 0.05), (10.6, 1.2), (12.9, 5), (12, 8.4), (10, 10),
            (6.5, 10.6), (3, 10), (1, 8.4), (0.1, 5), (2.4, 1.2)]
    return SpecialRoom(
        (13, 15), (f"blob {_points(head)}",
                   "rect 6.6x7 at 6.5:11.5 round 0.6",
                   "cut polygon 6.5:7.6 7.6:9.6 5.4:9.6",
                   "cut rect 0.5x2.2 at 5.2:13.9 mirrored 6.5",
                   "cut rect 0.5x2.2 at 6.5:13.9"),
        floor="cave",
        pools=(("lava" if fire else "water",
                ("ellipse 2.9x2.6 at 3.6:6 turn -12 mirrored 6.5",)),),
        things=("throne on 6.5:1.5 size 1.4", "skull x4", "bones x4",
                "brazier on 4.5:2.5", "brazier on 8.5:2.5"),
        loot=("chest", "gold", "prize"), guards=3)


def spiral(rng: random.Random, depth: int) -> SpecialRoom:
    size = rng.choice((15, 17))
    c = size / 2
    return SpecialRoom(
        (size, size), (f"spiral {2 if size == 15 else 2.4} {size} 2 "
                       f"at {c}:{c}", f"circle 3.4 at {c}:{c}"),
        floor=rng.choice(("opus-spicatum", "setts", "flagstone")),
        things=(f"pedestal on {c}:{c} size 1.3", "cobweb x2"),
        loot=("prize", "gem"), guards=1)


def great_key(rng: random.Random, depth: int) -> SpecialRoom:
    return SpecialRoom(
        (19, 9), ("circle 9 at 4.5:4.5", "cut circle 2.6 at 4.5:4.5",
                  "rect 11x3 at 13.5:4.5", "rect 2x3 at 14:7",
                  "rect 2x3 at 18:7"),
        floor="flagstone",
        things=("strongbox on 18.5:8 facing north",
                "strongbox on 14.5:8 facing north", "coins x3",
                "statue on 11.5:3.5", "statue on 11.5:5.5"),
        loot=("gold", "gold", "prize"), guards=2)


def sunken_grove(rng: random.Random, depth: int) -> SpecialRoom:
    n = 9
    shore = [compass(360 * i / n + rng.uniform(-8, 8),
                     rng.uniform(5.2, 7.2), (7.5, 7.5)) for i in range(n)]
    pond = [(7.5 + (x - 7.5) * 0.42, 7.5 + (y - 7.5) * 0.42)
            for x, y in smooth(shore, closed=True)[::4]]
    return SpecialRoom(
        (15, 15), (f"blob {_points(shore)}",), floor="forest-floor",
        pools=(("water", (f"blob {_points(pond)}",)),),
        runs=("root 0.4 curved through 7.5:4 8.3:3.4 7.6:2.4 8.2:1.4 "
              "x3 about 7.5:7.5",),
        things=("tree x4", "fern x5", "mushroom x4", "lily-pads on 7.5:7.5",
                "fallen-tree", "flowers x3"),
        loot=("prize",), guards=1)


def forge_island(rng: random.Random, depth: int) -> SpecialRoom:
    return SpecialRoom(
        (13, 13), ("octagon 13 at 6.5:6.5",),
        floor="ashlar", wear=("ash", "cracks"),
        pools=(("lava", ("ring 9.4 5 at 6.5:6.5",)),),
        bridges=("rect 11x1 at 6.5:6.5",),
        things=("anvil on 6.5:5.5 size 1.4", "weapon-rack on 6.5:0.9",
                "armor-stand on 6.5:12.2 facing north", "bellows on 6.5:7.5"),
        loot=("arms", "arms", "gold"), guards=2)


def geode(rng: random.Random, depth: int) -> SpecialRoom:
    n = rng.choice((9, 11))
    return SpecialRoom(
        (13, 13), (f"rough star {n} 13 9.6 at 6.5:6.5",),
        floor="black-glass", wear=("cracks",),
        runs=("fissure 0.25 through 6.5:5.4 6.9:4 6.3:2.6 "
              "x3 about 6.5:6.5",),
        things=("crystal on 6.5:6.5 size 1.8",
                f"crystal x{n // 2} in ring 7.6 from {rng.randrange(40)}",
                "ore x2", "small-boulder x3"),
        loot=("gem", "gem", "gem"), guards=1)


def giant_bones(rng: random.Random, depth: int) -> SpecialRoom:
    """The ribs are thin walls that curve in from both sides."""
    ribs = tuple(
        f"cut tube 0.5 curved through {x}:0.2 {x + 0.9:g}:1.8 {x + 0.6:g}:3.4 "
        "flipped 5.5" for x in (3.5, 6.5, 9.5, 12.5))
    return SpecialRoom(
        (19, 11), ("rough ellipse 19.6x11.6 at 9.5:5.5", *ribs),
        floor="cave", wear=("cracks",),
        things=("skull on 17:5.5 size 2 facing west", "bones x4", "skull x2"),
        loot=("chest", "gold", "prize"), guards=3)


def moon_pool(rng: random.Random, depth: int) -> SpecialRoom:
    turn = rng.randrange(360)
    return SpecialRoom(
        (15, 15), ("circle 15 at 7.5:7.5",),
        floor=rng.choice(("fieldstone", "ashlar", "crazy-paving")),
        pools=(("water", (f"crescent 9.4 at 7.5:7.5 turn {turn}",)),),
        runs=("runes 0.6 along circle 11.8 at 7.5:7.5",),
        things=("monolith x5 in ring 13 facing in", "fern x3",
                "lily-pads", "bench x2"),
        loot=("prize", "gem"), guards=1)


def mushroom_ring(rng: random.Random, depth: int) -> SpecialRoom:
    n = 8
    rim = [compass(360 * i / n + rng.uniform(-9, 9),
                   rng.uniform(5, 6.4), (6.5, 6.5)) for i in range(n)]
    return SpecialRoom(
        (13, 13), (f"blob {_points(rim)}",), floor="forest-floor",
        runs=("root 0.35 curved through 6.5:6 7:5.2 6.4:4.4 6.9:3.8 "
              "x5 about 6.5:6.5",),
        things=("mushroom x9 in ring 6.4", "stump on 6.5:6.5",
                "fern x3", "mushroom x3"),
        loot=("prize",), guards=2)


def web_lair(rng: random.Random, depth: int) -> SpecialRoom:
    n = rng.choice((6, 7))
    return SpecialRoom(
        (15, 15), (f"rough star {n} 15.4 7.4 at 7.5:7.5",
                   "circle 7.6 at 7.5:7.5"),
        floor="cave",
        things=("funnel-web size 1.8", "orb-web x2 size 1.8",
                "sheet-web x2 size 1.6", "torn-web x2 size 1.5",
                "cocoon x4", "eggs on 7.5:7.5 size 1.6",
                "bones x2"),
        loot=("gold", "arms", "prize"), guards=3)


def ring_maze(rng: random.Random, depth: int) -> SpecialRoom:
    """Round walls one within the other, each open on another side."""
    gap = rng.randrange(360)
    walls = []
    for across, open_to, wide in ((12.2, gap, 22), (6.6, gap + 180, 40)):
        a = (open_to + wide) % 360
        walls.append(f"cut ring {across} {across - 0.8:g} at 8.5:8.5 "
                     f"from {a} to {a + 360 - 2 * wide}")
    return SpecialRoom(
        (17, 17), ("circle 17 at 8.5:8.5", *walls),
        floor=rng.choice(("setts", "flagstone", "hopscotch")),
        things=("pedestal on 8.5:8.5 size 1.3", "bones x2", "torch x2"),
        loot=("prize", "prize", "gem"), guards=2)


def great_hand(rng: random.Random, depth: int) -> SpecialRoom:
    fingers = ("tube 2.2 through 5.2:9 3.3:3.2", "tube 2.2 through 7:8 6.7:1.6",
               "tube 2.2 through 9:8 10:1.8", "tube 2.2 through 11:9 13.2:4",
               "tube 2.4 curved through 5:12 2.6:10.6 1.4:8.6")
    return SpecialRoom(
        (15, 17), ("circle 8.4 at 8:11", "rect 6x4 at 8:15", *fingers),
        floor=rng.choice(("flagstone", "ashlar", "fieldstone")),
        things=("idol on 8.5:11.5 size 1.4", "coins on 6.5:1.5",
                "candelabrum on 5.5:13.5", "candelabrum on 10.5:13.5"),
        loot=("gem", "gold", "prize"), guards=2)


def hourglass(rng: random.Random, depth: int) -> SpecialRoom:
    return SpecialRoom(
        (11, 17), ("polygon 0:0 11:0 7:8.5 11:17 0:17 4:8.5",),
        floor="sand", wear=("footprints",),
        things=("hourglass on 5.5:2.5 size 1.6", "statue on 1.5:1.5",
                "statue on 9.5:1.5", "statue on 1.5:15.5",
                "statue on 9.5:15.5", "urn x3"),
        loot=("chest", "prize"), guards=2)


def sealed_tomb(rng: random.Random, depth: int) -> SpecialRoom:
    n = rng.choice((3, 4, 5))
    return SpecialRoom(
        (15, 15), ("circle 15 at 7.5:7.5",),
        floor=rng.choice(("ashlar", "opus-romano", "crazy-paving")),
        runs=("runes 0.7 along circle 6.4 at 7.5:7.5",
              f"groove through 7.5:4.3 7.5:2.6 x{n} about 7.5:7.5"),
        things=(f"rune-stone x{n} in ring 11 facing in",
                f"candelabrum x{n} in ring 13 from {180 / n:g}"),
        chambers=(Chamber(
            ("circle 5 at 7.5:7.5",), (7.5, 10), floor="mosaic",
            shut="door_secret", things=("sarcophagus at centre size 1.5",),
            loot=("prize", "prize", "gem", "gold")),),
        guards=3, seal="rune-stone")


def three_idols(rng: random.Random, depth: int) -> SpecialRoom:
    """The idols see the wall that the vault is behind."""
    return SpecialRoom(
        (15, 13), ("rect 13x9 at 7.5:4.5", "circle 5 at 2.5:9.5",
                   "circle 5 at 7.5:10.5", "circle 5 at 12.5:9.5"),
        floor=rng.choice(("hopscotch", "flagstone", "pinwheel")),
        runs=("groove through 7.5:3.2 7.5:9.5",
              "groove through 7.4:3.2 2.6:8.6 mirrored 7.5"),
        things=("idol on 2.5:10.5 size 1.2 facing north",
                "idol on 7.5:11.5 size 1.2 facing north",
                "idol on 12.5:10.5 size 1.2 facing north",
                "brazier on 4.5:5.5", "brazier on 10.5:5.5"),
        chambers=(Chamber(
            ("rect 5x3 at 7.5:1.5",), (7.5, 3), floor="ashlar",
            shut="door_secret", things=("coins", "strongbox at north wall"),
            loot=("chest", "prize", "gem")),),
        guards=3, seal="idol")


def round_cells(rng: random.Random, depth: int) -> SpecialRoom:
    """Four cells back to back, in the middle of a round hall."""
    held = rng.randrange(4) if rng.random() < 0.6 else -1
    rich = rng.choice([i for i in range(4) if i != held])
    cells = []
    for i in range(4):
        x, y = compass(90 * i + 45, 2.6, (8.5, 8.5))
        cells.append(Chamber(
            (f"wedge 11 at 8.5:8.5 from {90 * i} to {90 * i + 90}",),
            compass(90 * i + 45, 5.5, (8.5, 8.5)),
            floor="flagstone", style="iron", shut="door_locked",
            things=(f"straw-bed on {x:.1f}:{y:.1f}", "bones"),
            loot=("chest", "prize") if i == rich else (),
            guards=int(i not in (held, rich) and rng.random() < 0.5),
            prisoner=i == held))
    return SpecialRoom(
        (17, 17), ("circle 17 at 8.5:8.5",),
        floor=rng.choice(("flagstone", "cobblestone", "setts")),
        things=("torch x4 in ring 16 from 45", "stocks", "bones x2"),
        chambers=tuple(cells), loot=("gold",), guards=3)


def buried_ship(rng: random.Random, depth: int) -> SpecialRoom:
    """All of one: a bridge, a hold and the engines, on their own keel."""
    hull = "ellipse 19x8 at 10.5:6.5"
    dark = {"walls": "bulkhead", "style": "sliding"}
    return SpecialRoom(
        (21, 13), ("rough ellipse 21.6x13.6 at 10.5:6.5",),
        floor="cave", wear=("ash", "cracks", "scratches"),
        things=("wreckage x5", "crack x3", "loose-cables x2", "pylon"),
        chambers=(
            Chamber((hull, "cut rect 14x9 at 14:6.5"), (5.5, 3.6),
                    floor="deck-plate", **dark,
                    things=("console on 2.5:6.5 facing east",
                            "pilot-seat on 4:6.5 facing west"),
                    loot=("gem", "prize")),
            Chamber((hull, "cut rect 7x9 at 3.5:6.5",
                     "cut rect 7x9 at 17.5:6.5"), (10.5, 10.5),
                    floor="hex-plate", **dark,
                    things=("cryo-pod on 8.5:4.5", "cryo-pod on 10.5:4.5",
                            "open-pod on 12.5:4.5", "crate", "turret",
                            "data-bank on 8.5:8.5"),
                    loot=("prize",), guards=2),
            Chamber((hull, "cut rect 14x9 at 7:6.5"), (15.5, 3.7),
                    floor="grating", **dark, shut="door_locked",
                    things=("reactor on 16.5:6.5 size 2",),
                    loot=("prize", "prize"))),
        loot=("gold",), guards=2)


def mirror_hall(rng: random.Random, depth: int) -> SpecialRoom:
    """One of the mirrors shows the door that is not to be seen."""
    n = 8
    return SpecialRoom(
        (15, 15), ("octagon 15 at 7.5:7.5",),
        floor=rng.choice(("black-glass", "hopscotch")),
        inlays=(("mosaic", ("star 8 11 6.6 at 7.5:7.5",)),),
        runs=("groove along star 8 11 6.6 at 7.5:7.5",),
        things=(f"mirror x{n} in ring 13 facing in",
                f"candelabrum x{n} in ring 9 from {180 / n:g}"),
        chambers=(Chamber(
            ("octagon 5 at 7.5:7.5",), (7.5, 5),
            floor="mosaic", shut="door_secret",
            things=("throne at centre",),
            loot=("prize", "gem", "gold")),),
        guards=2)


def tree_hall(rng: random.Random, depth: int) -> SpecialRoom:
    """Cut in the likeness of a tree: a crown, a trunk and its roots."""
    return SpecialRoom(
        (17, 19), ("circle 8 at 8.5:4.5", "circle 6.4 at 4:6.5 mirrored 8.5",
                   "rect 3x9 at 8.5:12",
                   "tube 2.2 curved through 8.5:14 6:15 3:17.5 mirrored 8.5",
                   "tube 2.2 through 8.5:14 8.5:17.8"),
        floor=rng.choice(("forest-floor", "mosaic", "fieldstone")),
        things=("tree on 8.5:4.5 size 2.4", "bush x3", "nest",
                "banner on 7.4:11.5", "banner on 9.6:11.5",
                "statue on 3.4:16.6", "statue on 13.6:16.6"),
        loot=("prize", "gold", "gem"), guards=2)


def war_hall(rng: random.Random, depth: int) -> SpecialRoom:
    """A long table under the banners of whoever lost."""
    return SpecialRoom(
        (19, 11), ("rect 15x9 at 7.5:5.5", "circle 9 at 14.5:5.5",
                   "circle 3 at 3.5:1.5 mirrored 7.5",
                   "circle 3 at 3.5:9.5 mirrored 7.5"),
        floor=rng.choice(("flagstone", "opus-spicatum", "ashlar")),
        things=("throne on 17.5:5.5 size 1.4 facing west",
                "rug on 9.5:5.5 long 5 deep 1",
                "table on 4.5:5.5 long 4", "banner x6",
                "weapon-rack on 3.5:0.7", "armor-stand on 11.5:0.7",
                "brazier on 13.5:3.5", "brazier on 13.5:7.5"),
        loot=("chest", "gold", "prize"), guards=3)


def drowned_stair(rng: random.Random, depth: int) -> SpecialRoom:
    """Rings of water, and stones across them to an island."""
    turn = rng.randrange(4) * 90
    dry = [compass(turn, r, (8.5, 8.5)) for r in (3, 6)]
    return SpecialRoom(
        (17, 17), ("circle 17 at 8.5:8.5",),
        floor=rng.choice(("mosaic", "opus-romano", "setts")),
        pools=(("water", ("ring 13.4 10.6 at 8.5:8.5",)),
               ("water", ("ring 7.4 4.6 at 8.5:8.5",))),
        bridges=tuple(
            f"rect {'1x3' if turn % 180 == 0 else '3x1'} at {x:.1f}:{y:.1f}"
            for x, y in dry),
        things=("altar on 8.5:8.5 size 1.4",
                "floor-grate x2 in ring 15.2 from 45",
                "urn x4 in ring 9 from 45"),
        loot=("prize", "gem", "gold"), guards=2)


def great_axe(rng: random.Random, depth: int) -> SpecialRoom:
    return SpecialRoom(
        (17, 13), ("rect 16x2 at 8.5:6.5",
                   "circle 12.4 at 11.5:6.5", "cut circle 7 at 11.5:-0.6",
                   "cut circle 7 at 11.5:13.6",
                   "circle 3 at 1.5:6.5"),
        floor=rng.choice(("setts", "ashlar", "flagstone")),
        runs=("braid 0.5 along circle 3.4 at 11.5:6.5",),
        things=("anvil on 11.5:6.5 size 1.4", "weapon-rack x2",
                "grindstone", "armor-stand x2", "gong on 1.5:6.5"),
        loot=("chest", "prize"), guards=2)


def operating_theatre(rng: random.Random, depth: int) -> SpecialRoom:
    """Somebody worked here, on somebody."""
    return SpecialRoom(
        (17, 13), ("rect 9x9 at 8.5:6.5 round 1.5",
                   "circle 7 at 3.5:6.5", "circle 7 at 13.5:6.5"),
        floor=rng.choice(("hex-plate", "tread-plate")),
        wear=("blood", "scratches"),
        runs=("pipe 0.4 curved through 5.5:2.6 8.5:3.4 11.5:2.6",),
        things=("surgery-table on 8.5:6.5", "growth-vat on 1.5:6.5",
                "growth-vat on 2.5:4.5", "growth-vat on 2.5:8.5",
                "fabricator on 14.5:6.5 size 1.3", "power-cells",
                "loose-cables x2", "bloodstain on 9.5:8.5"),
        loot=("prize", "prize"), guards=2)


def stone_heart(rng: random.Random, depth: int) -> SpecialRoom:
    """Veins from every side to what is in the middle."""
    return SpecialRoom(
        (15, 15), ("heart 15 at 7.5:7.5",),
        floor="scales" if depth >= 4 else "cave", wear=("cracks",),
        runs=("root 0.6 curved through 1.4:2.2 3.4:4 4.4:5.2 6.6:5.9 mirrored 7.5",
              "root 0.6 curved through 7.5:13.8 7.1:11 7.8:9.4 7.5:7.6",
              "root 0.45 curved through 1.8:7.6 3.6:7.4 4.8:7.9 6.7:7 "
              "mirrored 7.5"),
        things=("cocoon on 7.5:6.5 size 1.8", "eggs x2", "bones x3",
                "bloodstain on 7.5:8.5"),
        loot=("gem", "gem", "prize"), guards=2)


def clock_hall(rng: random.Random, depth: int) -> SpecialRoom:
    """The floor is the face of a clock, stopped at some hour."""
    hands = ((0.5, 2.8, 30 * rng.randrange(12)),
             (0.3, 4.3, 30 * rng.randrange(12)))
    return SpecialRoom(
        (15, 15), ("circle 15 at 7.5:7.5",),
        floor=rng.choice(("ashlar", "flagstone")),
        inlays=(("black-glass", (
            "rect 0.35x1.1 at 7.5:2 x12 about 7.5:7.5",
            "rect 0.7x1.4 at 7.5:2 x4 about 7.5:7.5",
            *(f"tube {wide} through 7.5:7.5 "
              + _points([compass(turn, long, (7.5, 7.5))])
              for wide, long, turn in hands))),),
        runs=("groove along ring 12.8 9.4 at 7.5:7.5",),
        things=("gears on 7.5:7.5 size 1.6", "gears x2",
                "bell on 7.5:0.9", "workbench on 7.5:14 facing north"),
        loot=("prize", "gold"), guards=2)


def sun_temple(rng: random.Random, depth: int) -> SpecialRoom:
    n = rng.choice((8, 12, 16))
    return SpecialRoom(
        (17, 17), ("circle 13 at 8.5:8.5",
                   "circle 4 at 8.5:2 x4 about 8.5:8.5"),
        floor=rng.choice(("ashlar", "setts")),
        inlays=(("opus-romano", ("circle 5 at 8.5:8.5",)),
                ("mosaic", (f"triangle {20 / n:g} at 8.5:4.3 "
                            f"x{n} about 8.5:8.5",))),
        runs=("braid 0.5 along circle 5.4 at 8.5:8.5",
              f"groove along triangle {20 / n:g} at 8.5:4.3 "
              f"x{n} about 8.5:8.5"),
        things=("altar on 8.5:8.5 size 1.6",
                "brazier x4 in ring 13.6", "statue x4 in ring 11.4 from 45"),
        loot=("prize", "gold", "gold"), guards=2)


def root_chamber(rng: random.Random, depth: int) -> SpecialRoom:
    """Something great grows above, and this is what holds it."""
    n = rng.choice((5, 6, 7))
    sway = rng.choice((-1, 1))
    return SpecialRoom(
        (15, 15), ("rough circle 15.4 at 7.5:7.5",),
        floor="dirt", wear=("moss",),
        runs=(f"root 0.9 curved through 7.5:6.8 {7.5 + sway * 0.8:g}:5 "
              f"{7.5 - sway * 0.6:g}:3 {7.5 + sway * 0.5:g}:0.8 "
              f"x{n} about 7.5:7.5",),
        things=("stump on 7.5:7.5 size 2.4", "mushroom x5", "fern x3",
                "burial-niche on 7.5:0.9"),
        loot=("prize", "gem"), guards=2)


def chained_one(rng: random.Random, depth: int) -> SpecialRoom:
    """Eight chains to a ring of runes, and what they held."""
    empty = rng.random() < 0.5
    return SpecialRoom(
        (15, 15), ("cross 15 6 at 7.5:7.5", "octagon 11.4 at 7.5:7.5"),
        floor=rng.choice(("flagstone", "ashlar", "setts")),
        wear=("scratches", "blood"),
        runs=("runes 0.8 along circle 4.6 at 7.5:7.5",
              "chain 0.35 through 7.5:5.4 7.5:0.3 x4 about 7.5:7.5",
              "chain 0.35 through 8.9:6.1 11:4 x4 about 7.5:7.5"),
        things=("shackles on 7.5:7.5 size 1.5" if empty
                else "monolith on 7.5:7.5 size 1.6",
                "pillar x4 in ring 9.8 from 45", "bones x3"),
        loot=("prize", "prize"), guards=1 if empty else 3)


def broken_seal(rng: random.Random, depth: int) -> SpecialRoom:
    """Rings of runes, and a rift right through them."""
    turn = rng.randrange(180)
    line = _points([compass(turn + a, r, (7.5, 7.5)) for a, r in (
        (0, 6.4), (9, 4), (-20, 2), (170, 1.8), (190, 4), (180, 6.4))])
    return SpecialRoom(
        (15, 15), ("circle 15 at 7.5:7.5",),
        floor=rng.choice(("ashlar", "black-glass")), wear=("cracks", "ash"),
        inlays=(("mosaic", ("circle 5 at 7.5:7.5",)),),
        runs=("runes 0.7 along circle 11 at 7.5:7.5",
              "runes 0.7 along circle 5 at 7.5:7.5",
              f"fissure 0.9 through {line}"),
        things=("candelabrum x6 in ring 13", "rubble x2", "skull x2"),
        loot=("prize", "gem"), guards=3)


def game_board(rng: random.Random, depth: int) -> SpecialRoom:
    """A game that somebody left before its end."""
    dark = rng.choice(("black-glass", "opus-reticulatum"))
    spots = rng.sample([(x, y) for x in range(8) for y in range(8)], 7)
    pieces = ("stone-guardian", "stone-figure", "statue", "obelisk", "idol", "pedestal",
              "armor-stand")
    return SpecialRoom(
        (12, 12), ("rect 12x12 at 6:6 round 1",),
        floor="ashlar",
        inlays=((dark, tuple(
            f"rect 1x1 at {2.5 + y % 2}:{2.5 + y} x4 by 2:0"
            for y in range(8))),),
        runs=("groove along rect 8x8 at 6:6", "braid 0.5 along "
              "rect 9.2x9.2 at 6:6"),
        things=tuple(f"{p} on {x + 2.5}:{y + 2.5}"
                     for p, (x, y) in zip(pieces, spots)),
        loot=("prize", "gold"), guards=2)


def weeping_shrine(rng: random.Random, depth: int) -> SpecialRoom:
    return SpecialRoom(
        (13, 19), ("drop 12.6 at 6.5:9.5", "rect 2x4 at 6.5:3"),
        floor=rng.choice(("fieldstone", "opus-romano", "ashlar")),
        inlays=(("mosaic", ("drop 7.4 at 6.5:11.2",)),),
        pools=(("water", ("drop 5 at 6.5:11.6",)),),
        runs=("groove along drop 7.4 at 6.5:11.2",),
        things=(rng.choice(("statue", "stone-figure", "stone-toad"))
                + " on 6.5:5.5 size 1.4", "lotus-flower",
                "candelabrum on 2.5:11.5", "candelabrum on 10.5:11.5",
                "urn x2"),
        loot=("prize", "gem"), guards=1)


def walking_maze(rng: random.Random, depth: int) -> SpecialRoom:
    """A labyrinth without walls, to be walked with the head bowed."""
    n = rng.choice((2, 3))
    return SpecialRoom(
        (15, 15), ("circle 11 at 7.5:7.5",
                   "circle 5 at 7.5:2.5 x4 about 7.5:7.5"),
        floor=rng.choice(("ashlar", "flagstone")),
        inlays=(("mosaic", ("circle 1.8 at 7.5:7.5",)),
                ("opus-romano", (f"spiral 0.6 9.6 {n} at 7.5:7.5",
                                 "cut circle 1.8 at 7.5:7.5"))),
        runs=(f"groove along spiral 0.6 9.6 {n} at 7.5:7.5",),
        things=("glyph on 7.5:7.5", "bench on 1.5:7.5 facing east",
                "bench on 13.5:7.5 facing west",
                "candelabrum x4 in ring 12 from 0"),
        loot=("prize",), guards=1)


@dataclass(frozen=True)
class Sort:
    """Where a kind of special room is found."""

    make: Callable[[random.Random, int], SpecialRoom]
    themes: tuple[str, ...] = ()    # any, if it does not say
    deep: int = 1                   # from this depth down
    weight: float = 1.0


SPECIAL_ROOMS: dict[str, Sort] = {
    "rotunda": Sort(rotunda),
    "star-chamber": Sort(star_chamber),
    "chasm-hall": Sort(chasm_hall, deep=2),
    "cistern": Sort(cistern, ("dungeon", "castle", "sewer", "crypt")),
    "chapel-of-apses": Sort(chapel_of_apses, ("dungeon", "crypt", "castle")),
    "serpent-gallery": Sort(serpent_gallery, deep=2),
    "petal-crypt": Sort(petal_crypt, ("dungeon", "crypt", "abyss")),
    "fighting-pit": Sort(fighting_pit, ("dungeon", "castle", "abyss")),
    "orrery": Sort(orrery, ("dungeon", "castle", "abyss")),
    "gear-hall": Sort(gear_hall, ("dungeon", "castle", "abyss", "mine")),
    "fallen-pod": Sort(fallen_pod, deep=3, weight=0.4),
    "great-eye": Sort(great_eye, deep=2),
    "skull-cave": Sort(skull_cave, deep=2),
    "spiral": Sort(spiral),
    "great-key": Sort(great_key),
    "sunken-grove": Sort(sunken_grove, ("dungeon", "castle", "crypt", "cave")),
    "forge-island": Sort(forge_island, ("dungeon", "castle", "abyss",
                                        "cave"),
                         deep=3),
    "geode": Sort(geode, ("cave", "mine", "abyss", "dungeon")),
    "giant-bones": Sort(giant_bones, ("cave", "abyss", "crypt"), deep=2),
    "moon-pool": Sort(moon_pool),
    "mushroom-ring": Sort(mushroom_ring, ("cave", "dungeon")),
    "web-lair": Sort(web_lair, ("cave", "dungeon", "crypt")),
    "ring-maze": Sort(ring_maze, ("dungeon", "crypt", "castle", "abyss")),
    "great-hand": Sort(great_hand),
    "hourglass": Sort(hourglass, ("dungeon", "crypt", "castle", "abyss")),
    "round-cells": Sort(round_cells, ("dungeon", "castle", "abyss")),
    "buried-ship": Sort(buried_ship, deep=6, weight=0.5),
    "sealed-tomb": Sort(sealed_tomb),
    "mirror-hall": Sort(mirror_hall),
    "tree-hall": Sort(tree_hall),
    "war-hall": Sort(war_hall, ("dungeon", "castle", "abyss")),
    "drowned-stair": Sort(drowned_stair, ("dungeon", "crypt", "castle",
                                          "sewer")),
    "great-axe": Sort(great_axe, ("dungeon", "castle", "mine", "cave")),
    "operating-theatre": Sort(operating_theatre, deep=5, weight=0.5),
    "stone-heart": Sort(stone_heart, deep=2),
    "clock-hall": Sort(clock_hall, ("dungeon", "castle", "abyss")),
    "sun-temple": Sort(sun_temple, ("dungeon", "crypt", "castle")),
    "root-chamber": Sort(root_chamber, ("dungeon", "cave", "crypt")),
    "chained-one": Sort(chained_one, ("dungeon", "crypt", "castle",
                                      "abyss"), deep=2),
    "broken-seal": Sort(broken_seal, deep=3),
    "game-board": Sort(game_board, ("dungeon", "castle", "abyss")),
    "weeping-shrine": Sort(weeping_shrine),
    "walking-maze": Sort(walking_maze, ("dungeon", "crypt", "castle")),
    "three-idols": Sort(three_idols, ("dungeon", "crypt", "castle",
                                      "abyss")),
    # Those of ``special_halls.py``.
    "dragon-hoard": Sort(halls.dragon_hoard, ("cave", "dungeon", "abyss"),
                         deep=5, weight=0.6),
    "round-library": Sort(halls.round_library, ("dungeon", "castle",
                                                "abyss")),
    "great-scales": Sort(halls.great_scales, ("dungeon", "crypt", "castle",
                                              "abyss")),
    "whirlpool": Sort(halls.whirlpool),
    "lotus-court": Sort(halls.lotus_court, ("dungeon", "castle", "crypt")),
    "frozen-hall": Sort(halls.frozen_hall, deep=2, weight=0.7),
    "amphitheatre": Sort(halls.amphitheatre, ("dungeon", "castle",
                                              "abyss")),
    "great-fish": Sort(halls.great_fish, ("cave", "dungeon", "crypt"),
                       weight=0.7),
    "star-map": Sort(halls.star_map),
    "great-bell": Sort(halls.great_bell, ("dungeon", "crypt", "castle")),
    "retort": Sort(halls.retort, ("dungeon", "castle", "abyss")),
    "well-of-greed": Sort(vaults.well_of_greed, deep=2),
    "burning-islands": Sort(vaults.burning_islands, ("cave", "dungeon",
                                                     "abyss", "mine"), deep=2),
    "great-squid": Sort(vaults.great_squid, ("dungeon", "abyss", "crypt")),
    "great-anchor": Sort(vaults.great_anchor),
    "bat-cave": Sort(vaults.bat_cave, ("cave", "mine", "dungeon")),
    "smugglers-den": Sort(vaults.smugglers_den, ("dungeon", "castle",
                                                 "sewer", "cave")),
    "great-moth": Sort(vaults.great_moth),
    "great-turtle": Sort(follies.great_turtle),
    "great-mask": Sort(follies.great_mask, ("dungeon", "crypt", "abyss")),
    "great-scorpion": Sort(follies.great_scorpion),
    "giants-kitchen": Sort(follies.giants_kitchen, (
        "dungeon", "castle", "cave")),
    "island-keep": Sort(follies.island_keep, (
        "dungeon", "castle", "crypt"), deep=2),
    "sand-trap": Sort(follies.sand_trap, ("cave", "dungeon", "abyss")),
    "great-lute": Sort(follies.great_lute, ("dungeon", "castle", "crypt")),
    "snowflake": Sort(follies.snowflake),
    "stone-comb": Sort(vaults.stone_comb, ("dungeon", "cave", "abyss")),
}


def kinds_for(theme: str, depth: int) -> dict[str, float]:
    """What may be found on a floor, and how readily."""
    return {name: sort.weight for name, sort in SPECIAL_ROOMS.items()
            if depth >= sort.deep and (
                not sort.themes or theme in sort.themes
                or theme not in ("dungeon", "crypt", "castle", "abyss",
                                 "cave"))}
