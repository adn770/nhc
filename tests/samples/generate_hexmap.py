#!/usr/bin/env python3
"""Generate sample hexcrawl map PNGs for visual inspection.

Usage:
    python -m tests.samples.generate_hexmap [--seed SEED]
    python -m tests.samples.generate_hexmap --seeds 1,2,3
    python -m tests.samples.generate_hexmap --seed 42 --flower 5,3

Draws hex maps (and optionally individual hex flowers) to debug/ with
the renderer the game uses, without running the game server.
"""

from __future__ import annotations

import argparse
import random
from collections import Counter
from pathlib import Path

import nhc_render

from nhc.hexcrawl._generator import generate_continental_world
from nhc.hexcrawl.coords import HexCoord
from nhc.hexcrawl.pack import load_pack
from nhc.rendering.hex_sheet import flower_sheet, world_sheet

PACK = (Path(__file__).resolve().parents[2]
        / "content" / "testland" / "pack.yaml")


def generate(
    outdir: Path, seeds: list[int], flower: HexCoord | None = None,
    scale: float = 2.0,
) -> list[Path]:
    """Draw the worlds of the seeds; return the files written."""
    outdir.mkdir(parents=True, exist_ok=True)
    pack = load_pack(PACK)
    written: list[Path] = []
    for seed in seeds:
        world = generate_continental_world(seed, pack)
        cells = world.cells.values()
        print(f"seed {seed}: {len(world.cells)} hexes, "
              f"{len(world.rivers)} rivers, {len(world.paths)} paths")
        print("  biomes:", dict(Counter(c.biome.value for c in cells)))
        print("  features:", dict(Counter(
            c.feature.value for c in cells if c.feature.value != "none")))
        sheets = {f"hexmap_seed{seed}.png": world_sheet(world)}
        if flower is not None:
            name = f"flower_seed{seed}_{flower.q}_{flower.r}.png"
            sheets[name] = flower_sheet(world, flower)
        for name, sheet in sheets.items():
            path = outdir / name
            path.write_bytes(nhc_render.hexmap_to_png(sheet, scale))
            print(f"  → {path}")
            written.append(path)
    return written


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--outdir", type=Path, default=Path("debug"),
                        help="output directory (default: debug/)")
    parser.add_argument("--seed", type=int, default=None,
                        help="single seed (default: random)")
    parser.add_argument("--seeds", type=str, default=None,
                        help="comma-separated seeds")
    parser.add_argument("--flower", type=str, default=None,
                        help="draw the flower at q,r (e.g. --flower 5,3)")
    parser.add_argument("--scale", type=float, default=2.0,
                        help="pixels to a unit (default: 2)")
    args = parser.parse_args(argv)
    if args.seeds:
        seeds = [int(s) for s in args.seeds.split(",")]
    elif args.seed is not None:
        seeds = [args.seed]
    else:
        seeds = [random.randrange(1 << 30)]
    flower = None
    if args.flower:
        q, r = args.flower.split(",")
        flower = HexCoord(int(q), int(r))
    generate(args.outdir, seeds, flower, args.scale)


if __name__ == "__main__":
    main()
