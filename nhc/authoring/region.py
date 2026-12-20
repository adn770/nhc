"""Regions: the land about the places, by hexes, and its map in ink.

A region is a text plan of one letter to the hex, with its ways and its
places named by the hex they are in::

    region: vall
    hex: {miles: 6}
    plan: |
      m m h
      f g h
    places:
      vila: {at: 0202, name: Vila, number: 1, is: town}
      fonda: {at: 0202 south, name: Fonda, number: 2, is: inn}
    rivers: [0201 0202 west]
    roads: [0202 0202 south]

Hexes are flat-topped, as in the game, and every second column stands
half a hex lower. ``0203`` is the second column, third row; a side after
it moves a point towards that side.
"""

from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from typing import Any, Callable

from nhc.authoring.place import Words, _Reader
from nhc.authoring.problems import PlaceError
from nhc.authoring.source import Map, Text, read

# The land by its letter; the names are those of ``hexcrawl.model.Biome``,
# but for the vineyard, which is for small grounds.
LAND: dict[str, str] = {
    "g": "greenlands", "f": "forest", "h": "hills", "m": "mountain",
    "s": "swamp", "r": "marsh", "w": "water", "d": "drylands",
    "x": "deadlands", "a": "sandlands", "i": "icelands",
    "v": "vineyard",
}
SIDES: dict[str, tuple[float, float]] = {
    "north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}
UNITS: dict[str, dict[str, str]] = {
    "miles": {"ca": "milles", "es": "millas", "en": "miles"},
    "feet": {"ca": "peus", "es": "pies", "en": "feet"}}
SHIFT = 0.3             # of a hex's height: how far a side moves a point
SIZE = 40.0             # from the centre of a hex to its corners
ROOT3 = math.sqrt(3)
MARGIN = 14.0
INK, GREY, PALE = "#000000", "#555555", "#aaaaaa"

Point = tuple[float, float]


@dataclass
class Spot:
    column: int
    row: int
    side: str = ""


@dataclass
class Landmark:
    id: str
    at: Spot
    name: Words = field(default_factory=Words)
    number: int = 0
    mark: str = "town"
    known: bool = True      # to the players
    label: str = "south"    # the side of the mark its name is on


@dataclass
class Region:
    id: str
    name: Words = field(default_factory=Words)
    miles: int = 6          # across a hex, or feet: see ``unit``
    unit: str = "miles"
    seed: int = 0
    columns: int = 0
    rows: int = 0
    first: int = 1          # the number of the column at the left
    terrain: dict[tuple[int, int], str] = field(default_factory=dict)
    places: list[Landmark] = field(default_factory=list)
    rivers: list[list[Spot]] = field(default_factory=list)
    roads: list[list[Spot]] = field(default_factory=list)


@dataclass
class RegionLabel:
    text: str
    x: float
    y: float
    kind: str               # "number", "name" or "scale"
    anchor: str = "middle"  # "start", "middle", "end"


@dataclass
class RegionDrawing:
    svg: str
    width: float
    height: float
    hex: float              # the height of a hex
    labels: list[RegionLabel]


# ── reading ──────────────────────────────────────────────────

def is_region_file(path: str | Path) -> bool:
    text = Path(path).read_text(encoding="utf-8")
    return re.search(r"(?m)^region:", text) is not None


def load_region(path: str | Path) -> Region:
    return parse_region(Path(path).read_text(encoding="utf-8"), str(path))


def parse_region(text: str, source: str = "") -> Region:
    data = read(text, source)
    r = _Reader()
    r.keys(data, ("region", "name", "seed", "hex", "first", "plan", "places",
                  "rivers", "roads"), "a region")
    region = Region(str(data.get("region") or ""),
                    r.words(data.get("name"), "a name"))
    if "seed" in data:
        region.seed = r.number(data["seed"], "the seed")
    if "hex" in data:
        size = r.keys(data["hex"], UNITS, "the hex")
        if len(size) > 1:
            r.wrong(data["hex"], "a hex is measured in miles or in feet")
        for unit in size:
            region.unit = str(unit)
            region.miles = r.number(size[unit], str(unit), 1)
    if "first" in data:
        region.first = r.number(data["first"], "the first column", 0)
    if "plan" in data:
        _plan(r, region, data["plan"])
    else:
        r.wrong(data, "a region needs a plan")
    numbers: set[int] = set()
    places = data.get("places")
    if places is not None:
        for key, value in (places.items() if isinstance(places, Map)
                           else r.keys(places, (), "places").items()):
            place = _landmark(r, region, key, value)
            if place.number and place.number in numbers:
                r.wrong(key, f"{place.number} is already another place")
            numbers.add(place.number)
            region.places.append(place)
    for name in ("rivers", "roads"):
        getattr(region, name).extend(
            _way(r, region, way) for way in r.listed(data.get(name)))
    if r.problems:
        raise PlaceError(sorted(
            dict.fromkeys(r.problems), key=lambda p: (p.line, p.column)),
            source)
    return region


def _plan(r: _Reader, region: Region, plan: Any) -> None:
    rows = [line.replace(" ", "")
            for line in r.text(plan, "the plan").split("\n") if line.strip()]
    region.rows, region.columns = len(rows), max(map(len, rows), default=0)
    for j, row in enumerate(rows, 1):
        if len(row) != region.columns:
            r.wrong(plan, f"row {j} has {len(row)} hexes, and others have "
                    f"{region.columns} hexes")
        for i, letter in enumerate(row, region.first):
            if letter not in LAND:
                r.wrong(plan, f'row {j}: no land has the letter "{letter}"')
                continue
            region.terrain[i, j] = LAND[letter]


def _spot(r: _Reader, region: Region, at: Any, words: list[str]) -> Spot:
    code = words[0] if words else ""
    if not re.fullmatch(r"\d{4}", code):
        r.wrong(at, f'"{code}": a hex is four digits, column and row: 0203')
        return Spot(1, 1)
    spot = Spot(int(code[:2]), int(code[2:]))
    if not (0 <= spot.column - region.first < region.columns
            and 1 <= spot.row <= region.rows):
        r.wrong(at, f"{code} is not on the map")
    if len(words) > 1:
        spot.side = words[1]
        if words[1] not in SIDES or len(words) > 2:
            r.wrong(at, f'no side is called "{" ".join(words[1:])}"')
            spot.side = ""
    return spot


def _way(r: _Reader, region: Region, way: Any) -> list[Spot]:
    """``0201 0202 west, 0203``: the hexes it goes through."""
    points: list[list[str]] = []
    for word in r.text(way, "a way").replace(",", " ").split():
        if word[:1].isdigit() or not points:
            points.append([word])
        else:
            points[-1].append(word)
    if len(points) < 2:
        r.wrong(way, "a way goes through two points or more")
    return [_spot(r, region, way, p) for p in points]


def _landmark(r: _Reader, region: Region, key: Text, value: Any) -> Landmark:
    data = r.keys(value, ("at", "name", "number", "is", "known", "label"),
                  "a place")
    at = r.text(data.get("at") or Text(""), "a hex")
    place = Landmark(str(key), _spot(r, region, at if at else key,
                                     at.split()),
                     r.words(data.get("name"), "a name"))
    if "number" in data:
        place.number = r.number(data["number"], "a number", 1)
    if "is" in data:
        place.mark = r.one_of(data["is"], MARKS, "mark") or "town"
    if "known" in data:
        place.known = r.yes(data["known"], "known")
    if "label" in data:
        place.label = r.one_of(data["label"], SIDES, "side") or "south"
    return place


# ── geometry ─────────────────────────────────────────────────

def centre(column: int, row: int) -> Point:
    """The centre of a hex, for hexes of side 1."""
    return (1 + 1.5 * (column - 1),
            ROOT3 * (row - .5 + (.5 if column % 2 == 0 else 0)))


def _at(spot: Spot) -> Point:
    x, y = centre(spot.column, spot.row)
    dx, dy = SIDES.get(spot.side, (0, 0))
    step = SHIFT * ROOT3
    return (MARGIN + SIZE * (x + dx * step), MARGIN + SIZE * (y + dy * step))


def _corners(column: int, row: int) -> list[Point]:
    x, y = _at(Spot(column, row))
    return [(x + SIZE * math.cos(math.radians(a)),
             y + SIZE * math.sin(math.radians(a))) for a in range(0, 360, 60)]


def _smooth(points: list[Point]) -> str:
    """A curve through the points (Catmull-Rom)."""
    path = [points[0], *points, points[-1]]
    out = f"M{points[0][0]:.1f},{points[0][1]:.1f}"
    for a, b, c, d in zip(path, path[1:], path[2:], path[3:]):
        out += (f"C{b[0] + (c[0] - a[0]) / 6:.1f},"
                f"{b[1] + (c[1] - a[1]) / 6:.1f} "
                f"{c[0] - (d[0] - b[0]) / 6:.1f},"
                f"{c[1] - (d[1] - b[1]) / 6:.1f} {c[0]:.1f},{c[1]:.1f}")
    return out


def _wander(points: list[Point], rng: random.Random, by: float) -> list[Point]:
    """Bends between the points of a way."""
    out = [points[0]]
    for a, b in zip(points, points[1:]):
        steps = max(1, round(math.dist(a, b) / 22))
        for i in range(1, steps):
            t = i / steps
            out.append((a[0] + (b[0] - a[0]) * t + rng.uniform(-by, by),
                        a[1] + (b[1] - a[1]) * t + rng.uniform(-by, by)))
        out.append(b)
    return out


# ── drawing ──────────────────────────────────────────────────

def _path(d: str, width: float = .8, fill: str = "none", stroke: str = INK,
          more: str = "") -> str:
    return (f'<path d="{d}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{width}" stroke-linejoin="round" '
            f'stroke-linecap="round"{more}/>')


def _mountain(x: float, y: float, rng: random.Random) -> str:
    w, h = rng.uniform(8, 11), rng.uniform(14, 19)
    shade = "".join(
        f"M{x + w * t:.1f},{y - h * (1 - t):.1f}"
        f"l{-w * .25:.1f},{h * .34 * (1 - t) + 2:.1f}"
        for t in (.12, .32, .52, .72))
    return (_path(f"M{x - w:.1f},{y:.1f}L{x - w * .3:.1f},{y - h * .72:.1f}"
                  f"L{x:.1f},{y - h:.1f}L{x + w * .45:.1f},{y - h * .5:.1f}"
                  f"L{x + w:.1f},{y:.1f}", 1, "#ffffff")
            + _path(shade, .6, stroke=GREY))


def _hill(x: float, y: float, rng: random.Random) -> str:
    w = rng.uniform(7, 10)
    return _path(f"M{x - w:.1f},{y:.1f}Q{x:.1f},{y - w * 1.5:.1f} "
                 f"{x + w:.1f},{y:.1f}", .9, "#ffffff") + _path(
        f"M{x + w * .35:.1f},{y - w * .45:.1f}l2,3.4", .6, stroke=GREY)


def _tree(x: float, y: float, rng: random.Random) -> str:
    s = rng.uniform(3.4, 4.6)
    return _path(
        f"M{x:.1f},{y:.1f}v{-s * .8:.1f}M{x - s:.1f},{y - s * .8:.1f}"
        f"a{s * .75:.1f},{s * .75:.1f} 0 0 1 {s * .45:.1f},{-s * 1.1:.1f}"
        f"a{s * .7:.1f},{s * .7:.1f} 0 0 1 {s * 1.1:.1f},0"
        f"a{s * .75:.1f},{s * .75:.1f} 0 0 1 {s * .45:.1f},{s * 1.1:.1f}z",
        .8, "#ffffff")


def _reeds(x: float, y: float, rng: random.Random) -> str:
    return _path(f"M{x - 6:.1f},{y:.1f}h12M{x - 2:.1f},{y:.1f}l-2,-5"
                 f"M{x:.1f},{y:.1f}v-6.5M{x + 2:.1f},{y:.1f}l2,-5", .7)


def _wave(x: float, y: float, rng: random.Random) -> str:
    return _path(f"M{x - 7:.1f},{y:.1f}q3.5,-3 7,0t7,0", .7, stroke=GREY)


def _tuft(x: float, y: float, rng: random.Random) -> str:
    return _path(f"M{x - 2:.1f},{y:.1f}l-1,-3M{x:.1f},{y:.1f}v-3.6"
                 f"M{x + 2:.1f},{y:.1f}l1,-3", .5, stroke=GREY)


def _dots(x: float, y: float, rng: random.Random) -> str:
    return "".join(
        f'<circle cx="{x + rng.uniform(-5, 5):.1f}" '
        f'cy="{y + rng.uniform(-4, 4):.1f}" r=".6" fill="{GREY}"/>'
        for _ in range(4))


def _dead_tree(x: float, y: float, rng: random.Random) -> str:
    return _path(f"M{x:.1f},{y:.1f}v-9m0,4l-3,-4m3,1.5l3,-3.5", .8)


def _vine(x: float, y: float) -> str:
    """A stake, and the vine about it."""
    return _path(f"M{x:.1f},{y:.1f}v-6.5M{x - 2.4:.1f},{y - 5.6:.1f}"
                 "q2.4,-2.6 4.8,0q-.4,2.6 -2.4,2.6t-2.4,-2.6z", .6,
                 stroke=GREY).replace("<path", '<path class="vine"')


def _vineyard(spot: Spot, clear: list[Point]) -> list[tuple[float, str]]:
    """Vines in rows, which is how they are told from a wood."""
    cx, cy = _at(spot)
    return [(y, "".join(_vine(cx + (i - (many - 1) / 2) * 10.5, y)
                        for i in range(many)
                        if all(math.dist((cx + (i - (many - 1) / 2) * 10.5,
                                          y - 4), p) > 13 for p in clear)))
            for y, many in ((cy - 15, 4), (cy - 2, 5), (cy + 11, 5),
                            (cy + 24, 4))]


Symbol = Callable[[float, float, random.Random], str]
# What a land is drawn with, how many to the hex, and how far apart.
_SYMBOLS: dict[str, tuple[Symbol, int, float]] = {
    "mountain": (_mountain, 6, 17), "hills": (_hill, 5, 17),
    "forest": (_tree, 16, 9.5), "swamp": (_reeds, 7, 14),
    "marsh": (_reeds, 5, 15), "water": (_wave, 4, 18),
    "greenlands": (_tuft, 4, 17), "drylands": (_dots, 5, 14),
    "sandlands": (_dots, 8, 11), "icelands": (_hill, 3, 18),
    "deadlands": (_dead_tree, 6, 14),
}


def _land(land: str, spot: Spot, clear: list[Point],
          rng: random.Random) -> list[tuple[float, str]]:
    """The symbols of a hex, with the height each stands at."""
    if land == "vineyard":
        return _vineyard(spot, clear)
    symbol, many, apart = _SYMBOLS[land]
    cx, cy = _at(spot)
    placed: list[Point] = []
    for _ in range(many * 25):
        if len(placed) == many:
            break
        x, y = cx + rng.uniform(-.8, .8) * SIZE, cy + rng.uniform(-.8, .8) * SIZE
        inside = (abs(y - cy) < .74 * SIZE
                  and abs(x - cx) * ROOT3 + abs(y - cy) < 1.5 * SIZE)
        if (inside and all(math.dist((x, y), p) > apart for p in placed)
                and all(math.dist((x, y - 4), p) > 15 for p in clear)):
            placed.append((x, y))
    return [(y, symbol(x, y, rng)) for x, y in placed]


# Marks, about a point: drawn over the land on a white ground.
MARKS: dict[str, str] = {
    "city": "M-11,6V-3h3v-3h3v3h3v-9l3,-4l3,4v9h3v-3h3v3h3V6z"
            "M-2,6V1h4v5",
    "town": "M-9,5v-6l4,-4l4,4v6zM1,5v-9l4,-4l4,4v9zM-9,-1h8M1,-4h8",
    "village": "M-7,5v-5l4,-4l4,4v5zM2,5v-3l3,-3l3,3v3z",
    "farm": "M-6,5v-5l5,-4l5,4v5zM6,5v-4M8,5v-4M10,5v-4",
    "inn": "M-7,5v-6l7,-5l7,5v6zM-2,5v-4h4v4M4,-4v-4h2v5",
    "bridge": "M-9,3q9,-10 18,0M-9,6q9,-9 18,0M-9,3v3M9,3v3M0,-2v3",
    "tower": "M-4,6l1,-13h6l1,13zM-5,-7h10v-3h-2v1.5h-2v-1.5h-2v1.5h-2v-1.5h-2z",
    "lighthouse": "M-3,6l1,-12h4l1,12zM-3,-6h6M-2,-6v-4h4v4M-5,-9l-4,-2"
                  "M-5,-7h-4M5,-9l4,-2M5,-7h4",
    "mine": "M-7,6v-8q7,-8 14,0v8zM-3,6v-6h6v6",
    "temple": "M-8,-4l8,-6l8,6zM-7,-4v9M-3,-4v9M3,-4v9M7,-4v9M-8,5h16",
    "stones": "M-9,5l1,-10h3l1,10zM-2,5v-13h4v13zM4,5l1,-10h3l1,10z",
    "ruins": "M-8,5v-9l3,3v6zM-2,5v-5l4,-3v8zM5,5v-11l3,4v7z",
    "tombs": "M-10,5q5,-10 10,0zM0,5q5,-10 10,0zM-5,0q5,-9 10,0",
    # Barrows: sealed, open, under the earth, fallen in.
    "barrow": "M-11,6q11,-19 22,0zM-3.5,6v-5h7v5",
    "open-barrow": "M-11,6q11,-19 22,0zM-3.5,6v-5h7v5zM-3.5,1l7,5M3.5,1l-7,5",
    "buried-barrow": "M-11,6q11,-19 22,0zM-6,2l3,-2M-1,-1l3,-2M3,2l3,-2",
    "fallen-barrow": "M-11,6q3,-7 7,-8l2,4l4,0l2,-4q4,1 7,8z",
    "lake": "M-9,0q2,-7 9,-6t9,6q-2,6 -9,6t-9,-6zM-5,0q2,-2 4,0t4,0",
    "fair": "M-9,5l4,-11l4,11zM1,5l4,-11l4,11zM-5,-6v-4l4,1.5l-4,1.5",
    "hut": "M-6,5v-4q6,-9 12,0v4zM-1.5,5v-4h3v4",
    "wood": "M0,6v-4M-7,2q-3,-6 3,-7q4,-7 8,0q6,1 3,7z",
    "salt": "M-9,5l4,-7l4,7zM0,5l5,-9l5,9z",
    "ash": "M0,6v-13m0,5l-5,-5m5,2l5,-5M-8,6h16",
}


def _mark(name: str, at: Point) -> str:
    x, y = at
    return (f'<g transform="translate({x:.1f},{y:.1f})">'
            f'<circle r="12.5" fill="#ffffff" fill-opacity=".85"/>'
            + _path(MARKS[name], 1.1, "#ffffff") + "</g>")


def _coast(region: Region) -> list[tuple[Point, Point]]:
    """The sides where land meets water."""
    sides: dict[tuple, list] = {}
    for (column, row), land in region.terrain.items():
        ring = _corners(column, row)
        for a, b in zip(ring, ring[1:] + ring[:1]):
            key = tuple(sorted(((round(a[0]), round(a[1])),
                                (round(b[0]), round(b[1])))))
            sides.setdefault(key, []).append((land == "water", a, b))
    return [(s[0][1], s[0][2]) for s in sides.values()
            if len(s) == 2 and s[0][0] != s[1][0]]


def _label(place: Landmark, at: Point, text: str) -> RegionLabel:
    dx, dy = SIDES[place.label]
    return RegionLabel(
        text, at[0] + dx * 15, at[1] + (dy * 15 + (3 if dy > 0 else 0)),
        "name", {"east": "start", "west": "end"}.get(place.label, "middle"))


def _under(label: RegionLabel) -> list[Point]:
    """Points along a name, for the land to leave free."""
    long = 5.2 * len(label.text)
    left = label.x - {"start": 0, "middle": long / 2, "end": long}[label.anchor]
    return [(left + i * 12, label.y) for i in range(int(long // 12) + 1)]


def draw_region(region: Region, audience: str = "dm", lang: str = "ca",
                labels: bool = True) -> RegionDrawing:
    """The map. Players see the places that are known, unnumbered."""
    width = 2 * MARGIN + SIZE * (1.5 * region.columns + .5)
    height = 2 * MARGIN + SIZE * ROOT3 * (
        region.rows + (.5 if region.columns > 1 else 0)) + 22
    shown = [p for p in region.places if audience == "dm" or p.known]
    # (Hidden places clear no ground: a bare patch would tell of them.)
    marks = [_at(p.at) for p in shown]
    ways = [(kind, _wander(
        [_at(s) for s in way], random.Random(f"{region.seed}:{kind}:{n}"),
        3.5 if kind == "river" else 1.5))
        for kind, all_ways in (("river", region.rivers), ("road", region.roads))
        for n, way in enumerate(all_ways)]
    names = [_label(p, at, p.name.in_language(lang))
             for p, at in zip(shown, marks) if p.name.in_language(lang)]
    clear = (marks + [p for _, way in ways for p in way]
             + [p for label in names for p in _under(label)])

    # The columns are laid from the one numbered 1; here, from the left.
    left = SIZE * 1.5 * (1 - region.first)
    out = [f'<rect width="{width:.1f}" height="{height:.1f}" '
           f'fill="#ffffff"/>']
    if left:
        out.append(f'<g transform="translate({left:g},0)">')
    for column, row in region.terrain:
        ring = " ".join(f"{x:.1f},{y:.1f}" for x, y in _corners(column, row))
        out.append(f'<polygon points="{ring}" fill="none" stroke="{PALE}" '
                   f'stroke-width=".7"/>')
    symbols = [s for (column, row), land in sorted(region.terrain.items())
               for s in _land(land, Spot(column, row), clear,
                              random.Random(f"{region.seed}:{column}:{row}"))]
    for n, (a, b) in enumerate(_coast(region)):
        shore = _wander([a, b], random.Random(f"{region.seed}:coast:{n}"), 5)
        out.append(_path(_smooth(shore), 2.2))
    for kind, way in ways:
        d = _smooth(way)
        if kind == "river":
            out.append(_path(d, 4.2) + _path(d, 2.4, stroke="#ffffff"))
        else:
            out.append(_path(d, 3.4, stroke="#ffffff")
                       + _path(d, 1.6, more=' stroke-dasharray="5 4"'))
    out += [svg for _, svg in sorted(symbols, key=lambda s: s[0])]
    out += [_mark(p.mark, at) for p, at in zip(shown, marks)]
    if left:
        out.append("</g>")

    words = names + [
        RegionLabel(str(p.number), at[0] + 11, at[1] - 11, "number")
        for p, at in zip(shown, marks) if p.number and audience == "dm"]
    for word in words:
        word.x += left
    # The scale: a hex from side to side.
    pitch, foot = SIZE * ROOT3, height - MARGIN
    out.append(_path(f"M{MARGIN},{foot - 4:.1f}v4h{pitch:.1f}v-4", 1.2))
    unit = UNITS[region.unit][lang]
    words.append(RegionLabel(f"{region.miles} {unit}", MARGIN + pitch + 8,
                             foot - 2, "scale", "start"))
    # North.
    out.append(_path(f"M{width - MARGIN - 8:.1f},{foot:.1f}v-16l-4,6"
                     f"m4,-6l4,6", 1.2))
    if labels:
        out += [f'<text x="{l.x:.1f}" y="{l.y + 3.5:.1f}" font-size="10" '
                f'font-family="sans-serif" text-anchor="{l.anchor}" '
                f'fill="{INK}" stroke="#ffffff" stroke-width="2.5" '
                f'paint-order="stroke">{escape(l.text)}</text>'
                for l in words]
    return RegionDrawing(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.1f}" '
        f'height="{height:.1f}" viewBox="0 0 {width:.1f} {height:.1f}">'
        + "\n".join(out) + "</svg>\n", width, height, pitch, words)
