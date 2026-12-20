"""Work with place and region files from the command line.

::

    python -m nhc.authoring check  FILE
    python -m nhc.authoring draw   FILE [--level L] [--for players] [-o OUT]
    python -m nhc.authoring things [WORD] [--sheet FILE]
    python -m nhc.authoring freeze dungeon|cave|crypt --seed N [-o FILE]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import nhc_render

from nhc.authoring.compile import compile_level, compile_place
from nhc.authoring.draw import AUDIENCES, draw_level, to_png
from nhc.authoring.freeze import freeze
from nhc.authoring.place import TERRAINS, Place, load_place
from nhc.authoring.problems import PlaceError
from nhc.authoring.region import draw_region, is_region_file, load_region
from nhc.authoring.sheet import draw_sheet
from nhc.dungeon.furnish import FURNISHINGS
from nhc.dungeon.generator import GenerationParams
from nhc.dungeon.pipeline import generate_level
from nhc.rendering._ir_helpers import PADDING
from nhc.rendering._outline_helpers import DOOR_STYLES
from nhc.rendering.emit.fixture import STAIR_STYLES
from nhc.rendering.surfaces import FLOORS, GROUNDS, WALLS, WEAR
from nhc.rendering.things import GROUPS, THINGS


def _check(args: argparse.Namespace) -> int:
    if is_region_file(args.file):
        region = load_region(args.file)
        print(f"{region.id}: {region.columns} by {region.rows} hexes, "
              f"{len(region.places)} places")
        return 0
    place = load_place(args.file)
    for problem in place.warnings:
        print(f"{args.file}:{problem}")
    for compiled in compile_place(place, args.lang):
        level_id = compiled.spec.id
        for problem in compiled.problems:
            print(f"{args.file}:{problem}")
        level = compiled.level
        creatures = sum(e.entity_type == "creature" for e in level.entities)
        print(f"{level_id}: {len(level.rooms or compiled.labels)} rooms, "
              f"{len(compiled.spec.plan.doors)} doors, "
              f"{len(level.decor)} things, {creatures} creatures")
        for room in level.rooms:
            ways = [w or "out" for w in compiled.exits.get(room.id, [])]
            spec = compiled.spec.rooms.get(room.id)
            name = spec.name.in_language(args.lang) if spec else ""
            print(f"  {room.id:>3} {room.shape.type_name:<12}"
                  f"{name or '-':<28} → {', '.join(ways) or 'nowhere'}")
    return 0


def _outputs(args: argparse.Namespace, place: Place) -> list[tuple[str, Path]]:
    levels = [args.level] if args.level else list(place.levels)
    if args.level and args.level not in place.levels:
        raise SystemExit(f"no level is called {args.level}: "
                         f"{', '.join(place.levels)}")
    out = Path(args.out) if args.out else Path(args.file).with_suffix(".svg")
    if len(levels) == 1:
        return [(levels[0], out)]
    return [(l, out.with_name(f"{out.stem}-{l}{out.suffix}"))
            for l in levels]


def _draw_region(args: argparse.Namespace) -> int:
    region = load_region(args.file)
    out = Path(args.out) if args.out else Path(args.file).with_suffix(".svg")
    drawing = draw_region(region, args.audience, args.lang,
                          labels=not args.no_labels)
    if out.suffix == ".png":
        out.write_bytes(nhc_render.svg_to_png(drawing.svg))
    else:
        out.write_text(drawing.svg, encoding="utf-8")
    if args.json:
        out.with_suffix(".json").write_text(json.dumps({
            "width": drawing.width, "height": drawing.height,
            "hex": drawing.hex, "name": region.name.in_language(args.lang),
            "labels": [vars(label) for label in drawing.labels],
        }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(out)
    return 0


def _draw(args: argparse.Namespace) -> int:
    if is_region_file(args.file):
        return _draw_region(args)
    place = load_place(args.file)
    for level_id, out in _outputs(args, place):
        compiled = compile_level(place, level_id, args.lang)
        png = out.suffix == ".png"
        drawing = draw_level(
            compiled, audience=args.audience, seed=place.seed,
            labels=not (args.no_labels or png), scale=args.scale,
            ink=args.ink, grid=args.grid)
        if png:
            if args.no_labels:
                drawing.labels.clear()
            out.write_bytes(to_png(drawing))
        else:
            out.write_text(drawing.svg, encoding="utf-8")
        if args.json:
            square = drawing.square
            margin = PADDING * args.scale
            out.with_suffix(".json").write_text(json.dumps({
                "width": drawing.width, "height": drawing.height,
                "square": drawing.square,
                "name": compiled.spec.name.in_language(args.lang),
                "labels": [{"text": l.text, "x": l.x, "y": l.y,
                            "name": l.name.in_language(args.lang)}
                           for l in drawing.labels],
                "rooms": {r.id: [r.rect.x * square + margin,
                                 r.rect.y * square + margin,
                                 r.rect.width * square,
                                 r.rect.height * square]
                          for r in compiled.level.rooms},
            }, ensure_ascii=False, indent=1), encoding="utf-8")
        print(out)
    return 0


def _things(args: argparse.Namespace) -> int:
    if args.sheet:
        out = Path(args.sheet)
        svg = draw_sheet(args.lang, args.ink)
        if out.suffix == ".png":
            out.write_bytes(nhc_render.svg_to_png(svg))
        else:
            out.write_text(svg, encoding="utf-8")
        print(out)
        return 0
    word = (args.word or "").lower()
    if not word:
        for title, names in (
            ("floors", FLOORS), ("walls", (*WALLS, "cave")),
            ("wear", WEAR), ("doors", DOOR_STYLES),
            ("dressings", FURNISHINGS), ("stairs", STAIR_STYLES),
            ("ground", (*GROUNDS, *dict.fromkeys(TERRAINS.values()))),
        ):
            print(f"{title}: {', '.join(names)}\n")
    for group, ids in GROUPS.items():
        lines = [
            f"  {t:<18}{THINGS[t].names[args.lang]:<26}"
            f"{'long, deep' if THINGS[t].grows else ''}".rstrip()
            for t in ids
            if word in f"{t} {' '.join(THINGS[t].names.values())}".lower()]
        if lines:
            print(f"{group}:", *lines, sep="\n")
    return 0


def _freeze(args: argparse.Namespace) -> int:
    """Roll a level as the game would, and write it down."""
    params = GenerationParams(
        width=args.width, height=args.height, depth=args.depth,
        seed=args.seed, theme=args.theme, shape_variety=args.variety)
    text = freeze(generate_level(params), f"{args.theme}-{args.seed}",
                  args.seed)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(args.out)
    else:
        print(text, end="")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m nhc.authoring", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="say what is wrong")
    draw = commands.add_parser("draw", help="draw its levels")
    things = commands.add_parser("things", help="what can be asked for")
    for command in (check, draw):
        command.add_argument("file")
        command.add_argument("--lang", default="ca",
                             choices=("ca", "en", "es"))
    draw.add_argument("--level")
    draw.add_argument("--for", dest="audience", default="dm",
                      choices=AUDIENCES)
    draw.add_argument("-o", "--out", help=".svg or .png")
    draw.add_argument("--scale", type=float, default=1.0)
    draw.add_argument("--ink", action="store_true",
                      help="black and white, for print")
    draw.add_argument("--grid", default="", metavar="COLOUR",
                      help="a grid over what can be walked on")
    draw.add_argument("--no-labels", action="store_true")
    draw.add_argument("--json", action="store_true",
                      help="also write where the labels go")
    things.add_argument("word", nargs="?")
    things.add_argument("--sheet", metavar="FILE",
                        help="draw them all, as .svg")
    things.add_argument("--ink", action="store_true")
    things.add_argument("--lang", default="ca", choices=("ca", "en", "es"))
    roll = commands.add_parser("freeze", help="write down a random level")
    roll.add_argument("theme", choices=("dungeon", "crypt", "cave"))
    roll.add_argument("--seed", type=int, default=1)
    roll.add_argument("--depth", type=int, default=1)
    roll.add_argument("--width", type=int, default=60)
    roll.add_argument("--height", type=int, default=34)
    roll.add_argument("--variety", type=float, default=0.3,
                      help="how many rooms are not rectangles, 0 to 1")
    roll.add_argument("-o", "--out")
    args = parser.parse_args(argv)
    run = {"check": _check, "draw": _draw, "things": _things,
           "freeze": _freeze}[args.command]
    try:
        return run(args)
    except PlaceError as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
