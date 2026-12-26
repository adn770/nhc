"""The walls about a site keep people in and out, but for their gates
and whatever has been breached.

They are drawn from the polygons of the site (``Enclosure``); here they
are put between the squares of its surface, as edges that nobody walks
through.
"""

from __future__ import annotations

import math
from typing import Any

from nhc.dungeon.model import Level, edge_between
from nhc.rendering._ir_helpers import CELL, PADDING
from nhc.rendering._outline_helpers import project_site_gate_cut, site_walls

Point = tuple[float, float]
# A gate that leaves no more than this of a square open does not serve.
NARROW = 0.01


def _openings(wall: Any) -> dict[int, list[tuple[float, float]]]:
    """Of each side of a wall, its openings: from and to, in squares."""
    corners = wall.polygon
    outline = [(PADDING + x * CELL, PADDING + y * CELL) for x, y in corners]
    holes = [(int(g[0]), g[1], g[2] / CELL) for g in (
        g if isinstance(g[1], float) else project_site_gate_cut(g, outline)
        for g in wall.gates or ())]
    holes += [(e, at, half) for e, at, half in wall.gaps or ()]
    out: dict[int, list[tuple[float, float]]] = {}
    for edge, at, half in holes:
        middle = at * math.dist(
            corners[edge], corners[(edge + 1) % len(corners)])
        out.setdefault(edge, []).append(
            (middle - half - NARROW, middle + half + NARROW))
    return out


def _met(a: Point, b: Point, p: Point, q: Point) -> float | None:
    """How far along the wall ``a``–``b`` the step ``p``–``q`` meets it."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    vx, vy = q[0] - p[0], q[1] - p[1]
    cross = ux * vy - uy * vx
    if abs(cross) < 1e-9:
        return None
    wx, wy = p[0] - a[0], p[1] - a[1]
    along = (wx * vy - wy * vx) / cross
    step = (wx * uy - wy * ux) / cross
    if not (0 <= along <= 1 and 0 <= step < 1):
        return None
    return along * math.hypot(ux, uy)


def close_walls(site: Any) -> None:
    """Shut the surface of a site wherever a wall of it stands."""
    level: Level = site.surface
    for _, wall in site_walls(site):
        openings = _openings(wall)
        # A wall without a gate would shut in whoever got there.
        if not openings:
            continue
        corners = wall.polygon
        for n, a in enumerate(corners):
            b = corners[(n + 1) % len(corners)]
            holes = openings.get(n, ())
            for x in range(math.floor(min(a[0], b[0])) - 1,
                           math.ceil(max(a[0], b[0])) + 1):
                for y in range(math.floor(min(a[1], b[1])) - 1,
                               math.ceil(max(a[1], b[1])) + 1):
                    for near in ((x + 1, y), (x, y + 1)):
                        at = _met(a, b, (x + .5, y + .5),
                                  (near[0] + .5, near[1] + .5))
                        if at is not None and not any(
                                low <= at <= high for low, high in holes):
                            level.walls.add(edge_between((x, y), near))
