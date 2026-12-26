"""Draw a picture of everything that the game can draw, and a page of it.

    .venv/bin/python scripts/gallery.py                     # all of it
    .venv/bin/python scripts/gallery.py --only walls,doors  # some sections
    .venv/bin/python scripts/gallery.py --places ~/maps     # and those places

What is in it comes from the lists of the game itself (``LANDMARKS``,
``SPECIAL_ROOMS``, ``THINGS``...), so that whatever is added to them
shows up here. A test sees to it that no list is left out. The words of
the page are in ``gallery_ca.yaml``.

The pictures go to ``debug/mostres/<section>/`` and the page is
``debug/mostres/index.html``.
"""

from __future__ import annotations

import argparse
import html
import io
import json
import os
import random
import math
import re
import sys
import traceback
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for folder in (ROOT, ROOT / "scripts"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import nhc_render
import room_sheet
import site_sheet
import yaml
from PIL import Image, ImageChops, ImageDraw

from nhc.authoring.compile import compile_place
from nhc.authoring.draw import draw_level
from nhc.authoring.outdoors import ENCLOSURES, ROOF_STYLES, ROOF_TILES
from nhc.authoring.place import load_place
from nhc.dungeon.bridges import BRIDGES
from nhc.dungeon.furnish import FURNISHINGS, PATTERNS, PAVED, furnish_room
from nhc.dungeon.scenes import SCENES
from nhc.dungeon.generator import GenerationParams
from nhc.dungeon.inlays import parse_inlay, parse_runs
from nhc.dungeon.model import (
    Decor, GroundPatch, Level, Rect, Room, StairLook, SurfaceType, Terrain,
    Tile,
)
from nhc.dungeon.pipeline import generate_level
from nhc.dungeon.shapes import KINDS
from nhc.dungeon.special_rooms import SPECIAL_ROOMS
from nhc.dungeon.templates import TEMPLATES
from nhc.dungeon.terrain import FEELINGS, THEME_PARAMS
from nhc.hexcrawl._features import FEATURE_BIOMES
from nhc.hexcrawl._flowers import _MINOR_POOLS, _RIVERSIDE, _ROADSIDE
from nhc.hexcrawl._generator import generate_continental_world
from nhc.hexcrawl.model import (
    Biome, HexFeatureType, MinorFeatureType, TimeOfDay,
)
from nhc.hexcrawl.pack import load_pack
from nhc.hexcrawl.weather import Sky, Weather
from nhc.i18n import init, t
from nhc.rendering._outline_helpers import DOOR_STYLES
from nhc.rendering.emit.fixture import STAIR_STYLES
from nhc.rendering.hex_sheet import flower_sheet, world_sheet
from nhc.rendering.ir_emitter import build_floor_ir
from nhc.rendering.surfaces import FLOORS, GROUNDS, RUNS, WALLS, WEAR
from nhc.rendering.things import GROUPS, THINGS
from nhc.sites import figures, landmarks
from nhc.sites._interiors import INTERIORS
from nhc.sites._lights import sky_msg
from nhc.sites._site import SITE_KINDS, assemble_site
from nhc.sites.landmarks import LANDMARKS
from nhc.sites.town import _SIZE_CLASSES

TEXTS = ROOT / "scripts" / "gallery_ca.yaml"
OUTPUT = ROOT / "debug" / "mostres"
LANG = "ca"
THUMB = 640             # px: what the page shows before it is opened
TRIM = 14               # px: the paper left about a picture
LANDS = [b for b in Biome if b is not Biome.WATER]
WORLDS = (42, 3, 11, 7, 19, 28)


@dataclass(frozen=True)
class Shot:
    """One picture: a function of this module, and what it is given."""

    draw: str
    args: tuple = ()
    note: str = ""
    sky: str = ""       # what the page lays over it: "rain midday"


@dataclass(frozen=True)
class Item:
    """One thing that the game can draw, in one picture or several."""

    section: str
    name: str
    shots: tuple[Shot, ...]
    title: str = ""     # else the page looks its name up

    def file(self, n: int) -> str:
        slug = re.sub(r"[^\w-]+", "-", self.name)
        return f"{self.section}/{slug}{f'-{n + 1}' if n else ''}.webp"


# ── how each kind of picture is drawn ────────────────────────

def _open(png: bytes) -> Image.Image:
    return Image.open(io.BytesIO(bytes(png))).convert("RGB")


def _render(level: Level, scale: float = 1.0, site=None,
            seed: int = 3) -> Image.Image:
    ir = bytes(build_floor_ir(level, seed=seed, site=site,
                              reveal_secrets=True))
    return _open(nhc_render.ir_to_png(ir, scale, doors=True))


def _trim(picture: Image.Image) -> Image.Image:
    """Without most of the paper round about."""
    paper = Image.new("RGB", picture.size, picture.getpixel((0, 0)))
    ink = ImageChops.difference(picture, paper).convert("L").point(
        lambda v: 255 if v > 6 else 0).getbbox()
    if ink is None:
        return picture
    return picture.crop((
        max(0, ink[0] - TRIM), max(0, ink[1] - TRIM),
        min(picture.width, ink[2] + TRIM),
        min(picture.height, ink[3] + TRIM)))


def _hexes(sheet: str, scale: float, layer: str = "land") -> Image.Image:
    return _open(nhc_render.hexmap_to_png(sheet, scale, layer))


@cache
def _world(seed: int):
    return generate_continental_world(
        seed, load_pack(ROOT / "content" / "testland" / "pack.yaml"))


def world(seed: int) -> Image.Image:
    return _hexes(world_sheet(_world(seed)), 2.0)


def world_fog(seed: int) -> Image.Image:
    """The land in the middle, and mist where nobody has been."""
    sheet = world_sheet(_world(seed))
    land = _hexes(sheet, 1.2)
    fog = Image.open(io.BytesIO(bytes(
        nhc_render.hexmap_to_png(sheet, 1.2, "fog")))).convert("RGBA")
    w, h = land.size
    clear = fog.getchannel("A")
    ImageDraw.Draw(clear).ellipse(
        (w * 0.25, h * 0.25, w * 0.6, h * 0.65), fill=0)
    land.paste(fog, (0, 0), clear)
    return land


def land(kind: str) -> Image.Image:
    hexes = "".join(
        f"hex {q} {r} {kind}\n" for q in range(-2, 3) for r in range(-2, 3)
        if abs(q + r) <= 2)
    return _hexes(f"hexmap world\nsize 36\nview 280 250 140 125\n"
                  f"seed {len(kind)}\n{hexes}", 2.0)


def mark(kind: str, more: int = 0) -> Image.Image:
    minor = kind in {m.value for m in MinorFeatureType} and (
        kind not in {m.value for m in HexFeatureType})
    where = _land_of_mark(kind)
    return _hexes(
        "hexmap world\nsize 62\nview 170 156 85 80\n"
        f"seed {nhc_render.hexmap_marks().index(kind) + 3 + more}\n"
        f"hex 0 0 {where} {'none ' if minor else ''}{kind}\n", 2.0)


# Seeds that show each look of the marks that have more than one.
MARK_SEEDS = {"volcano": (0, 1, 2), "crater": (0, 1)}


def _land_of_mark(kind: str) -> str:
    if kind in ("volcano", "crater"):
        return FEATURE_BIOMES[HexFeatureType(kind)][0].value
    for pools in (_RIVERSIDE, _ROADSIDE, _MINOR_POOLS):
        for biome, kinds in pools.items():
            if kind in {k.value for k in kinds} and biome in LANDS:
                return biome.value
    return "greenlands"


def mouth(where: str, water: int) -> Image.Image:
    """A river that comes down to the sea."""
    hexes = "".join(
        f"hex {q} {r} {'water' if q + 2 * r > 0 else where}\n"
        for q in range(-3, 4) for r in range(-3, 4))
    return _hexes(
        f"hexmap world\nsize 40\nview 130 110 65 45\nseed {water}\n{hexes}"
        f"way river 0 -1 0 3 {water}>{water}\n"
        f"way river 0 0 0 3 {water}>{water}\n", 6.0)


def flower(where: str, water: bool) -> Image.Image:
    """The first hex of that land with a river, or without."""
    for seed in (*WORLDS, 108):     # (one with a river through a swamp)
        for at, cell in sorted(
                _world(seed).cells.items(),
                key=lambda c: (c[1].feature is HexFeatureType.NONE,
                               c[0].q, c[0].r)):
            wet = any(e.type == "river" for e in cell.edges)
            if cell.biome.value == where and wet is water:
                return _hexes(flower_sheet(_world(seed), at), 1.2)
    raise ValueError(f"no world has {where} with water={water}")


def site(kind: str, seed: int, biome: str, size: str = "",
         mage: bool = False, scale: float = 0.8) -> Image.Image:
    out = assemble_site(kind, f"gallery_{kind}_{seed}", random.Random(seed),
                        size_class=size or None, biome=Biome(biome),
                        mage_variant=mage)
    return _render(out.surface, scale, out)


# Where a building of each use is found.
_HOUSED = {"barn": "farm", "keep-yard": "keep", "mage": "mage_residence",
           **dict.fromkeys(("inn", "shop", "stable", "training",
                            "residential"), "town")}


# What the sky does, and a place to see it over.
SKIES = {
    "rain midday": ("town", 3, "greenlands", "village"),
    "storm evening": ("wild", 2, "forest"),
    "fog morning": ("wild", 13, "marsh"),
    "snow midday": ("town", 5, "icelands", "village"),
    "blizzard midday": ("wild", 11, "mountain"),
    "dust midday": ("town", 7, "drylands", "village"),
    "ash evening": ("wild", 14, "deadlands"),
    "clear night": ("town", 19, "mountain", "town"),
    "clear night fireflies": ("farm", 4, "greenlands"),
    "clear night wisp": ("wild", 13, "swamp"),
}


def _under(sky: str):
    kind, seed, biome, *size = SKIES[sky]
    if kind == "wild":
        return site_sheet.build(kind, seed, Biome(biome), "")
    return assemble_site(kind, f"sky_{seed}", random.Random(seed),
                         biome=Biome(biome),
                         size_class=size[0] if size else None)


def under(sky: str) -> Image.Image:
    """The place alone: the sky is laid on it by the page, with what the
    game itself draws it with, since it moves."""
    out = _under(sky)
    return _render(out.surface, 1.0, out)


def _sky_data(sky: str) -> str:
    """What the page has to know to lay it, as the browser is told."""
    out = _under(sky)
    weather, hour, *more = sky.split()
    told = sky_msg(Sky(Weather(weather), TimeOfDay[hour.upper()],
                       Biome(SKIES[sky][2])), out)
    if hour == "night":
        told["fireflies"] = "fireflies" in more
    if "wisp" in more:
        told["wisp"] = [out.surface.width // 2, out.surface.height // 2]
    return json.dumps({"sky": told, "map": {
        "mapW": out.surface.width * 32 + 64,
        "mapH": out.surface.height * 32 + 64, "cellSize": 32,
        "padding": 32}})


def interior(use: str, floor: int) -> Image.Image:
    """A floor of the first building of a use that has so many."""
    from nhc.sites._interiors import use_of
    kind = _HOUSED.get(use, use)
    for seed in range(40):
        out = assemble_site(
            kind, f"inside_{seed}", random.Random(seed),
            size_class="town" if kind == "town" else None,
            biome=Biome.GREENLANDS)
        for building in out.buildings:
            tags = building.ground.rooms[0].tags
            found = next((r for r in ("inn", "shop", "stable", "training",
                                      "temple") if r in tags),
                         use_of(kind, building))
            if found == use and len(building.floors) > floor:
                level = building.floors[floor]
                return _render(level, 1.4, out)
    raise ValueError(f"no {use} has a floor {floor}")


def place(kind: str, seed: int, biome: str, feature: str = "",
          water: str = "", road: bool = False) -> Image.Image:
    """Open country, or a small place in it."""
    more = {"water": water, "road": road} if kind == "wild" else {}
    return site_sheet.draw(site_sheet.build(
        kind, seed, Biome(biome), feature, **more), 0.9)


def figure(name: str) -> Image.Image:
    """A great figure, cut into a hill or pressed into a field."""
    pressed = name in figures.PRESSED
    drawn = (figures.PRESSED if pressed else figures.CUT)[name]
    lay = figures.draw
    with mock.patch.object(landmarks, "CUT", {name: drawn}), \
            mock.patch.object(
                landmarks, "draw", lambda c, f, kind: lay(
                    c, f, "dry-grass" if pressed else kind)):
        for seed in range(12):
            out = site_sheet.build(
                "landmark", seed,
                Biome.GREENLANDS if pressed else Biome.HILLS, "hill_figure")
            if any(p.shape is not None for p in out.surface.patches):
                break
    return site_sheet.draw(out, 0.9)


def dungeon(theme: str, depth: int, seed: int, template: str = "",
            size: tuple[int, int] = (80, 40)) -> Image.Image:
    return _render(generate_level(GenerationParams(
        width=size[0], height=size[1], depth=depth, seed=seed, theme=theme,
        shape_variety=0.5, special_rooms=0.4, template=template or None)))


def feeling(name: str) -> Image.Image:
    """The first floor that turned out so."""
    for seed in range(400):
        level = generate_level(GenerationParams(
            width=80, height=40, depth=4, seed=seed, shape_variety=0.4))
        if level.metadata.feeling == name:
            return _render(level)
    raise ValueError(f"no floor is {name}")


def special(name: str, nth: int) -> Image.Image:
    return room_sheet.rooms(name, nth + 1)[nth]


def _chamber(w: int, h: int, *, theme: str = "dungeon", outdoors: bool = False,
             **room: object) -> tuple[Level, Room]:
    """A room, or a field, with nothing in it."""
    level = Level.create_empty("gallery", "gallery", 1, w + 2, h + 2)
    level.metadata.theme = theme
    level.metadata.prerevealed = outdoors
    level.metadata.litter = "stones"   # no skulls beside the beds
    out = Room(id="1", rect=Rect(1, 1, w, h), **room)
    for x in range(w + 2):
        for y in range(h + 2):
            inside = 0 < x <= w and 0 < y <= h
            if outdoors:
                level.set_tile(x, y, Tile(
                    Terrain.GRASS, surface_type=SurfaceType.FIELD))
            else:
                level.set_tile(x, y, Tile(
                    Terrain.FLOOR if inside else Terrain.WALL))
    if not outdoors:
        level.rooms = [out]
    return level, out


def _plate(level: Level, scale: float) -> Image.Image:
    """A chamber with its walls, and nothing of the rock about it."""
    cell = 32 * scale
    return _render(level, scale).crop((
        round(1.6 * cell), round(1.6 * cell),
        round((level.width + 0.4) * cell),
        round((level.height + 0.4) * cell)))


def room(kind: str, seed: int) -> Image.Image:
    """A room with the furniture and the floor of its kind."""
    floor = PAVED.get(kind, ("flagstone",))
    level, out = _chamber(12, 10, tags=[kind],
                          floor=floor[seed % len(floor)])
    furnish_room(level, out, kind, random.Random(seed))
    return _plate(level, 1.4)


def terrain(name: str) -> Image.Image:
    """What a floor may have for ground, in the middle of a cave."""
    level, out = _chamber(14, 9, theme="cave", floor="cave")
    for x, y in out.floor_tiles():
        if ((x - 7.5) / 5.4) ** 2 + ((y - 5) / 3.2) ** 2 <= 1:
            level.set_tile(x, y, Tile(Terrain[name.upper()]))
    level.metadata.soft_shores = True
    return _plate(level, 1.4)


def litter(name: str) -> Image.Image:
    """What lies about on a floor of each theme."""
    level, _ = _chamber(16, 11, theme=name)
    level.metadata.litter = ""
    return _plate(level, 1.4)


_OUTLINES = {
    "circle": "circle 8", "ellipse": "ellipse 9x5", "rect": "rect 8x5",
    "hexagon": "hexagon 8", "octagon": "octagon 8", "ring": "ring 9 5",
    "wedge": "wedge 9 at 5.5:5.5 from 30 to 150",
    "star": "star 5 9 4", "gear": "gear 12 9 7", "flower": "flower 6 9",
    "crescent": "crescent 9", "spiral": "spiral 1.2 9 1.5",
    "triangle": "triangle 9", "cross": "cross 9 3", "arch": "arch 6x8",
    "lens": "lens 9x5", "heart": "heart 9", "drop": "drop 6",
    "polygon": "polygon 1.5:2 9:1.5 7:5 9.5:9 2:8.5 4:5",
    "blob": "blob 1.5:3 6:1.5 9.5:4 8:9 3:8.5",
    "tube": "tube 1.4 curved through 1.6:3 5:8 9.4:3",
}


def outline(kind: str) -> Image.Image:
    words = _OUTLINES[kind]
    if ":" not in words:
        words += " at 5.5:5.5"
    level, _ = _chamber(9, 9, floor="flagstone", wear=())
    level.inlays = [parse_inlay(f"mosaic {words}")]
    level.runs = parse_runs(f"groove along {words}")
    return _plate(level, 1.3)


def pattern(name: str) -> Image.Image:
    level, _ = _chamber(9, 9, floor="flagstone", wear=())
    size = {"d": 7, "m": 5, "s": 2.6, "w": 7, "h": 7, "at": "at 5.5:5.5"}
    words, lines = PATTERNS[name]
    level.inlays = [parse_inlay("opus-romano " + words.format(**size))]
    for line in lines:
        level.runs += parse_runs(line.format(**size))
    return _plate(level, 1.3)


def paving(name: str) -> Image.Image:
    level, _ = _chamber(8, 6, floor=name)
    return _plate(level, 1.6)


def ground(name: str) -> Image.Image:
    """Open ground, as it lies on other ground."""
    level, _ = _chamber(11, 8, outdoors=True)
    level.patches = [GroundPatch(name, {
        (x, y) for x in range(1, 12) for y in range(1, 9)
        if ((x - 6) / 4.8) ** 2 + ((y - 4.5) / 3.6) ** 2 <= 1})]
    return _plate(level, 1.3)


def wall(name: str) -> Image.Image:
    """A house whose outer wall is of that kind."""
    return _authored(f"""
        place: walls
        seed: 4
        deck: {{hull: rect 9x7 at 6:5 round 1, walls: {name}}}
        rooms:
          1: {{shape: rect 8x6 at 6:5 round 0.6, floor: flagstone}}
        """, 1.6)


def door(style: str) -> Image.Image:
    """Between two rooms; a window looks out."""
    way = "1-out window" if style == "window" else f"1-2 {style}"
    return _authored(f"""
        place: doors
        seed: 4
        deck: {{hull: rect 10x6 at 6:4, walls: stone, bulk: brick}}
        rooms:
          1: {{shape: rect 4x4 at 4:4, floor: flagstone}}
          2: {{shape: rect 4x4 at 8:4, floor: flagstone}}
        ways: [{way}]
        """, 2.0)


def stairs(style: str, up: bool) -> Image.Image:
    level, _ = _chamber(5, 4, floor="flagstone", wear=())
    level.set_tile(3, 2, Tile(
        Terrain.FLOOR, feature="stairs_up" if up else "stairs_down"))
    level.stair_looks[(3, 2)] = StairLook(style, size=1.6)
    return _plate(level, 2.0)


def run(kind: str) -> Image.Image:
    level, _ = _chamber(11, 5, floor="flagstone", wear=())
    level.runs = parse_runs(
        f"{kind} curved through 1.3:4.6 4.4:1.8 8:5 11.6:1.6")
    return _plate(level, 1.4)


def wear(name: str) -> Image.Image:
    # On wood, where what is white and what is dark can both be seen.
    level, _ = _chamber(6, 5, floor="oak", wear=(name,))
    return _plate(level, 2.6)


def roof(tiles: str, style: str) -> Image.Image:
    """Houses of that roof: an oblong one and a square one, and one with a
    corner if it is of gables, as only those turn it."""
    corner = "====" if style == "gable" else "...."
    longer = "=====" if style == "gable" else "....."
    third = f"3: {{roof: {tiles} {style}}}" if style == "gable" else ""
    return _authored(f"""
        place: roofs
        seed: 4
        outdoors: {{ground: grass}}
        plan: |
          .....................
          ..=======............
          ..===1===...=====....
          ..=======...=====....
          ............==2==....
          ..{corner}......=====....
          ..{corner}......=====....
          ..{corner.replace("====", "==3=")}{longer}..........
          ..{corner}{longer}..........
          .....................
        buildings:
          1: {{roof: {tiles} {style}}}
          2: {{roof: {tiles} {style}}}
          {third}
        """, 0.9)


def enclosure(kind: str) -> Image.Image:
    dots = "\n".join(["          " + "." * 22] * 14)
    return _authored(f"""
        place: walled
        seed: 4
        outdoors:
          ground: grass
          enclosure: {{is: {kind}, around: [3:3, 19:3, 19:11, 3:11]}}
        plan: |
{dots}
        """, 0.9)


def _authored(text: str, scale: float) -> Image.Image:
    import tempfile
    import textwrap
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "place.yaml"
        path.write_text(textwrap.dedent(text))
        return authored(str(path), 0, scale)


def authored(path: str, nth: int, scale: float = 1.0) -> Image.Image:
    level = compile_place(load_place(Path(path)), LANG)[nth]
    return _open(nhc_render.svg_to_png(
        draw_level(level, scale=scale, labels=False).svg))


# Drawn over more squares than the one they stand on.
BROAD = {"well": 2, "square-well": 2, "tree": 2}


def pair(name: str, outdoors: bool) -> Level:
    """A thing from near, and turned and smaller beside it."""
    span = THINGS[name].span
    own = max(span, BROAD.get(name, 1))
    near, far = (1.6, 1.0) if own > 1 else (
        2.0 if THINGS[name].spills else 2.6, 1.4)
    wide, less = (math.ceil(own * k) + (own > 1) for k in (near, far))
    level, _ = _chamber(wide + less + 1, max(4, wide), outdoors=outdoors,
                        floor="ashlar", wear=())

    def middle(first: int, squares: int) -> tuple[int, float]:
        """The middle of some squares: things are placed by theirs."""
        at = first + squares / 2 - 0.5
        return int(at), at - int(at)

    for first, squares, size, facing in (
            (1, wide, near, "south"), (wide + 2, less, far, "east")):
        x, dx = middle(first, squares)
        y, dy = middle(1, level.height - 2)
        level.decor.append(Decor(name, x, y, dx=dx, dy=dy, size=size,
                                 facing=facing))
    return level


def thing(name: str, outdoors: bool) -> Image.Image:
    return _plate(pair(name, outdoors), 1.6)


def bridge(name: str) -> Image.Image:
    """Over a stream, broad and narrow."""
    level, _ = _chamber(17, 8, outdoors=True)
    for x in range(19):
        for y in range(3, 7):
            level.set_tile(x, y, Tile(
                Terrain.WATER, surface_type=SurfaceType.FIELD))
    level.decor = [
        Decor(name, 7, 4, dx=0.5, dy=0.5, facing="east", long=6, deep=2),
        Decor(name, 11, 4, dy=0.5, facing="east", long=6)]
    # Without the ends of the stream, which is cut there.
    picture = _plate(level, 2.0)
    return picture.crop((230, 0, picture.width - 230, picture.height))


# On paper of their own, washed to its edges.
HEX_MAPS = frozenset({"world", "world_fog", "land", "mark", "mouth",
                      "flower"})
# What takes seconds, not tenths: a slow test draws them.
SLOW = frozenset({"world", "world_fog", "interior", "feeling"})


# ── what there is to draw ────────────────────────────────────

def _lands_of(kind: MinorFeatureType | HexFeatureType) -> list[Biome]:
    """The lands where a landmark is found."""
    if kind in FEATURE_BIOMES:
        return list(FEATURE_BIOMES[kind])
    out = [b for pools in (_RIVERSIDE, _ROADSIDE, _MINOR_POOLS)
           for b, kinds in pools.items() if kind in kinds and b in LANDS]
    return list(dict.fromkeys(out))


def _seeds(draw: str, args: tuple, lands: list[Biome], many: int,
           rest: tuple = ()) -> tuple[Shot, ...]:
    """A shot for each seed, each in another land if there are."""
    picked = [lands[n * max(1, len(lands) // many) % len(lands)].value
              for n in range(many)]
    return tuple(Shot(draw, (*args, seed, b, *rest), f"land:{b}")
                 for seed, b in enumerate(picked, 1))


def _places() -> list[Item]:
    """The small places that are not landmarks."""
    from nhc.core.sub_hex_entry import _MACRO_KIND, _MINOR_KIND
    out = []
    known = site_sheet._assemblers()
    for kind, where in [*_MACRO_KIND.items(), *_MINOR_KIND.items()]:
        if where in known and kind not in LANDMARKS:
            lands = [Biome.FOREST, Biome.HILLS, Biome.DRYLANDS] if (
                where != "orchard") else [
                Biome.GREENLANDS, Biome.HILLS, Biome.FOREST]
            out.append(Item("places", kind.value, _seeds(
                "place", (where,), lands, 3, (kind.value,))))
    return out


def catalogue(places: Path | None = None) -> list[Item]:
    """All that the gallery shows, in the order of the page."""
    out = [
        *(Item("worlds", str(s), (Shot("world", (s,)),)) for s in WORLDS),
        Item("worlds", "fog", (Shot("world_fog", (WORLDS[0],)),)),
        *(Item("lands", k, (Shot("land", (k,)),))
          for k in nhc_render.hexmap_lands()),
        *(Item("marks", k, tuple(
            Shot("mark", (k, n)) for n in MARK_SEEDS.get(k, (0,))))
          for k in nhc_render.hexmap_marks()),
        *(Item("mouths", f"{k}-{w}", (Shot("mouth", (k, w)),))
          for k, w in (("greenlands", 1), ("forest", 2), ("hills", 3),
                       ("mountain", 5), ("icelands", 4), ("marsh", 6),
                       ("sandlands", 8), ("drylands", 12))),
        *(Item("flowers", b.value, tuple(
            Shot("flower", (b.value, wet), "river" if wet else "")
            for wet in (False, True))) for b in LANDS),
        *(Item("wild", b.value, tuple(
            Shot("place", ("wild", seed + 10 * n, b.value, "", water, road),
                 note)
            for seed, water, road, note in (
                (1, "", False, ""), (2, "river", False, "river"),
                (3, "lake", False, "lake"), (4, "", True, "road"))))
          for n, b in enumerate(LANDS)),
        *(Item("towns", size, tuple(
            Shot("site", ("town", seed, b, size, False, 0.6), f"land:{b}")
            for seed, b in ((4, "greenlands"), (7, "drylands"),
                            (19, "mountain")))) for size in _SIZE_CLASSES),
        Item("towns", "village-lands", tuple(
            Shot("site", ("town", 5, b.value, "village", False, 0.6),
                 f"land:{b.value}") for b in LANDS)),
        *(Item("sky", sky, (Shot("under", (sky,), sky=sky),))
          for sky in SKIES),
        *(Item("houses", k, tuple(
            Shot("site", (k, seed, b), f"land:{b}")
            for seed, b in ((4, "greenlands"), (5, "forest"),
                            (6, "hills"), (8, "icelands"))))
          for k in SITE_KINDS if k != "town"),
        *(Item("houses", f"{k}-mage", tuple(
            Shot("site", (k, seed, "greenlands", "", True))
            for seed in (4, 5))) for k in ("tower", "mansion")),
        *(Item("interiors", use, tuple(
            Shot("interior", (use, n), f"floor:{n}")
            for n in range(1 if use in ONE_FLOOR else len(floors))))
          for use, floors in INTERIORS.items()),
        *_places(),
        *(Item("landmarks", k.value, _seeds(
            "place", ("landmark",), _lands_of(k), 3, (k.value,)))
          for k in LANDMARKS),
        *(Item("figures", k, (Shot("figure", (k,)),))
          for k in (*figures.CUT, *figures.PRESSED)),
        *(Item("floors", k, tuple(
            Shot("dungeon", (k, _DEPTHS.get(k, 3), seed), "")
            for seed in (4, 9))) for k in THEME_PARAMS),
        *(Item("floors", k, tuple(
            Shot("dungeon", (tpl.theme, 3, seed, k), "")
            for seed in (4, 9))) for k, tpl in TEMPLATES.items()),
        *(Item("floors", k, (Shot("feeling", (k,)),))
          for k in FEELINGS if k != "normal"),
        *(Item("special", k, tuple(
            Shot("special", (k, n)) for n in range(2)))
          for k in SPECIAL_ROOMS),
        *(Item("rooms", k, tuple(Shot("room", (k, s)) for s in (0, 1)))
          for k in FURNISHINGS),
        *(Item("scenes", k, tuple(Shot("room", (k, s)) for s in (0, 1)))
          for k in SCENES),
        *(Item("terrains", k, (Shot("terrain", (k,)),))
          for k in ("water", "grass", "lava", "chasm")),
        *(Item("terrains", f"litter-{k}", (Shot("litter", (k,)),))
          for k in ("dungeon", "crypt", "cave", "abyss")),
        *(Item("outlines", k, (Shot("outline", (k,)),)) for k in KINDS),
        *(Item("patterns", k, (Shot("pattern", (k,)),)) for k in PATTERNS),
        *(Item("paving", k, (Shot("paving", (k,)),)) for k in FLOORS),
        *(Item("grounds", k, (Shot("ground", (k,)),)) for k in GROUNDS),
        *(Item("wear", k, (Shot("wear", (k,)),)) for k in WEAR),
        *(Item("runs", k, (Shot("run", (k,)),)) for k in RUNS),
        *(Item("walls", k, (Shot("wall", (k,)),)) for k in WALLS),
        *(Item("doors", k, (Shot("door", (k,)),)) for k in DOOR_STYLES),
        *(Item("stairs", k, tuple(
            Shot("stairs", (k, up), "up" if up else "down")
            for up in (True, False))) for k in STAIR_STYLES),
        *(Item("roofs", k, tuple(
            Shot("roof", (k, style), f"roof:{style}")
            for style in ROOF_STYLES)) for k in ROOF_TILES),
        *(Item("roofs", k, (Shot("enclosure", (k,)),)) for k in ENCLOSURES),
        *(Item(f"things-{n}", k, (
            Shot("bridge", (k,)) if k in BRIDGES
            else Shot("thing", (k, group in OUTDOORS)),),
               THINGS[k].names[LANG])
          for n, (group, own) in enumerate(GROUPS.items(), 1)
          for k in own),
    ]
    for path in [*sorted((ROOT / "content" / "examples").glob("*.yaml")),
                 *(sorted(places.glob("*.yaml")) if places else ())]:
        out += _written(path)
    return out


# How deep each theme is met.
_DEPTHS = {"crypt": 6, "cave": 10, "castle": 14, "abyss": 18,
           "fungal_cavern": 3, "lava_chamber": 4, "underground_lake": 5}


# What never has another floor, though it could be furnished.
ONE_FLOOR = frozenset({"cottage", "temple"})
# The groups of things that are met under the sky.
OUTDOORS = frozenset({"Remains and growth", "Camp, farm and shore",
                      "Landmarks", "Marks on the map"})


def _written(path: Path) -> list[Item]:
    """A place that somebody wrote, a picture for each of its levels."""
    try:
        spec = load_place(path)
    except ValueError:
        return []           # a region of places, or not a place at all
    return [Item("written", path.stem, tuple(
        Shot("authored", (str(path), n), level.name.in_language(LANG))
        for n, level in enumerate(spec.levels.values())),
        spec.name.in_language(LANG) or path.stem)]


# ── the words ────────────────────────────────────────────────

@cache
def _texts() -> dict:
    init(LANG)
    return yaml.safe_load(TEXTS.read_text())


def _said(name: str, outdoors: bool = False) -> str:
    """What a thing is called, by the page or by the game: a mine on the
    map is not the room of the same name."""
    words = _texts()["words"]
    if name in words and not outdoors:
        return words[name]
    for key in (f"hex.feature.{name}", f"hex.minor.{name}",
                f"hex.biome.{name}", f"special_room.{name}.name"):
        said = t(key)
        if said != key:
            return said
    if name in words:
        return words[name]
    if name in GROUNDS:
        return GROUNDS[name][0]
    return name.replace("procedural:", "").replace("-", " ").replace("_", " ")


# Sections whose things go by the name that the map gives them.
ON_THE_MAP = frozenset({"lands", "marks", "flowers", "wild", "houses",
                        "places", "landmarks"})


def _title(item: Item) -> str:
    said = item.title or _said(item.name, item.section in ON_THE_MAP)
    if item.section == "worlds" and item.name.isdigit():
        said = f"{_said('world')} {item.name}"
    if item.section == "mouths":
        said = _said(item.name.rpartition("-")[0], True)
    return said[:1].upper() + said[1:]


def _note(note: str) -> str:
    kind, _, name = note.rpartition(":")
    if kind == "floor":
        return _texts()["words"][f"floor-{name}"]
    return _said(name, kind == "land") if name else ""


# ── the page ─────────────────────────────────────────────────

def _page(items: list[Item]) -> str:
    texts = _texts()
    sections: dict[str, list[Item]] = {}
    for item in items:
        sections.setdefault(item.section, []).append(item)
    index, body, group = [], [], ""
    for name, text in texts["sections"].items():
        if name not in sections:
            continue
        own = sections[name]
        if text["group"] != group:
            group = text["group"]
            index.append(f"<h2>{html.escape(group)}</h2>")
        index.append(f'<a href="#{name}">{html.escape(text["title"])}'
                     f"<span>{len(own)}</span></a>")
        cards = "".join(_card(item) for item in own)
        body.append(
            f'<section id="{name}"><h2>{html.escape(text["title"])}</h2>'
            f'<p>{html.escape(text.get("text", ""))}</p>'
            f'<div class="cards {text["size"]}">{cards}</div></section>')
    pictures = sum(len(i.shots) for i in items)
    words = {**texts["page"], "count": texts["page"]["count"].format(
        things=len(items), pictures=pictures)}
    out = (ROOT / "scripts" / "gallery.html").read_text()
    web = ROOT / "nhc" / "web" / "static"
    for name in ("css/sky.css", "js/fog_texture.js", "js/sky.js"):
        out = out.replace("{{" + name + "}}", (web / name).read_text())
    for key, said in words.items():
        out = out.replace("{{" + key + "}}", html.escape(said))
    return out.replace("{{lang}}", LANG).replace(
        "{{index}}", "".join(index)).replace("{{body}}", "\n".join(body))


def _card(item: Item) -> str:
    title = _title(item)
    shots = []
    for n, shot in enumerate(item.shots):
        note = _note(shot.note)
        full = f"{title} · {note}" if note else title
        file = item.file(n)
        sky = (f' data-sky="{html.escape(_sky_data(shot.sky))}"'
               if shot.sky else "")
        shots.append(
            f'<a href="{file}" data-title="{html.escape(full)}"{sky}>'
            f'<img loading="lazy" src="{_thumb(file)}" '
            f'alt="{html.escape(full)}">'
            + (f"<small>{html.escape(note)}</small>" if note else "")
            + "</a>")
    find = html.escape(f"{title} {item.name}".lower())
    return (f'<figure data-find="{find}" data-n="{min(len(shots), 4)}">'
            f'<div class="shots">{"".join(shots)}</div>'
            f"<figcaption>{html.escape(title)}</figcaption></figure>")


def _thumb(file: str) -> str:
    return file.replace("/", "/thumbs/", 1)


# ── making it ────────────────────────────────────────────────

def shoot(shot: Shot) -> Image.Image:
    picture = globals()[shot.draw](*shot.args)
    # The sky is laid by the squares of the whole picture.
    whole = shot.draw in HEX_MAPS or shot.sky
    return picture if whole else _trim(picture)


def _save(task: tuple[Shot, Path, str]) -> str:
    """Draw one and save it; what went wrong, if it did."""
    shot, folder, file = task
    try:
        init(LANG)
        picture = shoot(shot)
        path, small = folder / file, folder / _thumb(file)
        small.parent.mkdir(parents=True, exist_ok=True)
        picture.save(path, quality=90, method=3)
        picture.thumbnail((THUMB, THUMB))
        picture.save(small, quality=85, method=3)
    except Exception:       # one bad picture must not stop the others
        return f"{file}: {traceback.format_exc(limit=-3)}"
    return ""


def make(items: list[Item], folder: Path, jobs: int = 0,
         tidy: bool = False) -> list[str]:
    """Draw them and write the page; returns what could not be drawn."""
    tasks = [(shot, folder, item.file(n)) for item in items
             for n, shot in enumerate(item.shots)]
    jobs = jobs or max(1, (os.cpu_count() or 2) // 2)
    if jobs == 1:
        said = [_save(task) for task in tasks]
    else:
        with ProcessPoolExecutor(jobs) as pool:
            said = list(pool.map(_save, tasks, chunksize=4))
    if tidy:
        _tidy(folder, {file for _, _, file in tasks})
    failed = [s for s in said if s]
    (folder / "index.html").write_text(_page(items))
    return failed


def _tidy(folder: Path, kept: set[str]) -> None:
    """Take away the pictures of what is not drawn any more."""
    kept = kept | {_thumb(f) for f in kept}
    for path in folder.glob("**/*.webp"):
        if path.relative_to(folder).as_posix() not in kept:
            path.unlink()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="gallery", description=__doc__.split("\n")[0])
    parser.add_argument("--only", default="",
                        help="comma-separated sections to draw again")
    parser.add_argument("--places", type=Path,
                        help="a folder of authored places to show as well")
    parser.add_argument("--jobs", type=int, default=0)
    parser.add_argument("-o", "--output", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    items = catalogue(args.places and args.places.expanduser())
    known = {i.section for i in items}
    only = set(filter(None, args.only.split(",")))
    if only - known:
        print(f"error: no section is called {', '.join(sorted(only - known))}"
              f"; there are {', '.join(sorted(known))}", file=sys.stderr)
        return 2
    drawn = [i for i in items if not only or i.section in only]
    args.output.mkdir(parents=True, exist_ok=True)
    failed = make(drawn, args.output, args.jobs, tidy=not only)
    if only:                # the page is of all of them, drawn before
        (args.output / "index.html").write_text(_page(items))
    print(f"{len(drawn)} things, {sum(len(i.shots) for i in drawn)} pictures"
          f" in {args.output}")
    for said in failed:
        print(said, file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
