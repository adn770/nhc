"""What lies on a floor: inlays, and lines of every kind.

An inlay is a piece of another floor, of any shape: ``mosaic star 5 8 4
at 10:10``. A line, or run, is a pipe, a chain, a root, a band of runes...
that goes through some points or along the edge of a shape::

    pipe 0.4 curved through 3:4 9:4 12:7
    runes 0.6 along circle 9 at 10:10
    root 0.5 through 10:8 10:3 x5 about 10:10

The number after its kind is its width in squares. The words for shapes
are those of :mod:`nhc.dungeon.shapes`.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from nhc.dungeon.model import Inlay, Run
from nhc.dungeon.shapes import parse_lines, parse_shapes
from nhc.utils.words import did_you_mean

RUN_KINDS = ("pipe", "cable", "duct", "stripe", "track", "chain", "root",
             "fissure", "groove", "braid", "runes", "kerb", "clipped-hedge")
_WIDTH = re.compile(r"\d+(?:\.\d+)?")


def parse_runs(text: str) -> list[Run]:
    """The lines of a phrase: as many as it repeats, or as its shape has
    edges."""
    words = text.split()
    kind = words[0] if words else ""
    if kind not in RUN_KINDS:
        raise ValueError(f'no run is called "{kind}"'
                         f"{did_you_mean(kind, RUN_KINDS)}: "
                         f"{', '.join(RUN_KINDS)}")
    width = 0.0
    if len(words) > 1 and _WIDTH.fullmatch(words[1]):
        width = float(words.pop(1))
        if not 0.1 <= width <= 8:
            raise ValueError("a run is 0.1 to 8 squares wide")
    return [Run(kind, [(x, y) for x, y in line.coords], width)
            for line in parse_lines(" ".join(words[1:]))]


def parse_inlay(text: str, shapes: Iterable[str] = ()) -> Inlay:
    """``FLOOR SHAPE``, or a floor and the shapes that make it up."""
    # (the painter asks the generators for their shapes: not at the top)
    from nhc.rendering.surfaces import FLOORS

    floor, _, shape = " ".join(text.split()).partition(" ")
    shapes = [*([shape] if shape else []), *shapes]
    if not floor or not shapes:
        raise ValueError("an inlay is a floor and a shape: "
                         "mosaic circle 5 at 8:8")
    if floor not in FLOORS:
        raise ValueError(f'no floor is called "{floor}"'
                         f"{did_you_mean(floor, FLOORS)}")
    polygon = parse_shapes(shapes)
    if polygon.is_empty:
        raise ValueError("there is nothing left of the inlay")
    return Inlay(floor, polygon)
