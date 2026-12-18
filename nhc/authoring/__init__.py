"""Authored places: a place file in, the game's own objects out.

``design/authored_content.md`` has the format. In short::

    place = load_place("celler.yaml")       # read and check
    level = compile_level(place, "celler")  # a Level, as generators make
    svg = draw_level(level)                 # a map for a book

Nothing outside this package reads place files.
"""

from nhc.authoring.compile import (
    CompiledLevel, compile_level, compile_place,
)
from nhc.authoring.place import Place, load_place, parse_place
from nhc.authoring.problems import PlaceError, Problem

__all__ = [
    "CompiledLevel", "Place", "PlaceError", "Problem", "compile_level",
    "compile_place", "load_place", "parse_place",
]
