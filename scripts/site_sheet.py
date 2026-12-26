"""Draw a site over many seeds and biomes on one sheet.

Most faults of a generator are plain in a contact sheet and in no
test. Every row is a biome and every column a seed::

    .venv/bin/python scripts/site_sheet.py wild --seeds 4 \
        --biomes forest,marsh -o debug/sheets/wild.png
    .venv/bin/python scripts/site_sheet.py clearing \
        --feature mushroom_ring -o debug/sheets/mushrooms.png
    .venv/bin/python scripts/site_sheet.py landmarks --seeds 2

The last has a row for each kind of landmark, in a land it is found in.

The sites are the ones the game would build: assembled, given the
ground of their land, and settled.
"""

from __future__ import annotations

import argparse
import inspect
import io
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import nhc_render
from PIL import Image, ImageDraw

from nhc.core.sub_hex_entry import _MACRO_TIER, _MINOR_TIER
from nhc.hexcrawl._features import FEATURE_BIOMES
from nhc.hexcrawl._flowers import _MINOR_POOLS, _RIVERSIDE, _ROADSIDE
from nhc.hexcrawl.model import Biome, HexFeatureType, MinorFeatureType
from nhc.rendering.ir_emitter import build_floor_ir
from nhc.sites.landmarks import LANDMARKS

MARGIN = 6


def _assemblers() -> dict:
    from nhc.sites import (
        campsite, clearing, den, graveyard, landmarks, orchard, sacred,
        wayside, wild,
    )

    return {
        "campsite": (campsite.assemble_campsite, "campsite"),
        "clearing": (clearing.assemble_clearing, "mushroom_ring"),
        "den": (den.assemble_den, "animal_den"),
        "graveyard": (graveyard.assemble_graveyard, "graveyard"),
        "landmark": (landmarks.assemble_landmark, "windmill"),
        "orchard": (orchard.assemble_orchard, "orchard"),
        "sacred": (sacred.assemble_sacred, "shrine"),
        "wayside": (wayside.assemble_wayside, "well"),
        "wild": (wild.assemble_wild, ""),
    }


def find_feature(word: str) -> HexFeatureType | MinorFeatureType:
    for kind in (MinorFeatureType, HexFeatureType):
        try:
            return kind(word)
        except ValueError:
            continue
    raise ValueError(f"unknown feature {word!r}")


def build(kind: str, seed: int, biome: Biome, feature: str = "",
          **more: object):
    """The site of a kind as the game would lay it out."""
    from nhc.sites._ground import lay_biome_ground

    assemblers = _assemblers()
    if kind not in assemblers:
        raise ValueError(f"unknown site kind {kind!r}; expected one of "
                         f"{', '.join(sorted(assemblers))}")
    assemble, usual = assemblers[kind]
    offered = {"biome": biome, **more}
    if usual:
        what = offered["feature"] = find_feature(feature or usual)
        tier = _MINOR_TIER.get(what) or _MACRO_TIER.get(what)
        if tier is not None:        # as large as the game makes it
            offered.setdefault("tier", tier)
    takes = inspect.signature(assemble).parameters
    site = assemble(f"sheet_{kind}_{biome.value}_{seed}",
                    random.Random(seed),
                    **{k: v for k, v in offered.items() if k in takes})
    lay_biome_ground(site.surface, biome)
    return site


def draw(site, scale: float) -> Image.Image:
    ir = bytes(build_floor_ir(site.surface, seed=7, site=site))
    return Image.open(io.BytesIO(
        nhc_render.ir_to_png(ir, scale))).convert("RGB")


def sheet(kind: str, biomes: list[Biome], seeds: range, *,
          feature: str = "", scale: float = 0.4,
          **more: object) -> Image.Image:
    rows = [[draw(build(kind, seed, biome, feature, **more), scale)
             for seed in seeds] for biome in biomes]
    w = max(i.width for row in rows for i in row) + MARGIN
    heights = [max(i.height for i in row) + MARGIN + 12 for row in rows]
    out = Image.new("RGB", (w * len(seeds), sum(heights)), "white")
    pen = ImageDraw.Draw(out)
    top = 0
    for biome, row, height in zip(biomes, rows, heights):
        for column, picture in enumerate(row):
            out.paste(picture, (column * w, top + 12))
            pen.text((column * w + 2, top), f"{biome.value} {seeds[column]}",
                     fill="black")
        top += height
    return out


def land_of(kind: MinorFeatureType | HexFeatureType) -> Biome:
    """A land where a landmark is found."""
    if kind in FEATURE_BIOMES:
        return FEATURE_BIOMES[kind][0]
    for pools in (_RIVERSIDE, _ROADSIDE, _MINOR_POOLS):
        for biome, kinds in pools.items():
            if kind in kinds and biome is not Biome.WATER:
                return biome
    raise ValueError(f"{kind.value} is found nowhere")


def landmark_sheet(kinds: list[MinorFeatureType], seeds: int,
                   side: int = 460) -> Image.Image:
    """A row for each kind, or with one seed a block of them all."""
    across = seeds if seeds > 1 else 4
    pictures = []
    for kind in kinds:
        biome = land_of(kind)
        for seed in range(seeds):
            picture = draw(build("landmark", seed, biome, kind.value), 1.0)
            picture.thumbnail((side, side))
            pictures.append((f"{kind.value} {biome.value} {seed}", picture))
    rows = -(-len(pictures) // across)
    high = max(p.height for _, p in pictures) + MARGIN + 12
    out = Image.new("RGB", (across * (side + MARGIN), rows * high), "white")
    pen = ImageDraw.Draw(out)
    for n, (name, picture) in enumerate(pictures):
        x, y = n % across * (side + MARGIN), n // across * high
        out.paste(picture, (x, y + 12))
        pen.text((x + 2, y), name, fill="black")
    return out


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="site_sheet", description=__doc__.split("\n")[0])
    parser.add_argument("kind")
    parser.add_argument("--biomes", default="",
                        help="comma-separated; default all the lands")
    parser.add_argument("--seeds", type=int, default=4)
    parser.add_argument("--feature", default="")
    parser.add_argument("--scale", type=float, default=0.4)
    parser.add_argument("--water", default="", help="river or lake")
    parser.add_argument("--road", action="store_true")
    parser.add_argument("-o", "--output", default="debug/sheets/sheet.png")
    args = parser.parse_args(argv)
    try:
        biomes = ([Biome(b) for b in args.biomes.split(",")] if args.biomes
                  else [b for b in Biome if b is not Biome.WATER])
        if args.kind == "landmarks":
            out = landmark_sheet(list(LANDMARKS), args.seeds)
        else:
            out = sheet(args.kind, biomes, range(args.seeds),
                        feature=args.feature, scale=args.scale,
                        water=args.water, road=args.road)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.save(path)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
