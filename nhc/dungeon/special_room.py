"""What a special room is made of: see ``special_rooms.py``."""

from __future__ import annotations

from dataclasses import dataclass

Loot = tuple[str, ...]          # item ids; "gold", "chest" and "prize" too


@dataclass(frozen=True)
class Chamber:
    """A room within the room, and the door to it."""

    shapes: tuple[str, ...]
    door: tuple[float, float]       # the wall nearest to here
    floor: str = "flagstone"
    walls: str = ""
    style: str = "stone"            # of the door (``DOOR_STYLES``)
    shut: str = "door_closed"       # or locked, or secret
    things: tuple[str, ...] = ()
    loot: Loot = ()
    guards: int = 0
    prisoner: bool = False          # who would go along with whoever comes


@dataclass(frozen=True)
class SpecialRoom:
    size: tuple[int, int]
    shapes: tuple[str, ...]
    floor: str = "plain"
    things: tuple[str, ...] = ()
    # Pieces of other floors, each a floor and its shapes
    inlays: tuple[tuple[str, tuple[str, ...]], ...] = ()
    # Water, lava or a chasm, with shores of any shape...
    pools: tuple[tuple[str, tuple[str, ...]], ...] = ()
    # ...and the squares that go over them dry.
    bridges: tuple[str, ...] = ()
    # Squares of lava or chasm with a rock on them, and a chest on it: no
    # farther from the edge than a plank is long (``_brink.py``)
    rocks: tuple[tuple[int, int], ...] = ()
    runs: tuple[str, ...] = ()
    chambers: tuple[Chamber, ...] = ()
    loot: Loot = ()
    guards: int = 0
    wear: tuple[str, ...] | None = None
    # The things that open its hidden chamber, once all are used
    seal: str = ""


def points(points: list[tuple[float, float]]) -> str:
    return " ".join(f"{max(x, 0):.2f}:{max(y, 0):.2f}" for x, y in points)
