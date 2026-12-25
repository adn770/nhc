"""Hex sheets: what a hex map shows, as text for the Rust drawer.

``crates/nhc-render/src/hexmap/sheet.rs`` reads them and tells the
format. The browser draws a sheet with ``render_hexmap_to_canvas`` and
Python with ``nhc_render.hexmap_to_png``.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

from nhc.hexcrawl.coords import NEIGHBOR_OFFSETS, HexCoord, to_pixel
from nhc.hexcrawl.model import (
    FLOWER_COORDS,
    EdgeSegment,
    HexCell,
    HexWorld,
)

# From the centre of a hex to a corner, and the margin about the map:
# hex_map.js and hex_flower.js have the same.
WORLD_SIZE = 36.0
FLOWER_SIZE = 92.0


def _head(kind: str, size: float, seed: int,
          coords: Iterable[HexCoord]) -> list[str]:
    at = [to_pixel(c, size) for c in coords] or [(0.0, 0.0)]
    left, top = min(x for x, _ in at), min(y for _, y in at)
    width = max(x for x, _ in at) - left
    height = max(y for _, y in at) - top
    edge = 2 * size         # a hex's half and the margin
    return [
        f"hexmap {kind}", f"size {size:g}", f"seed {seed}",
        f"view {math.ceil(width + 2 * edge)} {math.ceil(height + 2 * edge)} "
        f"{edge - left:.3f} {edge - top:.3f}",
    ]


Water = tuple[int, int]


def _rivers(cell: HexCell | None) -> list[EdgeSegment]:
    return [e for e in cell.edges if e.type == "river"] if cell else []


def river_water(world: HexWorld) -> dict[int, Water]:
    """How much water each stretch of river has where it comes into its
    hex and where it goes out, by the ``id`` of its segment.

    Each hex on the way adds one, and a tributary all that it brings.
    An arm that leaves a river takes half of its water.
    """
    done: dict[int, Water] = {}
    asked: set[int] = set()

    def water(at: HexCoord, seg: EdgeSegment) -> Water:
        if id(seg) in done:
            return done[id(seg)]
        if id(seg) in asked:            # a ring of rivers
            return (0, 1)
        asked.add(id(seg))
        here = [e for e in _rivers(world.cells[at]) if e is not seg]
        through = [e for e in here
                   if e.entry_edge is not None and e.exit_edge is not None]
        comes = 0
        if seg.entry_edge is not None:
            q, r = NEIGHBOR_OFFSETS[seg.entry_edge]
            above = HexCoord(at.q + q, at.r + r)
            comes = sum(
                water(above, e)[1] for e in _rivers(world.cells.get(above))
                if e.exit_edge == (seg.entry_edge + 3) % 6)
        elif through:
            comes = water(at, through[0])[1] // 2
        goes = comes + 1
        if seg.entry_edge is not None and seg.exit_edge is not None:
            goes += sum(water(at, e)[1] for e in here
                        if e.exit_edge is None and e.entry_edge is not None)
        done[id(seg)] = (comes, goes)
        return done[id(seg)]

    for at, cell in world.cells.items():
        for seg in _rivers(cell):
            water(at, seg)
    return done


def _way(kind: str, at: HexCoord, entry: int | None, exit_: int | None,
         through: Iterable[HexCoord], water: Water | None = None) -> str:
    ends = " ".join("-" if e is None else str(e) for e in (entry, exit_))
    return " ".join([
        "way", "river" if kind == "river" else "road", f"{at.q} {at.r}",
        ends, *(f"{c.q},{c.r}" for c in through),
        *([f"{water[0]}>{water[1]}"] if water else [])])


def world_sheet(world: HexWorld) -> str:
    """The overland map."""
    coords = sorted(world.cells, key=lambda c: (c.q, c.r))
    waters = river_water(world)
    out = _head("world", WORLD_SIZE, world.seed, coords)
    for c in coords:
        cell = world.cells[c]
        out.append(f"hex {c.q} {c.r} {cell.biome.value} "
                   f"{cell.feature.value}")
        for edge in cell.edges:
            # The way through the hex as its flower has it, where a road
            # is called one and not a path.
            within = next((
                f.path for f in (cell.flower.edges if cell.flower else ())
                if (f.type == "river") == (edge.type == "river")
                and f.entry_macro_edge == edge.entry_edge
                and f.exit_macro_edge == edge.exit_edge), [])
            out.append(_way(edge.type, c, edge.entry_edge, edge.exit_edge,
                            within, waters.get(id(edge))))
    return "\n".join(out) + "\n"


def flower_sheet(world: HexWorld, macro: HexCoord) -> str:
    """The flower of one hex, with the small features."""
    cell = world.get_cell(macro)
    if cell is None or cell.flower is None:
        raise ValueError(f"no flower at {macro}")
    # No two flowers alike, though their hexes have the same numbers.
    seed = world.seed * 1_000_003 + macro.q * 1009 + macro.r
    coords = sorted(FLOWER_COORDS, key=lambda c: (c.q, c.r))
    out = _head("flower", FLOWER_SIZE, seed % (1 << 63), coords)
    for c in coords:
        sub = cell.flower.cells[c]
        out.append(f"hex {c.q} {c.r} {sub.biome.value} "
                   f"{sub.major_feature.value} {sub.minor_feature.value}")
    middle = HexCoord(0, 0)
    waters = river_water(world)
    for e in cell.flower.edges:
        ends = (e.entry_macro_edge, e.exit_macro_edge)
        # An end is lost where the way runs into another.
        water = next((
            waters[id(seg)] for seg in _rivers(cell)
            if e.type == "river" and all(
                mine in (None, its) for mine, its in
                zip(ends, (seg.entry_edge, seg.exit_edge)))), None)
        out.append(_way(e.type, middle, *ends, e.path, water))
    return "\n".join(out) + "\n"
