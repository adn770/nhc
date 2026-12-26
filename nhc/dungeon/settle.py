"""Furniture that stands in the way.

Scenery becomes solid when a level comes into play: the squares under
each solid thing are marked :attr:`Tile.blocked`, which everything that
walks already respects. No piece may cut anybody off: one that would
close a passage, stand on somebody or before a door's only approach
stays scenery, and can be walked through as before.
"""

from __future__ import annotations

from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.model import Decor, Level, Terrain
from nhc.dungeon.placing import SIDES, Square, covered
from nhc.entities.beasts import let_loose
from nhc.rendering.things import THINGS


def _steps(level: Level, at: Square) -> list[Square]:
    """Squares one orthogonal step from ``at``."""
    out = []
    for dx, dy in SIDES.values():
        near = (at[0] + dx, at[1] + dy)
        tile = level.tile_at(*near)
        if tile is None or not tile.walkable:
            continue
        if edge_blocks_movement(level, at, near):
            # A door is an edge that opens.
            here = level.tile_at(*at)
            if not any("door" in (t.feature or "") for t in (here, tile)):
                continue
        out.append(near)
    return out


def _holds_together(level: Level, at: Square) -> bool:
    """True when the squares about ``at`` reach one another without it.

    Only its eight neighbours are looked at. That may spare a square
    that could be blocked, never the other way round.
    """
    beside = _steps(level, at)
    if len(beside) < 2:
        return True
    ring = {(at[0] + i, at[1] + j)
            for i in (-1, 0, 1) for j in (-1, 0, 1)} - {at}
    seen, todo = {beside[0]}, [beside[0]]
    while todo:
        for near in _steps(level, todo.pop()):
            if near in ring and near not in seen:
                seen.add(near)
                todo.append(near)
    return seen >= set(beside)


def settle(level: Level) -> None:
    """Make the solid things of a level solid, and its animals live."""
    if level.settled:
        return
    level.settled = True
    let_loose(level)
    taken = {(e.x, e.y) for e in level.entities}
    for decor in level.decor:
        if not THINGS[decor.thing].solid:
            continue
        cells = sorted(covered(decor))
        tiles = [level.tile_at(*c) for c in cells]
        if any(t is None or t.feature or t.blocked
               or t.terrain not in (Terrain.FLOOR, Terrain.GRASS)
               for t in tiles) or taken & set(cells):
            continue
        # All of it or nothing: half a table would be odd.
        done = []
        for cell, tile in zip(cells, tiles):
            if not _holds_together(level, cell):
                break
            tile.blocked = True
            done.append(tile)
        if len(done) < len(cells):
            for tile in done:
                tile.blocked = False
    open_ways(level)


def open_ways(level: Level) -> None:
    """Let through where somebody has bent the bars."""
    for decor in level.decor:
        if decor.used and THINGS[decor.thing].use == "bend bars":
            for at in covered(decor):
                level.tile_at(*at).blocked = False


def furniture_at(level: Level, x: int, y: int) -> Decor | None:
    """What stands on a square: what is laid on a table while there is
    some of it, and things before what lies flat."""
    here = [d for d in level.decor if (x, y) in covered(d)]
    return min(here, key=lambda d: (
        not THINGS[d.thing].laid or d.used,
        THINGS[d.thing].flat, THINGS[d.thing].laid), default=None)
