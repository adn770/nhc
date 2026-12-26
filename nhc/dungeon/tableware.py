"""What is laid on the tables of a room, by what the room is."""

from __future__ import annotations

import random

from nhc.dungeon.model import Decor
from nhc.dungeon.placing import covered

_BOARD = ("tankards", "meal", "loaf", "candle", "bottles", "fruit-bowl")
_LEARNED = ("open-book", "candle", "old-map")
LAID: dict[str, tuple[str, ...]] = {
    "tavern": ("tankards", "tankards", "tankards", "meal", "meal", "loaf",
               "playing-cards", "candle", "bottles"),
    "guardroom": ("playing-cards", "tankards", "candle", "old-map", "loaf"),
    "barracks": ("playing-cards", "tankards", "candle", "meal"),
    "kitchen": ("loaf", "fruit-bowl", "meal", "bottles"),
    "hall": _BOARD, "cottage": _BOARD, "throne-room": _BOARD,
    "study": _LEARNED, "library": _LEARNED, "shrine": ("candle",),
    "chapel": ("candle", "open-book"), "temple": ("candle", "open-book"),
    "laboratory": ("flasks", "flasks", "open-book", "candle"),
    "shop": ("bottles", "candle", "old-map", "fruit-bowl"),
    "bedroom": ("candle", "open-book", "bottles"),
    "camp": ("old-map", "tankards", "loaf"),
    "card-game": ("playing-cards",),
}
# Those that work at them keep them clear.
TOPS = frozenset({"table", "round-table", "counter"})
_SIZES = {"round-table": 0.85, "table": 0.75, "counter": 0.6}
SHARE = {"tavern": 0.75, "card-game": 1.0}
USUAL = 0.55


def lay_tables(added: list[Decor], kind: str,
               rng: random.Random) -> list[Decor]:
    """Something on part of the squares of the tables in ``added``."""
    things = LAID.get(kind, ())
    out: list[Decor] = []
    for table in added:
        if not things or table.thing not in TOPS:
            continue
        tops = covered(table)
        # A table may stand off the middle of its squares.
        left, top = min(x for x, _ in tops), min(y for _, y in tops)
        wide = max(x for x, _ in tops) - left
        tall = max(y for _, y in tops) - top
        dx = table.x + table.dx - wide / 2 - left
        dy = table.y + table.dy - tall / 2 - top
        for x, y in sorted(tops):
            if rng.random() < SHARE.get(kind, USUAL):
                out.append(Decor(
                    rng.choice(things), x, y,
                    dx=dx, dy=dy,
                    turn=rng.choice((-20.0, -8.0, 0.0, 10.0, 25.0)),
                    size=_SIZES[table.thing]))
    return out
