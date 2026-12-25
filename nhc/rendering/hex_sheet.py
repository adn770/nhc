"""Hex sheets: what a hex map shows, as text for the Rust drawer.

``crates/nhc-render/src/hexmap/sheet.rs`` reads them and tells the
format. The browser draws a sheet with ``render_hexmap_to_canvas`` and
Python with ``nhc_render.hexmap_to_png``.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

from nhc.hexcrawl.coords import HexCoord, to_pixel
from nhc.hexcrawl.model import FLOWER_COORDS, HexWorld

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


def _way(kind: str, at: HexCoord, entry: int | None, exit_: int | None,
         through: Iterable[HexCoord]) -> str:
    ends = " ".join("-" if e is None else str(e) for e in (entry, exit_))
    return " ".join([
        "way", "river" if kind == "river" else "road", f"{at.q} {at.r}",
        ends, *(f"{c.q},{c.r}" for c in through)])


def world_sheet(world: HexWorld) -> str:
    """The overland map."""
    coords = sorted(world.cells, key=lambda c: (c.q, c.r))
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
                            within))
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
    out += [_way(e.type, middle, e.entry_macro_edge, e.exit_macro_edge, e.path)
            for e in cell.flower.edges]
    return "\n".join(out) + "\n"
