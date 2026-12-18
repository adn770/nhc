"""Furniture for rooms, by what the room is.

The phrases are those of :mod:`nhc.dungeon.placing`, the ones an
authored place uses. Random floors call :func:`furnish_level` after
everything else is placed; an authored room asks for a dressing by
name. Furniture is decor: it neither blocks nor does anything in play,
and it draws from an rng of its own, so a seed still gives the same
floor.
"""

from __future__ import annotations

import random

from nhc.dungeon.model import Decor, Level, Room, SurfaceType, Terrain
from nhc.dungeon.placing import (
    SIDES, Floor, PlacingError, Square, parse_phrase, place,
)

FURNISHINGS: dict[str, tuple[str, ...]] = {
    # The special rooms of random floors
    "treasury": ("rug at centre size 2", "pedestal in corners"),
    "armory": ("weapon rack along north wall x3",
               "weapon rack along south wall x2", "anvil"),
    "library": ("bookshelf along north wall", "bookshelf along west wall",
                "bookshelf along east wall", "table at centre",
                "chair x2"),
    "crypt": ("sarcophagus in rows 3x2", "brazier in corners", "bones x2"),
    "shrine": ("altar at north wall size 1.6", "brazier in corners"),
    "garden": ("flowers x8", "bush x6", "tree x2", "bench x2"),
    "shop": ("table at centre", "crate x3 in corner nw",
             "barrel x3 in corner ne"),
    "temple": ("altar at north wall size 2", "bench in rows 2x3",
               "brazier in corners"),
    "zoo": ("cage in corners",),
    "nest": ("bones x4",),
    "lair": ("bones x3", "skull x2", "campfire at centre"),
    # Rooms an author may want
    "barracks": ("bed along west wall", "bed along east wall",
                 "chest along south wall x2", "table at centre"),
    "bedroom": ("bed at north wall size 1.4", "chest at east wall",
                "rug at centre", "bookshelf at west wall"),
    "cellar": ("barrel along west wall", "crate x4 in corner ne"),
    "forge": ("hearth at north wall size 1.6", "anvil at centre size 1.4",
              "barrel in corner sw", "weapon rack at east wall"),
    "hall": ("pillar in rows 2x3", "rug at centre size 2"),
    "kitchen": ("hearth at north wall size 1.6", "table at centre size 1.4",
                "barrel x2 in corner sw", "crate x2 in corner se",
                "cauldron"),
    "prison": ("cage in corners", "bones x2"),
    "study": ("table at centre size 1.4", "chair",
              "bookshelf along north wall", "chest at west wall"),
    "tavern": ("round table in rows 3x2 size 1.3", "hearth at north wall",
               "barrel x3 in corner ne", "chair x8"),
    "throne-room": ("throne at north wall size 2", "rug at centre size 2",
                    "pillar in rows 2x4"),
}


def reserved_squares(level: Level, room: Room) -> set[Square]:
    """Squares furniture keeps off: ways in, stairs, water, what is there."""
    squares = room.floor_tiles()
    taken: set[Square] = {
        (e.x, e.y) for e in level.entities} | {
        (d.x, d.y) for d in level.decor}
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
    floor = Floor(room.floor_tiles(), reserved_squares(level, room))
    added: list[Decor] = []
    for words in FURNISHINGS[kind]:
        try:
            added.extend(place(parse_phrase(words), floor, rng))
        except PlacingError:
            continue
    level.decor.extend(added)
    return added


def furnish_level(level: Level, seed: object) -> None:
    """Furnish every room whose tags name a furnishing."""
    for room in level.rooms:
        kind = next((t for t in room.tags if t in FURNISHINGS), None)
        if kind is not None:
            furnish_room(
                level, room, kind, random.Random(f"{seed}:{room.id}"))
