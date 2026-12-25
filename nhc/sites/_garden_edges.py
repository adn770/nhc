"""The edges of the gardens of a city: a kerb about each, with round
corners, and box hedges inside the larger ones.

The renderer lets the grass end where the kerb runs (``Level.runs``).
"""

from __future__ import annotations

import random

from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from nhc.dungeon.model import Level, Run, SurfaceType

ROUND = 0.6             # squares: the radius of the corners
HEDGE_IN = 0.55         # squares from the kerb to the hedge
ROOM_FOR_HEDGE = 12     # squares of garden
HEDGED = 0.45           # of those that have the room
GAP = 1.2               # squares, to go in by


def garden_plots(surface: Level) -> list[Polygon]:
    """The outline of each garden, in squares."""
    joined = unary_union([
        box(x, y, x + 1, y + 1) for x, y, tile in surface.iter_world()
        if tile.surface_type is SurfaceType.GARDEN])
    out = []
    for part in getattr(joined, "geoms", (joined,)):
        if part.is_empty:
            continue
        # Its outer corners first, then the inner ones. Kept inside, so
        # that no kerb lies on a door step.
        soft = Polygon(part.exterior).buffer(-ROUND).buffer(ROUND)
        soft = soft.buffer(ROUND / 2).buffer(-ROUND / 2)
        out += [Polygon(p.exterior) for p in getattr(soft, "geoms", (soft,))
                if not p.is_empty]
    return out


def edge_gardens(surface: Level, site_id: str) -> None:
    rng = random.Random(f"{site_id}:garden-edges")
    for plot in garden_plots(surface):
        surface.runs.append(Run("kerb", list(plot.exterior.coords)))
        if plot.area < ROOM_FOR_HEDGE or rng.random() >= HEDGED:
            continue
        inner = plot.buffer(-HEDGE_IN)
        if inner.geom_type != "Polygon" or inner.is_empty:
            continue
        line = inner.exterior
        # From one side of the way in, round to its other side.
        start = rng.uniform(0, line.length)
        points = [line.interpolate((start + GAP / 2 + t) % line.length)
                  for t in _marks(line.length - GAP)]
        surface.runs.append(Run("clipped-hedge", [(p.x, p.y) for p in points]))


def _marks(length: float) -> list[float]:
    count = max(2, round(length / 0.15))
    return [length * i / count for i in range(count + 1)]
