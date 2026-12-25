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

from nhc.dungeon.generators.cellular import CaveShape
from nhc.dungeon.model import Decor, Level, Room, SurfaceType, Terrain
from nhc.dungeon.placing import (
    SIDES, Floor, PlacingError, Square, covered, parse_phrase, place, spread,
)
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
                "washbasin in corner ne"),
    "cellar": ("cask along west wall", "crate x4 in corner ne",
               "wine rack at south wall long 3", "sack pile"),
    "forge": ("hearth at north wall size 1.6", "anvil at centre size 1.4",
              "barrel in corner sw", "weapon rack at east wall", "bellows",
              "grindstone"),
    "hall": ("rug at centre long 2 deep 4", "pillar in rows 2x3",
             "banner along north wall x2"),
    "kitchen": ("hearth at north wall size 1.6", "table at centre long 2",
                "oven at east wall size 1.4", "barrel x2 in corner sw",
                "sack x2 in corner se", "basket", "cauldron"),
    "prison": ("cage in corners", "shackles along north wall x3",
               "straw bed", "bones x2"),
    "study": ("desk at centre size 1.3", "chair", "globe",
              "bookshelf along north wall", "chest at west wall"),
    "cottage": ("hearth at north wall size 1.4", "bed at west wall",
                "table at centre", "stool x2", "basket", "chest at east wall"),
    "ruin": ("rubble x6", "cobweb in corner nw", "bones x2", "puddle",
             "wreckage"),
    "stable": ("trough along north wall x2", "hayrick in corner se",
               "sack x2", "lantern", "straw bed x2"),
    "training": ("training dummy in rows 3x1", "target along north wall x2",
                 "weapon rack at west wall", "bench at south wall long 2"),
    "tavern": ("round table in rows 3x2 size 1.3", "hearth at north wall",
               "barrel x3 in corner ne", "stool x8",
               "counter at east wall long 3"),
    "throne-room": ("throne at north wall size 2", "rug at centre deep 4",
                    "pillar in rows 2x4", "banner along north wall x4"),
    "bathhouse": ("bathtub in rows 3x1 size 1.2", "washbasin at north wall",
                  "screen at south wall long 2"),
    "chapel": ("dais at north wall long 3 deep 2",
               "altar at north wall size 1.4", "baptismal font in corner sw",
               "bench in rows 2x2 long 2"),
    "granary": ("sack pile along north wall", "sack x6", "basket x2",
                "millstone at centre size 1.6"),
    "guardroom": ("table at centre", "stool x3", "weapon rack at north wall",
                  "straw bed along west wall x2", "brazier in corner se"),
    "laboratory": ("alchemy table at centre long 2",
                   "jar shelf along north wall", "cauldron",
                   "bookshelf at west wall", "orb", "cage in corner se"),
    "mine": ("rails at centre long 4", "mine cart", "ore along north wall x3",
             "timber prop x2", "lantern x2"),
    "torture-chamber": ("torture rack at centre size 1.4", "stocks",
                        "iron maiden at north wall size 1.3",
                        "shackles along west wall x3", "brazier",
                        "bloodstain x2"),
    "workshop": ("workbench at north wall long 3", "loom", "woodpile",
                 "grindstone", "crate x2 in corner sw"),
    "fountain-room": ("fountain at centre", "statue in corners",
                      "bench at south wall long 2"),
    "storeroom": ("crate x5 in corner nw", "barrel x3 in corner se",
                  "urn x2", "cobweb in corner ne"),
    "camp": ("campfire at centre", "straw bed x3", "sack", "logs"),
}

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
    "workshop": ("pine", "brick"),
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
PAVED_SHARE = 0.75      # of the rooms of a kind that has a floor
HOUSE_SHARE = 0.25      # of those of no kind
COMMON_SHARE = 0.4      # of those rooms that are not bare
LEVER_SHARE = 0.6       # of the floors with a secret door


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
    for words in FURNISHINGS[kind]:
        phrase = parse_phrase(words)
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
    level.decor.extend(added)
    return added


def _put_lever(level: Level, rng: random.Random) -> None:
    """Where there is a secret door, there may be a lever for it."""
    if not any(tile.feature == "door_secret"
               for _, _, tile in level.iter_world()) or (
            rng.random() >= LEVER_SHARE):
        return
    for room in rng.sample(level.rooms, len(level.rooms)):
        squares = {s for s in room.floor_tiles()
                   if (tile := level.tile_at(*s)) is not None
                   and tile.terrain is Terrain.FLOOR}
        if not squares:         # all under water
            continue
        floor = Floor(squares, reserved_squares(level, room))
        for side in rng.sample(list(SIDES), len(SIDES)):
            try:
                level.decor.extend(place(
                    parse_phrase(f"lever at {side} wall"), floor, rng))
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


def furnish_level(level: Level, seed: object) -> None:
    """Furnish every room whose tags name a furnishing, and some of
    those that are nothing in particular."""
    theme = level.metadata.theme if level.metadata else ""
    common = COMMON_ROOMS.get(theme, COMMON_ROOMS["dungeon"])
    luck = random.Random(f"{seed}:common")
    bag: list[str] = []
    _put_lever(level, random.Random(f"{seed}:lever"))
    for room in level.rooms:
        kind = next((t for t in room.tags if t in FURNISHINGS), None)
        if kind is None and "standard" in room.tags and (
                luck.random() < COMMON_SHARE):
            # Each sort once before any comes up again.
            bag = bag or luck.sample(common, len(common))
            kind = bag.pop()
        _pave(room, kind, theme, seed)
        if kind is not None:
            furnish_room(
                level, room, kind, random.Random(f"{seed}:{room.id}"))
