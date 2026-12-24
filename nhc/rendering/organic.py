"""Organic outlines for the outdoors: flowing edges and winding trails.

A plan is drawn by squares; ground, water and paths in the open are not.
These turn unions of squares into the outlines a hand would draw:
smoothed (Chaikin), then nudged along their normals by Perlin noise
that goes by the place on the map and the seed, so that a drawing is
the same every time and two seeds give two hands.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

from shapely import make_valid
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from nhc.rendering._ir_helpers import CELL
from nhc.rendering._perlin import pnoise2

Square = tuple[int, int]
Bounds = tuple[float, float, float, float]

REACH = 2           # squares an outline runs on past the edge of the map
TRAIL_WIDTH = 1.0   # squares


def _chaikin(points: list[tuple[float, float]], rounds: int = 3):
    for _ in range(rounds):
        points = [
            (a[0] * (1 - t) + b[0] * t, a[1] * (1 - t) + b[1] * t)
            for a, b in zip(points, points[1:] + points[:1])
            for t in (0.25, 0.75)]
    return points


def _wobble(
    points: list[tuple[float, float]], seed: int, amplitude: float,
    wavelength: float,
) -> list[tuple[float, float]]:
    """Each point of a closed ring pushed in or out along its normal."""
    if amplitude <= 0 or len(points) < 3:
        return points
    base = seed & 0xFF
    out = []
    for i, (x, y) in enumerate(points):
        (ax, ay), (bx, by) = points[i - 1], points[(i + 1) % len(points)]
        tx, ty = bx - ax, by - ay
        long = math.hypot(tx, ty) or 1.0
        nx, ny = ty / long, -tx / long
        # Two octaves: a slow meander and a little roughness.
        d = (pnoise2(x / wavelength, y / wavelength, base)
             + 0.35 * pnoise2(x / wavelength * 3.1, y / wavelength * 3.1,
                              (base + 101) & 0xFF))
        out.append((x + nx * d * amplitude * 2, y + ny * d * amplitude * 2))
    return out


def _ring(
    ring: Any, seed: int, simplify: float, amplitude: float,
    wavelength: float, side: float,
) -> list[tuple[float, float]]:
    simple = ring.simplify(simplify)
    if len(simple.coords) < 5:
        simple = ring
    # Short sides, so that cutting corners rounds them and no more.
    points = list(simple.segmentize(side).coords)[:-1]
    return _wobble(_chaikin(points), seed, amplitude, wavelength)


def _polygons(geom: Any, least: float) -> Any:
    parts = [g for g in getattr(geom, "geoms", [geom])
             if g.geom_type == "Polygon" and g.area >= least]
    if not parts:
        return Polygon()
    return parts[0] if len(parts) == 1 else unary_union(parts)


def flowing(
    geom: Any, seed: int, *, simplify: float = CELL * 0.75,
    amplitude: float = CELL * 0.14, wavelength: float = CELL * 1.7,
    side: float = CELL, bounds: Bounds | None = None,
) -> Any:
    """``geom`` (a union of squares) with flowing, irregular edges.

    Where a smoothed outline crosses itself in a narrow place both lobes
    are kept, so the result may be a MultiPolygon. Corners are rounded
    over about a ``side``, the length the outline is cut into before its
    corners are cut (Chaikin). ``bounds`` clips it,
    for an outline that was carried on past the edge of the map.
    """
    if geom is None or geom.is_empty:
        return Polygon()
    parts = []
    for part in getattr(geom, "geoms", [geom]):
        if part.geom_type != "Polygon":
            continue
        shell = _ring(
            part.exterior, seed, simplify, amplitude, wavelength, side)
        holes = [_ring(h, seed, simplify, amplitude, wavelength, side)
                 for h in part.interiors]
        holes = [h for h in holes if len(h) >= 3]
        if len(shell) >= 3:
            parts.append(make_valid(Polygon(shell, holes)))
    out = unary_union(parts) if parts else Polygon()
    if bounds is not None:
        out = out.intersection(box(*bounds))
    return _polygons(out, CELL * CELL / 8)


def squares_reaching_out(
    squares: Iterable[Square], width: int, height: int,
) -> Any:
    """The union of ``squares``, those at the edge of a ``width`` by
    ``height`` map carried on past it, so that smoothing rounds no
    corner at the edge of the paper."""
    boxes = []
    for x, y in squares:
        x0 = x - REACH if x == 0 else x
        x1 = x + 1 + REACH if x == width - 1 else x + 1
        y0 = y - REACH if y == 0 else y
        y1 = y + 1 + REACH if y == height - 1 else y + 1
        boxes.append(box(x0 * CELL, y0 * CELL, x1 * CELL, y1 * CELL))
    return unary_union(boxes)


def trail(
    squares: set[Square], seed: int, width: int, height: int,
    into: set[Square] | frozenset[Square] = frozenset(),
) -> Any:
    """A path that winds through the chain of ``squares``.

    Every square is joined to the squares about it, those that only
    touch at a corner too, by a stroke a square wide; the union of the
    strokes is a band that follows the path round its corners and
    straightens its staircases, as wide as the road where the road is
    wider. Its edges are then smoothed and roughened. It runs on into
    the squares ``into`` beside it (a house, which hides its end), and
    off the edge of the map.
    """
    if not squares:
        return Polygon()
    r = CELL * TRAIL_WIDTH / 2

    def centre(s: tuple[float, float]) -> tuple[float, float]:
        return ((s[0] + 0.5) * CELL, (s[1] + 0.5) * CELL)

    strokes = []
    for x, y in squares:
        here = centre((x, y))
        strokes.append(Point(here).buffer(r, quad_segs=6))
        for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
            if (x + dx, y + dy) in squares:
                strokes.append(LineString(
                    [here, centre((x + dx, y + dy))]).buffer(r, quad_segs=6))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if (x + dx, y + dy) in into:
                strokes.append(LineString([here, centre(
                    (x + dx, y + dy))]).buffer(r, quad_segs=6))
        # Off the map, straight on.
        for dx, dy, edge in ((-1, 0, x == 0), (1, 0, x == width - 1),
                             (0, -1, y == 0), (0, 1, y == height - 1)):
            if edge:
                strokes.append(LineString([here, centre(
                    (x + dx * REACH, y + dy * REACH))]).buffer(r, quad_segs=6))
    band = unary_union(strokes)
    return flowing(
        band, seed, simplify=CELL * 0.2, amplitude=CELL * 0.07,
        wavelength=CELL * 1.1,
        bounds=(0.0, 0.0, width * CELL, height * CELL))
