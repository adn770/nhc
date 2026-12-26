"""Furniture for rooms, by what the room is.

The phrases are those of :mod:`nhc.dungeon.placing`, the ones an
authored place uses. Random floors call :func:`furnish_level` after
everything else is placed; an authored room asks for a dressing by
name. Furniture is decor, solid once its level comes into play (see
``settle.py``), and it draws from an rng of its own, so a seed still gives the same
floor.
"""

from __future__ import annotations

import random
from dataclasses import replace

from shapely.geometry import box
from shapely.ops import unary_union

from nhc.dungeon.generators.cellular import CaveShape
from nhc.dungeon.inlays import parse_inlay, parse_runs
from nhc.dungeon.model import Decor, Level, Room, SurfaceType, Terrain
from nhc.dungeon.placing import (
    OPPOSITE, SIDES, Floor, Phrase, PlacingError, Square, covered,
    parse_phrase, place, spread,
)
from nhc.dungeon.scenes import (
    SCENE_SHARE, SCENES, SCENES_OF, dress_passages,
)
from nhc.dungeon.tableware import lay_tables
from nhc.rendering.surfaces import usual_wear
from nhc.rendering.things import THINGS

FURNISHINGS: dict[str, tuple[str, ...]] = {
    # The special rooms of random floors
    "treasury": ("rug at centre long 3 deep 2", "strongbox at north wall",
                 "coins x2", "pedestal in corners"),
    "armory": ("weapon rack along north wall x3",
               "armor stand along south wall x2", "anvil",
               "training dummy"),
    "library": ("bookshelf along north wall", "bookshelf along west wall",
                "bookshelf along east wall", "table at centre long 2",
                "lectern", "chair x2"),
    "crypt": ("sarcophagus in rows 3x2", "burial niche along north wall",
              "brazier in corners", "bones x2"),
    "shrine": ("altar at north wall size 1.6", "brazier in corners"),
    "garden": ("flowers x8", "bush x6", "tree x2", "bench x2"),
    "shop": ("counter at centre long 3", "jar shelf at north wall long 2",
             "crate x3 in corner nw", "barrel x3 in corner ne",
             "sack pile in corner sw"),
    "temple": ("altar at north wall size 2", "rug at centre deep 3",
               "bench in rows 2x3 long 2", "brazier in corners"),
    "zoo": ("cage in corners",),
    "nest": ("nest at centre size 1.6", "eggs x2", "bones x4"),
    "lair": ("bones x3", "skull x2", "campfire at centre"),
    # Rooms an author may want
    "barracks": ("bed along west wall", "bed along east wall",
                 "chest along south wall x2", "table at centre long 2",
                 "stool x2"),
    "bedroom": ("double bed at north wall size 1.6", "chest at east wall",
                "rug at centre long 2", "wardrobe at west wall",
                "washbasin in corner ne", "tapestry at south wall long 2"),
    "cellar": ("cask along west wall", "crate x4 in corner ne",
               "wine rack at south wall long 3", "sack pile"),
    "forge": ("hearth at north wall size 1.6", "anvil at centre size 1.4",
              "barrel in corner sw", "weapon rack at east wall", "bellows",
              "grindstone"),
    "hall": ("rug at centre long 2 deep 4", "pillar in rows 2x3",
             "banner along north wall x2", "tapestry at west wall long 3",
             "tapestry at east wall long 3"),
    "kitchen": ("hearth at north wall size 1.6", "table at centre long 2",
                "oven at east wall size 1.4", "barrel x2 in corner sw",
                "sack x2 in corner se", "basket", "cauldron",
                "pot-shelf at west wall long 2",
                "hanging-meat at south wall long 2", "sink at west wall"),
    "prison": ("cage in corners", "shackles along north wall x3",
               "straw bed", "bones x2"),
    "study": ("desk at centre size 1.3", "chair", "globe",
              "bookshelf along north wall", "chest at west wall",
              "tapestry at east wall long 2"),
    "cottage": ("hearth at north wall size 1.4", "bed at west wall",
                "table at centre", "stool x2", "basket", "chest at east wall"),
    "ruin": ("rubble x6", "cobweb in corner nw", "bones x2", "puddle",
             "wreckage"),
    "stable": ("trough along north wall x2", "hayrick in corner se",
               "sack x2", "lantern", "straw bed x2", "hay bale x2",
               "horse", "donkey", "milk churn", "cat",
               "mouse size 0.7"),
    "training": ("training dummy in rows 3x1", "target along north wall x2",
                 "weapon rack at west wall", "bench at south wall long 2"),
    "tavern": ("round table in rows 3x2 size 1.3", "hearth at north wall",
               "barrel x3 in corner ne", "stool x8",
               "counter at east wall long 3"),
    "throne-room": ("throne at north wall size 2", "rug at centre deep 4",
                    "pillar in rows 2x4", "banner along north wall x4",
                    "tapestry at west wall long 4",
                    "tapestry at east wall long 4"),
    "bathhouse": ("bathtub in rows 3x1 size 1.2", "washbasin at north wall",
                  "screen at south wall long 2",
                  "curtain at west wall long 3"),
    "chapel": ("dais at north wall long 3 deep 2",
               "altar at north wall size 1.4", "baptismal font in corner sw",
               "bench in rows 2x2 long 2", "tapestry at west wall long 2",
               "tapestry at east wall long 2"),
    "granary": ("sack pile along north wall", "sack x6", "basket x2",
                "millstone at centre size 1.6", "mouse x2 size 0.7"),
    "guardroom": ("table at centre", "stool x3", "weapon rack at north wall",
                  "straw bed along west wall x2", "brazier in corner se"),
    "laboratory": ("alchemy table at centre long 2",
                   "jar shelf along north wall", "cauldron",
                   "bookshelf at west wall", "orb", "cage in corner se",
                   "hanging-herbs at east wall long 2"),
    "mine": ("rails at centre long 4", "mine cart", "ore along north wall x3",
             "timber prop x2", "lantern x2"),
    "torture-chamber": ("torture rack at centre size 1.4", "stocks",
                        "iron maiden at north wall size 1.3",
                        "shackles along west wall x3", "brazier",
                        "bloodstain x2"),
    "workshop": ("workbench at north wall long 3", "loom", "woodpile",
                 "grindstone", "crate x2 in corner sw",
                 "tool-rack at east wall long 2"),
    "bakery": ("oven at north wall size 1.8", "dough-table at centre size 1.3",
               "bread-rack along east wall x2", "sack x3 in corner sw",
               "basket", "woodpile", "sink at west wall"),
    "butchery": ("hanging-meat along north wall x3",
                 "chopping-block at centre size 1.3", "counter",
                 "barrel x2 in corner se", "bloodstain", "sink at west wall",
                 "tool-rack at east wall"),
    "pottery": ("pottery-kiln at north wall size 1.8",
                "potters-wheel at centre size 1.2", "stool",
                "jar-shelf along east wall x2", "amphora x3 in corner sw",
                "jar x3 in corner se", "woodpile"),
    "tannery": ("tanning-frame in rows 2x1 size 1.4",
                "dye-vat x2 in corner nw", "tool-rack at east wall long 2",
                "barrel in corner sw", "basket"),
    "weaving": ("loom at centre size 1.5", "spinning-wheel", "stool",
                "cloth-shelf along north wall x2", "dye-vat in corner se",
                "basket x2 in corner sw"),
    "fountain-room": ("fountain at centre", "statue in corners",
                      "bench at south wall long 2"),
    "storeroom": ("crate x5 in corner nw", "barrel x3 in corner se",
                  "urn x2", "cobweb in corner ne"),
    "camp": ("campfire at centre", "straw bed x3", "sack", "logs"),
}

# What a large room of a kind has besides, or in place of what it says
# of the same thing in the same kind of place.
MORE: dict[str, tuple[str, ...]] = {
    "library": ("bookshelf in rows 2x2 long 3", "armchair x2"),
    "hall": ("brazier in corners", "bench at south wall long 4"),
    "chapel": ("bench in rows 2x5 long 2", "candelabrum in corners"),
    "temple": ("statue along north wall x2", "bench in rows 2x5 long 2"),
    "throne-room": ("brazier in corners", "statue at south wall x2"),
    "granary": ("barrel x4 in corner sw", "crate x3 in corner se",
                "sack x4"),
    "bathhouse": ("amphora x3 in corner nw", "bench at east wall long 3",
                  "brazier in corners"),
    "stable": ("hay bale x3 in corner sw", "trough along east wall x2",
               "horse"),
    "barracks": ("weapon rack at north wall", "chest along south wall x4",
                 "armor stand in corners"),
    "kitchen": ("workbench at south wall long 3", "crate x3 in corner nw",
                "basket x2"),
    "cellar": ("barrel x5 in corner se", "cask along east wall"),
    "storeroom": ("crate x5 in corner sw", "barrel x3 in corner ne",
                  "sack x4"),
    "study": ("bookshelf along east wall", "armchair x2", "rug at centre "
              "long 4 deep 3"),
    "tavern": ("round table in rows 4x3 size 1.3", "stool x10",
               "barrel x3 in corner se"),
    "guardroom": ("table in rows 2x1", "stool x4", "chest at east wall"),
    "workshop": ("workbench at south wall long 3", "crate x3 in corner se",
                 "stool x2"),
    "bakery": ("bread-rack along south wall x3", "dough-table in rows 2x1",
               "sack x4 in corner nw"),
    "butchery": ("chopping-block in rows 2x1", "barrel x3 in corner sw"),
    "pottery": ("potters-wheel in rows 2x1", "stool x2",
                "jar-shelf along west wall x3"),
    "tannery": ("tanning-frame in rows 3x2", "dye-vat x2 in corner se"),
    "weaving": ("loom in rows 2x1 size 1.5", "stool x2",
                "cloth-shelf along east wall x3"),
    "laboratory": ("bookshelf along east wall x4", "table in rows 2x1",
                   "amphora x3 in corner sw", "stool x2"),
    "armory": ("weapon rack along east wall x3", "crate x3 in corner sw",
               "workbench at west wall long 2"),
    "treasury": ("chest along south wall x3", "coins x3",
                 "amphora x3 in corner nw"),
}
LARGE = 90              # squares

SEATS = frozenset({"chair", "stool", "armchair"})
TABLES = frozenset({"table", "round-table", "desk", "counter", "workbench",
                    "alchemy-table", "loom", "potters-wheel"})
# Goods are put down by a wall, one next to another.
GOODS = frozenset({
    "sack", "sack-pile", "barrel", "crate", "basket", "hay-bale", "urn",
    "amphora", "logs", "woodpile", "straw-bed", "cauldron", "milk-churn"})
# Two steps off a fire, and which way one looks from there to see it.
ROUND_A_FIRE: dict[str, Square] = {
    way: SIDES[OPPOSITE[way]] for way in SIDES}
RUGS = frozenset({"rug", "round-rug"})

# The tapestries of a room are of one cloth.
TAPESTRIES = ("tapestry", "blue-tapestry", "green-tapestry",
              "gold-tapestry")

# What the rooms with nothing special about them may have been, by the
# theme of the floor.
COMMON_ROOMS: dict[str, tuple[str, ...]] = {
    "dungeon": ("guardroom", "barracks", "cellar", "kitchen", "prison",
                "torture-chamber", "study", "workshop", "hall", "ruin",
                "laboratory", "storeroom", "camp", "fountain-room"),
    "crypt": ("chapel", "crypt", "hall", "ruin", "fountain-room", "camp"),
    "cave": ("mine", "camp", "ruin", "lair", "storeroom"),
    "castle": ("guardroom", "barracks", "kitchen", "bedroom", "forge",
               "hall", "study", "training", "chapel", "storeroom",
               "bathhouse", "fountain-room", "granary"),
}
# What is underfoot in a room of each kind; the rest is bare rock.
# Nothing so dark that the furniture is lost on it.
PAVED: dict[str, tuple[str, ...]] = {
    "treasury": ("ashlar", "mosaic"), "armory": ("setts", "flagstone"),
    "library": ("oak", "herringbone", "parquet"), "crypt": ("ashlar", "opus-reticulatum"),
    "shrine": ("hopscotch", "opus-romano"), "garden": ("dirt", "forest-floor"),
    "shop": ("pine", "oak"), "temple": ("mosaic", "opus-romano"),
    "nest": ("dirt",), "lair": ("dirt",), "zoo": ("cobblestone", "sand"),
    "barracks": ("pine", "flagstone"), "bedroom": ("oak", "herringbone"),
    "cellar": ("cobblestone", "dirt"), "forge": ("brick", "setts"),
    "hall": ("pinwheel", "hopscotch", "flagstone"),
    "kitchen": ("brick", "opus-spicatum"), "prison": ("flagstone",),
    "study": ("parquet", "herringbone"), "ruin": ("crazy-paving",),
    "training": ("sand",), "bathhouse": ("mosaic", "opus-reticulatum"),
    "chapel": ("opus-romano", "hopscotch"), "granary": ("pine",),
    "guardroom": ("flagstone", "setts"), "laboratory": ("brick", "ashlar"),
    "mine": ("gravel", "dirt"), "torture-chamber": ("cobblestone",),
    "workshop": ("pine", "brick"), "bakery": ("brick", "flagstone"),
    "butchery": ("flagstone", "setts"), "pottery": ("brick", "cobblestone"),
    "tannery": ("cobblestone", "dirt"), "weaving": ("pine", "oak"),
    "fountain-room": ("mosaic", "opus-spicatum"),
    "storeroom": ("pine", "flagstone"),
}
# Whoever dug a floor paved some rooms of no kind, all in one manner.
HOUSE_STYLES: dict[str, tuple[str, ...]] = {
    "dungeon": ("flagstone", "cobblestone", "brick", "setts"),
    "crypt": ("ashlar", "crazy-paving", "opus-romano"),
    "castle": ("flagstone", "opus-spicatum", "pinwheel", "setts"),
    "abyss": ("black-glass", "crazy-paving"),
}
# Patterns laid into a floor, and the lines about them: ``d`` is as wide
# as the room allows, ``m`` and ``s`` less, ``w`` and ``h`` go with it.
PATTERNS: dict[str, tuple[str, tuple[str, ...]]] = {
    "disc": ("circle {d:.2f} {at}", ("groove along circle {d:.2f} {at}",)),
    "star": ("star 8 {d:.2f} {m:.2f} {at}",
             ("groove along star 8 {d:.2f} {m:.2f} {at}",)),
    "flower": ("flower 6 {d:.2f} {at}",
               ("groove along flower 6 {d:.2f} {at}",)),
    "cross": ("cross {d:.2f} {s:.2f} {at}",
              ("groove along cross {d:.2f} {s:.2f} {at}",)),
    "runes": ("circle {m:.2f} {at}", ("runes 0.6 along circle {m:.2f} {at}",)),
    "braid": ("circle {m:.2f} {at}", ("braid 0.5 along circle {m:.2f} {at}",)),
    "frame": ("rect {w}x{h} {at} hollow 0.5",
              ("groove along rect {w}x{h} {at} hollow 0.5",)),
}
MEDALLIONS: dict[str, tuple[str, ...]] = {
    "temple": ("star", "disc", "cross", "frame"),
    "shrine": ("star", "flower", "runes", "disc"),
    "chapel": ("cross", "flower", "frame"),
    "crypt": ("frame",),
    "treasury": ("frame",), "hall": ("frame",),     # (about a rug)
    "bathhouse": ("frame", "flower", "disc"),
    "fountain-room": ("star", "flower", "braid"),
    "armory": ("frame", "braid"),
}
# What the use of a room leaves on its floor, and what time does to
# those that are nothing in particular (``WEAR`` of rendering/surfaces.py).
WORN: dict[str, tuple[str, ...]] = {
    "armory": ("footprints", "stains"), "barracks": ("footprints", "stains"),
    "bathhouse": ("puddles", "footprints"), "camp": ("ash", "footprints"),
    "cellar": ("mold", "puddles", "stains"), "chapel": ("inscriptions",),
    "crypt": ("mold", "inscriptions"), "forge": ("ash", "footprints"),
    "fountain-room": ("puddles", "moss"), "garden": ("leaves", "pollen"),
    "granary": ("footprints", "mold"), "guardroom": ("footprints", "stains"),
    "hall": ("footprints", "stains"), "kitchen": ("stains", "ash"),
    "laboratory": ("stains", "ash"), "lair": ("blood", "footprints"),
    "mine": ("footprints", "puddles"), "nest": ("moss", "mold"),
    "prison": ("inscriptions", "stains", "mold"),
    "ruin": ("moss", "leaves", "sand"), "shrine": ("inscriptions", "moss"),
    "storeroom": ("footprints", "sand"),
    "temple": ("inscriptions", "footprints"),
    "torture-chamber": ("blood", "stains"),
    "training": ("footprints", "blood"), "workshop": ("stains", "footprints"),
    "zoo": ("footprints", "stains"),
}
AGED: dict[str, tuple[str, ...]] = {
    "dungeon": ("moss", "puddles", "stains", "footprints", "inscriptions"),
    "crypt": ("mold", "inscriptions", "sand", "footprints", "stains"),
    "cave": ("moss", "puddles", "sand", "footprints"),
    "castle": ("footprints", "stains", "ash", "leaves"),
    "abyss": ("ash", "blood", "inscriptions", "footprints"),
}
WORN_SHARE = 0.55       # of the rooms of a kind that has its own wear
AGED_SHARE = 0.3        # of the rest

INLAID = ("mosaic", "opus-romano", "ashlar", "opus-reticulatum",
          "pinwheel")
INLAID_SHARE = 0.6      # of those rooms, where they are paved
LEAST_MEDALLION = 3     # squares across
PAVED_SHARE = 0.75      # of the rooms of a kind that has a floor
HOUSE_SHARE = 0.25      # of those of no kind
COMMON_SHARE = 0.4      # of those rooms that are not bare
LEVER_SHARE = 0.6       # of the floors with a secret door
PLATE_SHARE = 0.4       # of them that are trodden on, not pulled


def reserved_squares(level: Level, room: Room) -> set[Square]:
    """Squares furniture keeps off: ways in, stairs, water, what is there."""
    squares = room.floor_tiles()
    taken: set[Square] = {
        (e.x, e.y) for e in level.entities} | {
        s for d in level.decor if not THINGS[d.thing].flat
        for s in covered(d)}
    for x, y in squares:
        tile = level.tile_at(x, y)
        if tile is None or tile.feature or tile.terrain is not Terrain.FLOOR:
            taken.add((x, y))
        for dx, dy in SIDES.values():
            near = level.tile_at(x + dx, y + dy)
            if (x + dx, y + dy) in squares or near is None:
                continue
            way_in = (near.surface_type is SurfaceType.CORRIDOR
                      or "door" in (near.feature or ""))
            if way_in:
                taken.add((x, y))
    return taken


def _to_fit(phrase: Phrase, floor: Floor) -> Phrase:
    """In a room of an even width what stands in its middle is even too,
    and odd in an odd one: else it would be half a square to one side."""
    def match(length: int, across: int) -> int:
        if length % 2 == across % 2:
            return length
        return length + 1 if length + 3 <= across else max(1, length - 1)

    wide, high = floor.x1 - floor.x0 + 1, floor.y1 - floor.y0 + 1
    if (phrase.count or 1) > 1 or phrase.along or phrase.facing or (
            phrase.long == phrase.deep == 1
            or THINGS[phrase.thing].span > 1
            or phrase.thing in TAPESTRIES + ("curtain",)):
        return phrase
    if phrase.where == "centre":
        deep = match(phrase.deep, high) if phrase.thing in RUGS else (
            phrase.deep)
        return replace(phrase, long=match(phrase.long, wide), deep=deep)
    if phrase.where == "wall":
        side = wide if phrase.arg in ("north", "south") else high
        return replace(phrase, long=match(phrase.long, side))
    return phrase


def _seats(phrase: Phrase, floor: Floor, added: list[Decor],
           rng: random.Random) -> list[Decor]:
    """Seats at the tables, one at each in turn, with their front to it."""
    ways = []
    for table in added:
        if table.thing not in TABLES:
            continue
        about = [
            ((x - i, y - j), side) for x, y in sorted(covered(table))
            for side, (i, j) in SIDES.items() if floor.free((x - i, y - j))]
        ways.append(rng.sample(about, len(about)))
    out: list[Decor] = []
    while len(out) < (phrase.count or 1) and any(ways):
        for about in ways:
            while about:
                at, side = about.pop()
                if floor.free(at):
                    floor.reserved.add(at)
                    out.append(Decor(phrase.thing, *at, facing=side,
                                     size=phrase.size))
                    break
            if len(out) == (phrase.count or 1):
                break
    return out


def _goods(phrase: Phrase, floor: Floor, added: list[Decor],
           rng: random.Random) -> list[Decor]:
    """By the walls, near those of their kind; or about a campfire."""
    fire = next((d for d in added if d.thing == "campfire"), None)
    if fire is not None:
        about = [
            ((fire.x + 2 * i, fire.y + 2 * j), side)
            for side, (i, j) in ROUND_A_FIRE.items()
            if floor.free((fire.x + 2 * i, fire.y + 2 * j))]
        if about:
            some = [Decor(phrase.thing, *at, facing=side, size=phrase.size,
                          turn=rng.uniform(-15, 15))
                    for at, side in about[:phrase.count or 1]]
            floor.reserved |= {(d.x, d.y) for d in some}
            return some
    walls = {s for side in SIDES for s in floor.wall(side)}
    kin = [(d.x, d.y) for d in added if d.thing in GOODS]
    out: list[Decor] = []
    for _ in range(phrase.count or 1):
        free = sorted(s for s in walls if floor.free(s))
        if not free:
            break
        at = min(free, key=lambda s: (min(
            (abs(s[0] - x) + abs(s[1] - y) for x, y in kin), default=0),
            rng.random()))
        kin.append(at)
        floor.reserved.add(at)
        front = next((OPPOSITE[side] for side, (i, j) in SIDES.items()
                      if (at[0] + i, at[1] + j) not in floor.squares), "")
        out.append(Decor(phrase.thing, *at, facing=front, size=phrase.size,
                         turn=rng.uniform(-12, 12)))
    return out


def _wishes(kind: str, large: bool) -> list[Phrase]:
    """What a room is to have, in the order it is put there: rugs, what
    has its place, and then what finds one about the rest."""
    base = [parse_phrase(words) for words in (
        FURNISHINGS[kind] if kind in FURNISHINGS else SCENES[kind])]
    more = [parse_phrase(words) for words in MORE.get(kind, ()) if large]

    def place_of(p: Phrase) -> tuple[str, str, str]:
        return p.thing, p.where, p.arg if p.where == "wall" else ""
    instead = {place_of(p) for p in more if p.where}
    wishes = [p for p in base if place_of(p) not in instead] + more

    def turn(phrase: Phrase) -> int:
        if phrase.thing in RUGS or phrase.thing == "dais":
            return 0
        return 1 if phrase.where or phrase.thing not in SEATS | GOODS else 2
    return sorted(wishes, key=turn)


def _clear(added: list[Decor]) -> list[Decor]:
    """No bench stands on a dais, and no rug goes under a pillar or a
    bench: it is made narrower."""
    dais = {s for d in added if d.thing == "dais" for s in covered(d)}
    added = [d for d in added
             if d.thing != "bench" or not covered(d) & dais]
    under = {s for d in added if d.thing in ("pillar", "bench", "statue")
             for s in covered(d)}
    out = []
    for decor in added:
        if decor.thing in RUGS:
            while decor.long > 0 and covered(decor) & under:
                decor.long -= 2
            if decor.long < 1:
                continue
        out.append(decor)
    return out


def furnish_room(
    level: Level, room: Room, kind: str, rng: random.Random,
) -> list[Decor]:
    """Add the furniture of ``kind`` to a room; returns what it added.

    What finds no place is left out: a small library has fewer shelves.
    """
    squares = {
        s for s in room.floor_tiles()
        if (tile := level.tile_at(*s)) is not None
        and tile.terrain not in (Terrain.WALL, Terrain.VOID)}
    if not squares:
        return []
    floor = Floor(squares, reserved_squares(level, room))
    added: list[Decor] = []
    cloth = rng.choice(TAPESTRIES)
    for phrase in _wishes(kind, len(squares) >= LARGE):
        phrase = _to_fit(phrase, floor)
        if not phrase.where and phrase.thing in SEATS | GOODS:
            some = (_seats if phrase.thing in SEATS else _goods)(
                phrase, floor, added, rng)
            if some:
                added.extend(some)
                continue
        if phrase.thing == "tapestry":
            phrase = replace(phrase, thing=cloth)
        # What would reach over a door, the stairs or other furniture
        # makes do with its own square.
        for size in dict.fromkeys((phrase.size, 1.0)):
            trial = Floor(floor.squares, set(floor.reserved))
            try:
                placed = place(replace(phrase, size=size), trial, rng)
            except PlacingError:
                break
            over = set().union(*map(spread, placed))
            if size > 1 and (
                    over & floor.reserved or not over <= floor.squares):
                continue
            added.extend(placed)
            floor.reserved = trial.reserved
            if not THINGS[phrase.thing].flat:
                floor.reserved |= over & floor.squares
            break
    added = _clear(added)
    # (with luck of its own, that moves nothing else)
    added += lay_tables(added, kind, random.Random(
        f"{kind}:{sorted((d.x, d.y) for d in added)}"))
    level.decor.extend(added)
    return added


def _put_lever(level: Level, rng: random.Random) -> None:
    """Where there is a secret door, there may be a lever for it, or a
    plate in the floor."""
    if not any(tile.feature == "door_secret"
               for _, _, tile in level.iter_world()) or (
            rng.random() >= LEVER_SHARE):
        return
    # (with luck of its own, that moves nothing else)
    plate = random.Random(f"{level.id}:plate").random() < PLATE_SHARE
    for room in rng.sample(level.rooms, len(level.rooms)):
        squares = {s for s in room.floor_tiles()
                   if (tile := level.tile_at(*s)) is not None
                   and tile.terrain is Terrain.FLOOR}
        if not squares:         # all under water
            continue
        floor = Floor(squares, reserved_squares(level, room))
        for side in rng.sample(list(SIDES), len(SIDES)):
            try:
                level.decor.extend(place(parse_phrase(
                    "pressure-plate" if plate else f"lever at {side} wall"),
                    floor, rng))
                return
            except PlacingError:
                continue


def _pave(room: Room, kind: str | None, theme: str, seed: object) -> None:
    """Give a room a floor, if it has none of its own."""
    if room.floor or "special" in room.tags or isinstance(
            room.shape, CaveShape):
        return
    luck = random.Random(f"{seed}:floor:{room.id}")
    if kind in PAVED:
        if luck.random() < PAVED_SHARE:
            room.floor = luck.choice(PAVED[kind])
    elif theme in HOUSE_STYLES and "standard" in room.tags and (
            luck.random() < HOUSE_SHARE):
        room.floor = random.Random(f"{seed}:house").choice(
            HOUSE_STYLES[theme])


def _wear_down(room: Room, kind: str | None, theme: str, seed: object) -> None:
    """Leave something on the floor of a room, if nothing is said of it."""
    if room.wear is not None or "special" in room.tags:
        return
    luck = random.Random(f"{seed}:wear:{room.id}")
    own = kind in WORN
    if luck.random() < (WORN_SHARE if own else AGED_SHARE):
        marks = WORN[kind] if own else AGED.get(theme, AGED["dungeon"])
        room.wear = (*usual_wear(room), luck.choice(marks))


def inlay_room(level: Level, room: Room, kind: str, seed: object) -> bool:
    """Lay a pattern into the middle of a room, if there is space."""
    luck = random.Random(f"{seed}:inlay:{room.id}")
    w, h = room.rect.width, room.rect.height
    across = min(w, h) - 2
    if across < LEAST_MEDALLION:
        return False
    at = f"at {room.rect.x + w / 2:g}:{room.rect.y + h / 2:g}"
    # Off the walls, and off any pool
    inside = unary_union([
        box(x, y, x + 1, y + 1) for x, y in room.floor_tiles()
        if level.tile_at(x, y).terrain is Terrain.FLOOR]).buffer(-0.6)
    names = luck.sample(MEDALLIONS[kind], len(MEDALLIONS[kind]))
    floors = [f for f in INLAID if f != room.floor]
    for name in names:
        # (a room of another shape than its frame may not hold them all)
        words, lines = PATTERNS[name]
        size = {"d": across, "m": across * 0.6, "s": across * 0.36,
                "w": w - 2, "h": h - 2, "at": at}
        inlay = parse_inlay(luck.choice(floors), [words.format(**size)])
        if not inside.covers(inlay.polygon):
            continue
        level.inlays.append(inlay)
        for line in lines:
            level.runs += parse_runs(line.format(**size))
        return True
    return False


def furnish_level(level: Level, seed: object) -> None:
    """Furnish every room whose tags name a furnishing, and some of
    those that are nothing in particular."""
    theme = level.metadata.theme if level.metadata else ""
    common = COMMON_ROOMS.get(theme, COMMON_ROOMS["dungeon"])
    luck = random.Random(f"{seed}:common")
    bag: list[str] = []
    empty: list[Room] = []
    _put_lever(level, random.Random(f"{seed}:lever"))
    for room in level.rooms:
        kind = next((t for t in room.tags if t in FURNISHINGS), None)
        if kind is None and "standard" in room.tags and (
                luck.random() < COMMON_SHARE):
            # Each sort once before any comes up again.
            bag = bag or luck.sample(common, len(common))
            kind = bag.pop()
        _pave(room, kind, theme, seed)
        _wear_down(room, kind, theme, seed)
        if kind in MEDALLIONS and room.floor and (
                "special" not in room.tags) and random.Random(
                    f"{seed}:inlaid:{room.id}").random() < INLAID_SHARE:
            inlay_room(level, room, kind, seed)
        if kind is not None:
            furnish_room(
                level, room, kind, random.Random(f"{seed}:{room.id}"))
        elif "standard" in room.tags:
            empty.append(room)
    _set_scenes(level, empty, SCENES_OF.get(theme, SCENES_OF["dungeon"]),
                random.Random(f"{seed}:scenes"))
    dress_passages(level, seed)


def _set_scenes(level: Level, rooms: list[Room], scenes: tuple[str, ...],
                rng: random.Random) -> None:
    """Something was left behind in most of the rooms of no kind."""
    bag: list[str] = []
    for room in rooms:
        if rng.random() < SCENE_SHARE:
            bag = bag or rng.sample(scenes, len(scenes))
            furnish_room(level, room, bag.pop(), rng)
