"""The checked model of a place file.

:func:`parse_place` turns text into :class:`Place`, or raises
:class:`PlaceError` with everything it found wrong. Checks that need
the squares (does the thing fit, does the door exist) are the
compiler's.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from nhc.authoring.deck import DeckSpec, parse_deck_way
from nhc.authoring.indoors import (
    Way, parse_footprint, parse_interior, parse_stairs, parse_way,
)
from nhc.authoring.outdoors import (
    CORNERS, ENCLOSURES, GROUNDS, OUTDOOR_MARKS, ROOF_STYLES,
    ROOF_TILES,
    parse_outdoor_plan,
)
from nhc.authoring.plan import MARKS, Plan, parse_plan
from nhc.authoring.problems import PlaceError, Problem
from nhc.dungeon.inlays import parse_inlay, parse_runs
from nhc.dungeon.model import Inlay, Run
from nhc.dungeon.shapes import parse_shapes
from nhc.authoring.source import Map, Seq, Text, read
from nhc.dungeon.furnish import FURNISHINGS
from nhc.dungeon.interior.registry import ARCHETYPE_CONFIG
from nhc.dungeon.placing import (
    SIDES, Phrase, PlacingError, check_extent, find_thing, parse_phrase,
)
from nhc.rendering._outline_helpers import DOOR_STYLES
from nhc.rendering.ir._fb.MaterialFamily import MaterialFamily
from nhc.rendering.surfaces import FLOORS, WALLS, WEAR, find_ground
from nhc.rendering.things import THINGS
from nhc.utils.words import did_you_mean

LANGUAGES = ("ca", "en", "es")
# Ground a mark may stand for. (Water has a mark of its own.)
TERRAINS = {"lava": "lava", "chasm": "chasm", "abisme": "chasm",
            "abismo": "chasm"}
DOOR_STATES = ("open", "closed", "locked", "secret")
SHAPES = (
    "rect", "circle", "octagon", "cross", "pill", "polygon",
    "l_shape_nw", "l_shape_ne", "l_shape_sw", "l_shape_se",
    "temple_n", "temple_s", "temple_e", "temple_w",
)


class Words(dict):
    """A text in one or more languages."""

    def in_language(self, lang: str = "ca") -> str:
        for key in (lang, "", "en", "ca", "es"):
            if key in self:
                return self[key]
        return ""


@dataclass
class ThingSpec:
    phrase: Phrase
    line: int = 0
    hidden: bool = False
    look: Words = field(default_factory=Words)
    holds: list[TreasureSpec] = field(default_factory=list)
    tag: str = ""               # a letter beside it on the map


@dataclass
class MarkSpec:
    thing: str
    facing: str = ""
    size: float = 1.0
    hidden: bool = False
    join: bool = False          # squares that touch are one thing
    terrain: str = ""           # "lava", "chasm": ground, not a thing
    ground: str = ""            # "wheat", "mud": a patch of ground
    look: Words = field(default_factory=Words)
    holds: list[TreasureSpec] = field(default_factory=list)


@dataclass
class CreatureSpec:
    id: str
    count: int = 1
    like: str = ""
    line: int = 0
    notes: dict[str, str] = field(default_factory=dict)


@dataclass
class TreasureSpec:
    kind: str                   # gold, silver, copper, or item
    id: str = ""
    amount: str = ""
    hidden: bool = False
    line: int = 0
    notes: dict[str, str] = field(default_factory=dict)


@dataclass
class DoorSpec:
    style: str = ""
    state: str = ""
    look: Words = field(default_factory=Words)
    line: int = 0


@dataclass
class RoomSpec:
    id: str
    line: int = 0
    name: Words = field(default_factory=Words)
    read: Words = field(default_factory=Words)
    secret: Words = field(default_factory=Words)
    floor: str = ""
    walls: str = ""
    wear: tuple[str, ...] | None = None
    shape: str = ""
    cave: bool = False              # winds like a cavern
    dress: tuple[str, ...] = ()
    things: list[ThingSpec] = field(default_factory=list)
    creatures: list[CreatureSpec] = field(default_factory=list)
    treasure: list[TreasureSpec] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    light: str = ""


@dataclass
class EnclosureSpec:
    kind: str = "palisade"
    corners: str = "merlon"
    gates: list[str] = field(default_factory=list)
    # Its corners, as squares of the plan; else it goes around it all.
    around: list[tuple[int, int]] = field(default_factory=list)


@dataclass
class OutdoorSpec:
    ground: str = "grass"
    road: str = "cobblestone"
    enclosures: list[EnclosureSpec] = field(default_factory=list)


@dataclass
class BuildingSpec:
    """A roof in an outdoor plan."""

    id: str
    line: int = 0
    name: Words = field(default_factory=Words)
    read: Words = field(default_factory=Words)
    secret: Words = field(default_factory=Words)
    walls: str = ""
    style: str = ""
    tiles: str = ""
    tint: str = ""
    place: str = ""             # the place file of its inside, one day


@dataclass
class LevelSpec:
    id: str
    plan: Plan
    name: Words = field(default_factory=Words)
    theme: str = "dungeon"
    litter: str = "stones"      # bones and webs only when asked for
    floor: str = ""
    walls: str = ""             # "cave" winds like a cavern
    wear: tuple[str, ...] | None = None
    marks: dict[str, MarkSpec] = field(default_factory=dict)
    rooms: dict[str, RoomSpec] = field(default_factory=dict)
    doors: dict[tuple[str, str], DoorSpec] = field(default_factory=dict)
    default_door: DoorSpec = field(default_factory=DoorSpec)
    links: dict[str, str] = field(default_factory=dict)
    line: int = 0
    things: list[ThingSpec] = field(default_factory=list)   # outdoors
    outdoors: OutdoorSpec | None = None
    buildings: dict[str, BuildingSpec] = field(default_factory=dict)
    footprint: tuple[str, int, int] | None = None
    interior: str = ""          # an archetype, or
    drawn: dict[str, set] = field(default_factory=dict)     # its rooms
    ways: list[Way] = field(default_factory=list)
    deck: DeckSpec | None = None
    runs: list[Run] = field(default_factory=list)
    inlays: list[Inlay] = field(default_factory=list)
    entrance: str = ""
    stairs: dict[str, str] = field(default_factory=dict)

    def has_stairs(self, mark: str) -> bool:
        return bool(self.plan.stairs(mark)) or mark in self.stairs


@dataclass
class Place:
    id: str
    name: Words = field(default_factory=Words)
    seed: int = 0
    levels: dict[str, LevelSpec] = field(default_factory=dict)
    start: str = ""             # the level a game begins on
    source: str = ""
    warnings: list[Problem] = field(default_factory=list)


class _Reader:
    """Pulls typed values out of the file, gathering problems."""

    def __init__(self) -> None:
        self.problems: list[Problem] = []

    def wrong(self, at: Any, message: str, warning: bool = False) -> None:
        self.problems.append(Problem(
            getattr(at, "line", 0), getattr(at, "column", 0), message,
            warning))

    def keys(self, data: Any, known: Iterable[str], what: str) -> Map:
        if not isinstance(data, Map):
            self.wrong(data, f"{what} is a list of keys")
            return Map()
        known = list(known)
        for key in data:
            if key not in known:
                self.wrong(key, f'{what} has no "{key}"'
                           f"{did_you_mean(key, known)}")
        return data

    def text(self, value: Any, what: str) -> Text:
        if isinstance(value, Text):
            return value
        self.wrong(value, f"{what} is a word or a text")
        return Text("")

    def one_of(self, value: Any, known: Iterable[str], what: str) -> str:
        word = self.text(value, what)
        known = list(known)
        if word and word not in known:
            self.wrong(word, f'no {what} is called "{word}"'
                       f"{did_you_mean(word, known)}")
            return ""
        return str(word)

    def number(self, value: Any, what: str, least: int = 0) -> int:
        word = self.text(value, what)
        if not re.fullmatch(r"\d+", word) or int(word) < least:
            self.wrong(word, f"{what} is a number"
                       + (f" from {least} up" if least else ""))
            return least
        return int(word)

    def yes(self, value: Any, what: str) -> bool:
        word = self.text(value, what).lower()
        if word not in ("true", "false", "yes", "no"):
            self.wrong(value, f"{what} is yes or no")
        return word in ("true", "yes")

    def words(self, value: Any, what: str) -> Words:
        """A plain text, or ``{ca: ..., en: ...}``."""
        if value is None:
            return Words()
        if isinstance(value, Text):
            return Words({"": str(value)})
        data = self.keys(value, LANGUAGES, what)
        return Words({str(k): str(self.text(v, what))
                      for k, v in data.items()})

    def only_words(self, value: Any) -> bool:
        """True for a text, or the same text in several languages:
        what names a thing that has nothing else to say."""
        return isinstance(value, Text) or (
            isinstance(value, Map) and bool(value)
            and set(value) <= set(LANGUAGES))

    def listed(self, value: Any) -> list[Any]:
        if value is None:
            return []
        return list(value) if isinstance(value, Seq) else [value]

    def wear(self, value: Any) -> tuple[str, ...]:
        if isinstance(value, Text) and value == "none":
            return ()
        names = (self.one_of(v, WEAR, "wear") for v in self.listed(value))
        return tuple(n for n in names if n)


# Things that lead to the other one with their letter.
TELEPORTERS = ("teleporter", "gate-ring", "portal")
_SURFACES = ("floor", "walls", "wear")
LITTER = ("none", "stones", "bones")
_LEVEL_KEYS = ("plan", "name", "theme", "litter", *_SURFACES, "marks", "rooms",
               "doors", "links", "outdoors", "buildings", "things",
               "footprint", "interior", "ways", "entrance", "stairs", "deck",
               "runs", "inlays")
_ROOM_KEYS = ("name", "read", "secret", *_SURFACES, "shape", "dress",
              "things", "creatures", "treasure", "tags", "light")
# Read and accepted, for the day the game plays them.
_CREATURE_NOTES = ("state", "wakes", "wants", "name", "secret")
_LATER = {"region"}


def is_place_file(path: str | Path) -> bool:
    """A place file says ``place:``; the older level files do not."""
    text = Path(path).read_text(encoding="utf-8")
    return re.search(r"(?m)^place:", text) is not None


def load_place(path: str | Path) -> Place:
    path = Path(path)
    return parse_place(path.read_text(encoding="utf-8"), str(path))


def parse_place(text: str, source: str = "") -> Place:
    data = read(text, source)
    r = _Reader()
    for key in data:
        if key in _LATER:
            r.wrong(key, f'"{key}" is planned but not built yet')
    r.keys(data, ("place", "name", "seed", "start", "levels", *_LEVEL_KEYS,
                  *_LATER),
           "a place")
    if "place" not in data:
        r.wrong(data, 'a place needs its id: "place: some-name"')
    place_id = str(data.get("place") or "")
    if place_id and not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", place_id):
        r.wrong(data["place"], "a place's id is lower-case words joined "
                "with hyphens")
    seed = r.number(data["seed"], "the seed") if "seed" in data else 0
    place = Place(place_id, r.words(data.get("name"), "a name"), seed,
                  source=source)
    if "levels" in data and "plan" in data:
        r.wrong(data["plan"], "give a plan, or levels with a plan each")
    if "levels" in data:
        levels = data["levels"]
        if not isinstance(levels, Map) or not levels:
            r.wrong(levels, "levels are named, one under the other")
            levels = Map()
        for key, value in levels.items():
            r.keys(value, _LEVEL_KEYS, "a level")
            if isinstance(value, Map):
                place.levels[str(key)] = _level(r, str(key), value, key.line)
    elif "plan" in data or "footprint" in data or "deck" in data:
        level = _level(r, place_id, data, data.line)
        place.levels[place_id] = level
    elif not _LATER & set(data):
        r.wrong(data, "a place needs a plan")
    if "start" in data:
        place.start = r.one_of(data["start"], place.levels, "level")
    _check_links(r, place, data)
    _check_tags(r, place)
    r.problems = list(dict.fromkeys(r.problems))
    errors = [p for p in r.problems if not p.warning]
    if errors:
        raise PlaceError(sorted(
            r.problems, key=lambda p: (p.line, p.column)), source)
    place.warnings = r.problems
    return place


def _check_tags(r: _Reader, place: Place) -> None:
    """The letter of a teleporter is on the one it leads to as well."""
    ends: dict[str, list[ThingSpec]] = {}
    for level in place.levels.values():
        for room in level.rooms.values():
            for thing in room.things:
                if thing.tag and thing.phrase.thing in TELEPORTERS:
                    ends.setdefault(thing.tag, []).append(thing)
    for tag, things in ends.items():
        at = Text(tag)
        at.line = things[-1].line
        if len(things) == 1:
            r.wrong(at, f'nothing else is tagged "{tag}": a teleporter '
                    "leads to the other one with its letter")
        elif len(things) > 2:
            r.wrong(at, f'"{tag}" is on {len(things)} teleporters: only two '
                    "can share a letter")


def _has_caves(data: Map) -> bool:
    rooms = data.get("rooms")
    return isinstance(rooms, Map) and any(
        isinstance(room, Map) and room.get("walls") == "cave"
        for room in rooms.values())


def _level(r: _Reader, level_id: str, data: Map, line: int) -> LevelSpec:
    marks = _marks(r, data.get("marks"),
                   OUTDOOR_MARKS if "outdoors" in data else MARKS)
    # (one declared wrongly is told of there, not on the plan as well)
    declared = {str(k) for k in data["marks"]} if isinstance(
        data.get("marks"), Map) else set()
    walls = ""
    if "walls" in data:
        walls = r.one_of(data["walls"], (*WALLS, "cave"), "wall")
    outdoors = None
    if "outdoors" in data:
        outdoors = _outdoors(r, data["outdoors"])
    footprint = None
    if "footprint" in data:
        try:
            footprint = parse_footprint(r.text(
                data["footprint"], "a footprint"))
        except ValueError as e:
            r.wrong(data["footprint"], str(e))
    if footprint or "footprint" in data:
        if "plan" in data:
            r.wrong(data["plan"], "give a plan or a footprint, not both")
        plan = Plan([])
    elif "deck" in data:
        if "plan" in data:
            r.wrong(data["plan"], "give a plan or a deck, not both")
        plan = Plan([])
    elif "plan" in data and outdoors is not None:
        rows = r.text(data["plan"], "a plan")
        plan = parse_outdoor_plan(
            rows, line=rows.line, column=rows.column, things=declared)
    elif "plan" in data:
        rows = r.text(data["plan"], "a plan")
        plan = parse_plan(rows, line=rows.line, column=rows.column,
                          cave=walls == "cave", caves=_has_caves(data),
                          things=declared)
    else:
        r.wrong(data, f'level "{level_id}" has no plan')
        plan = Plan([])
    r.problems.extend(plan.problems)
    spec = LevelSpec(
        level_id, plan, r.words(data.get("name"), "a name"),
        walls=walls, marks=marks, line=line, outdoors=outdoors,
        footprint=footprint)
    if "deck" in data:
        _deck(r, spec, data)
    _on_the_floor(r, spec, data)
    _indoors(r, spec, data)
    for value in r.listed(data.get("things")):
        _thing(r, spec, value)
    if "things" in data and outdoors is None:
        r.wrong(data["things"], "things go in their rooms; only outdoors "
                "do they go on the level")
    _buildings(r, spec, data.get("buildings"))
    if "theme" in data:
        spec.theme = str(r.text(data["theme"], "a theme"))
    if "litter" in data:
        spec.litter = r.one_of(data["litter"], LITTER, "litter")
    if "floor" in data:
        spec.floor = r.one_of(data["floor"], FLOORS, "floor")
    if "wear" in data:
        spec.wear = r.wear(data["wear"])
    if data.get("rooms") is not None:
        rooms = data["rooms"]
        if not isinstance(rooms, Map):
            r.wrong(rooms, "rooms go by their number")
            rooms = Map()
        known = {p.id for p in plan.rooms if p.numbered}
        if spec.deck:
            known = {str(k) for k in rooms}
        elif footprint and not spec.interior:
            known = set(spec.drawn) or {"1"}
        for key, value in rooms.items():
            # (the rooms of an interior are known once it is divided)
            if key not in known and not spec.interior:
                r.wrong(key, f"room {key} is not "
                        f"{'in the interior' if spec.drawn else 'on the plan'}")
            spec.rooms[str(key)] = _room(r, key, value, spec.deck)
    _doors(r, spec, data.get("doors"))
    if data.get("links") is not None:
        links = r.keys(data["links"], ("<", ">"), "links")
        spec.links = {str(k): str(r.text(v, "a link"))
                      for k, v in links.items()}
    return spec


def _geometry(r: _Reader, value: Any, what: str):
    """A shape, or a list of them that add up."""
    texts = [t for t in (r.text(v, what) for v in r.listed(value)) if t]
    try:
        shape = parse_shapes(texts)
    except ValueError as e:
        r.wrong(value if isinstance(value, Text) else texts[0], str(e))
        return None
    if shape.is_empty:
        r.wrong(value, f"there is nothing left of {what}")
        return None
    return shape


def _deck(r: _Reader, spec: LevelSpec, data: Map) -> None:
    """``deck: {hull, bulk, skin}``, with its ``ways``."""
    said = r.keys(data["deck"], ("hull", "walls", "bulk", "skin", "buried"),
                  "a deck")
    if "hull" not in said:
        r.wrong(data["deck"], 'a deck has a hull: "hull: ellipse 40x24 at '
                '20:12"')
        return
    hull = _geometry(r, said["hull"], "the hull")
    if hull is None:
        return
    if min(hull.bounds[:2]) < 0:
        r.wrong(said["hull"], "the plan starts at 0:0, and the hull goes "
                "beyond it, to the north or the west")
    spec.deck = DeckSpec(hull)
    if "walls" in said:
        spec.deck.walls = r.one_of(said["walls"], WALLS, "wall") or "hull"
    if spec.deck.walls != "hull":
        # A house: its rooms reach its walls, and it stands in the open.
        spec.deck.bulk, spec.deck.skin = "plain", 0.0
        spec.deck.buried = False
    if "buried" in said:
        spec.deck.buried = r.yes(said["buried"], "buried")
    if "bulk" in said:
        spec.deck.bulk = r.one_of(said["bulk"], FLOORS, "floor") or "plain"
    if "skin" in said:
        spec.deck.skin = _size(r, said["skin"])
    for value in r.listed(data.get("ways")):
        try:
            spec.deck.ways.append(parse_deck_way(
                r.text(value, "one of the ways")))
        except ValueError as e:
            r.wrong(value, str(e))


def _on_the_floor(r: _Reader, spec: LevelSpec, data: Map) -> None:
    """``runs`` and ``inlays``, in squares of the plan from its corner."""
    for value in r.listed(data.get("runs")):
        try:
            spec.runs += parse_runs(r.text(value, "one of the runs"))
        except ValueError as e:
            r.wrong(value, str(e))
    for value in r.listed(data.get("inlays")):
        try:
            if isinstance(value, Text):
                spec.inlays.append(parse_inlay(value))
                continue
            said = r.keys(value, ("floor", "shape"), "an inlay")
            spec.inlays.append(parse_inlay(
                r.text(said.get("floor") or "", "a floor"),
                [r.text(v, "a shape") for v in r.listed(said.get("shape"))]))
        except ValueError as e:
            r.wrong(value, str(e))


_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _ground(r: _Reader, value: Any) -> str:
    word = r.text(value, "a ground")
    return find_ground(word) or r.one_of(word, GROUNDS, "ground") or "grass"


def _outdoors(r: _Reader, data: Any) -> OutdoorSpec:
    """``outdoors: grass``, or ``{ground, road, enclosure}``."""
    spec = OutdoorSpec()
    if isinstance(data, Text):
        spec.ground = _ground(r, data)
        return spec
    data = r.keys(data, ("ground", "road", "enclosure"), "outdoors")
    if "ground" in data:
        spec.ground = _ground(r, data["ground"])
    if "road" in data:
        roads = [f for f in FLOORS if FLOORS[f](0).family in (
            MaterialFamily.Stone, MaterialFamily.Earth)]
        word = r.text(data["road"], "a road")
        spec.road = find_ground(word) or r.one_of(
            word, roads, "road") or "cobblestone"
    walls = r.listed(data.get("enclosure"))
    spec.enclosures = [_wall_around(r, value) for value in walls]
    for said, value in zip(spec.enclosures[1:], walls[1:]):
        if not said.around:
            r.wrong(value, "only a wall by itself can go around the whole "
                    'plan: say "around:" with its corners')
    return spec


def _wall_around(r: _Reader, value: Any) -> EnclosureSpec:
    """``palisade``, or ``{is, corners, gates, around}``."""
    if isinstance(value, Text):
        value = Map({Text("is"): value})
    value = r.keys(value, ("is", "corners", "gates", "around"),
                   "an enclosure")
    said = EnclosureSpec(kind=r.one_of(value.get("is"), ENCLOSURES,
                                       "enclosure"))
    if "corners" in value:
        said.corners = r.one_of(value["corners"], CORNERS, "corner")
    said.gates = [
        side for side in (r.one_of(v, SIDES, "side")
                          for v in r.listed(value.get("gates")))
        if side]
    for corner in r.listed(value.get("around")):
        word = r.text(corner, "a corner")
        if not re.fullmatch(r"\d+:\d+", word):
            r.wrong(corner, "a corner is two numbers, across and down: 12:3")
            continue
        across, down = word.split(":")
        said.around.append((int(across), int(down)))
    if "around" in value and len(said.around) < 3:
        r.wrong(value, "a wall around something has three corners or more")
    return said


def _buildings(r: _Reader, spec: LevelSpec, data: Any) -> None:
    if data is None:
        return
    if spec.outdoors is None:
        r.wrong(data, "buildings stand outdoors: say \"outdoors: grass\"")
        return
    if not isinstance(data, Map):
        r.wrong(data, "buildings go by their number")
        return
    known = {p.id for p in spec.plan.rooms if p.numbered}
    known |= {p.id for p in getattr(spec.plan, "spots", ())}
    for key, value in data.items():
        if key not in known:
            r.wrong(key, f"{key} is not on the plan")
        out = BuildingSpec(str(key), key.line)
        spec.buildings[str(key)] = out
        if r.only_words(value):
            out.name = r.words(value, "a name")
            continue
        value = r.keys(value, (
            "name", "read", "secret", "walls", "roof", "place"),
            "a building")
        out.name = r.words(value.get("name"), "a name")
        out.read = r.words(value.get("read"), "a text")
        out.secret = r.words(value.get("secret"), "a text")
        out.place = str(value.get("place") or "")
        if "walls" in value:
            out.walls = r.one_of(
                value["walls"], ("stone", "brick", "adobe", "wood"), "wall")
        for word in re.split(r"\s+", value.get("roof") or ""):
            if word in ROOF_TILES:
                out.tiles = word
            elif word in ROOF_STYLES:
                out.style = word
            elif _HEX.match(word):
                out.tint = word
            elif word:
                names = (*ROOF_TILES, *ROOF_STYLES)
                r.wrong(value["roof"], f'a roof is not "{word}"'
                        f"{did_you_mean(word, names)}: tiles "
                        f"({', '.join(ROOF_TILES)}), a shape "
                        f"({', '.join(ROOF_STYLES)}) or a #colour")


def _indoors(r: _Reader, spec: LevelSpec, data: Map) -> None:
    given = [k for k in ("interior", "ways", "entrance") if k in data
             and not (k == "ways" and "deck" in data)]
    if "stairs" in data:
        _stairs(r, spec, data["stairs"])
    if given and spec.footprint is None:
        if "footprint" not in data:
            r.wrong(data[given[0]], f'"{given[0]}" goes with a footprint; '
                    "a plan shows its own")
        return
    interior = data.get("interior")
    if isinstance(interior, Text) and "\n" in interior.strip("\n"):
        try:
            spec.drawn = parse_interior(interior)
        except ValueError as e:
            r.wrong(interior, str(e))
    elif "interior" in data:
        spec.interior = r.one_of(
            data["interior"], ARCHETYPE_CONFIG, "interior")
    if spec.deck is not None:
        return                  # it has ways of its own
    if "ways" in data and not spec.drawn:
        r.wrong(data["ways"], '"ways" goes with a drawn interior')
    for value in r.listed(data.get("ways")):
        try:
            spec.ways.append(parse_way(r.text(value, "a way")))
        except ValueError as e:
            r.wrong(value, str(e))
    if "entrance" in data:
        spec.entrance = r.one_of(data["entrance"], SIDES, "side")


def _stairs(r: _Reader, spec: LevelSpec, data: Any) -> None:
    """Where the stairs of a footprint are, and how any of them look."""
    for mark, said in r.keys(data, ("<", ">"), "stairs").items():
        said = r.text(said, "what the stairs are")
        try:
            _, phrase = parse_stairs(said)
        except PlacingError as e:
            r.wrong(said, str(e))
            continue
        if spec.footprint is None and spec.deck is None:
            if phrase.where:
                r.wrong(said, "the plan shows where its stairs are; "
                        "say only what they are")
            elif not spec.plan.stairs(str(mark)):
                r.wrong(mark, f'there is no "{mark}" on the plan')
        spec.stairs[str(mark)] = str(said)


def _marks(
    r: _Reader, data: Any, reserved: dict[str, str],
) -> dict[str, MarkSpec]:
    if data is None:
        return {}
    out: dict[str, MarkSpec] = {}
    if not isinstance(data, Map):
        r.wrong(data, 'marks say what a letter is: "A: altar"')
        return out
    for key, value in data.items():
        if len(key) != 1:
            r.wrong(key, "a mark is one character")
            continue
        if key in reserved or key.isdigit():
            r.wrong(key, f'"{key}" already means '
                    f'{reserved.get(key, "a number")}')
            continue
        fields = Map({Text("thing"): value}) if isinstance(
            value, Text) else r.keys(
            value, ("thing", "facing", "size", "hidden", "join", "look",
                    "holds"), "a mark")
        mark = MarkSpec("")
        word = str(fields.get("thing") or "").lower()
        if "facing" in fields:
            mark.facing = r.one_of(fields["facing"], SIDES, "side")
        if word in TERRAINS:
            mark.terrain = TERRAINS[word]
        elif find_ground(word):
            mark.ground = find_ground(word)
        if mark.terrain or mark.ground:
            out[str(key)] = mark
            continue
        try:
            mark.thing = find_thing(r.text(fields.get("thing"), "a thing"))
        except PlacingError as e:
            r.wrong(fields.get("thing") or key, str(e))
            continue
        if "size" in fields:
            mark.size = _size(r, fields["size"])
        if "hidden" in fields:
            mark.hidden = r.yes(fields["hidden"], "hidden")
        _contents(r, mark, fields)
        if "join" in fields:
            mark.join = r.yes(fields["join"], "join")
            try:
                if mark.join and THINGS[mark.thing].span == 1:
                    check_extent(mark.thing, 2, 1)
            except PlacingError as e:
                r.wrong(fields["join"], str(e))
        out[str(key)] = mark
    return out


def _size(r: _Reader, value: Any) -> float:
    word = r.text(value, "a size")
    if not re.fullmatch(r"\d+(\.\d+)?", word) or not float(word):
        r.wrong(word, "a size is in squares: 2, or 1.5")
        return 1.0
    return float(word)


def _deck_room(r: _Reader, key: Text, data: Map, deck: DeckSpec) -> None:
    """What only the rooms of a deck say: where they are."""
    if "shape" not in data:
        r.wrong(key, f"room {key} has no shape: on a deck each says its own")
        return
    shape = _geometry(r, data["shape"], f"room {key}")
    if shape is not None:
        deck.shapes[str(key)] = shape
    if "outside" in data and r.yes(data["outside"], "outside"):
        deck.outside.add(str(key))
    if "number" in data:
        where = re.fullmatch(r"(\d+(?:\.\d+)?):(\d+(?:\.\d+)?)",
                             r.text(data["number"], "a place"))
        if where is None:
            r.wrong(data["number"], "where the number goes is a point of "
                    "the plan: 12.5:8")
        else:
            deck.numbers[str(key)] = (float(where[1]), float(where[2]))


def _room(r: _Reader, key: Text, data: Any,
          deck: DeckSpec | None = None) -> RoomSpec:
    spec = RoomSpec(str(key), key.line)
    if deck is not None:
        if not isinstance(data, Map) or r.only_words(data):
            data = Map({Text("name"): data})
        _deck_room(r, key, data, deck)
        data = Map({k: v for k, v in data.items()
                    if k not in ("shape", "outside", "number")})
        if not data:
            return spec
    if r.only_words(data):              # "7: Dormitori"
        spec.name = r.words(data, "a name")
        return spec
    data = r.keys(data, _ROOM_KEYS, "a room")
    spec.name = r.words(data.get("name"), "a name")
    spec.read = r.words(data.get("read"), "a text")
    spec.secret = r.words(data.get("secret"), "a text")
    if "floor" in data:
        spec.floor = r.one_of(data["floor"], FLOORS, "floor")
    if "walls" in data:
        spec.walls = r.one_of(data["walls"], (*WALLS, "cave"), "wall")
        if spec.walls == "cave":
            spec.walls, spec.cave = "", True
    if "wear" in data:
        spec.wear = r.wear(data["wear"])
    if "shape" in data:
        spec.shape = r.one_of(data["shape"], SHAPES, "shape")
    if "light" in data:
        spec.light = r.one_of(data["light"], ("lit", "dark"), "light")
    spec.dress = tuple(filter(None, (
        r.one_of(v, FURNISHINGS, "dressing")
        for v in r.listed(data.get("dress")))))
    spec.tags = [str(r.text(v, "a tag")) for v in r.listed(data.get("tags"))]
    for value in r.listed(data.get("things")):
        _thing(r, spec, value)
    for value in r.listed(data.get("creatures")):
        _creature(r, spec, value)
    for value in r.listed(data.get("treasure")):
        _treasure(r, spec.treasure, value)
    return spec


def _contents(r: _Reader, spec: ThingSpec | MarkSpec, data: Map) -> None:
    """What is told of a thing, and what is kept in it."""
    spec.look = r.words(data.get("look"), "a text")
    for kept in r.listed(data.get("holds")):
        _treasure(r, spec.holds, kept)


def _thing(r: _Reader, spec: RoomSpec | LevelSpec, value: Any) -> None:
    hidden = False
    words = value
    data = Map()
    if isinstance(value, Map):
        data = r.keys(value, ("thing", "hidden", "look", "holds", "tag"),
                      "a thing")
        words = data.get("thing")
        hidden = "hidden" in data and r.yes(data["hidden"], "hidden")
    words = r.text(words, "a thing")
    if not words:
        return
    try:
        thing = ThingSpec(parse_phrase(words), words.line, hidden)
        _contents(r, thing, data)
        thing.tag = str(data.get("tag") or "")
        spec.things.append(thing)
    except PlacingError as e:
        r.wrong(words, str(e))


_COUNTED = re.compile(r"^(?:(\d+)\s*[x×]?\s+)?(.+?)(?:\s+x\s*(\d+))?$")


def _creature(r: _Reader, spec: RoomSpec, value: Any) -> None:
    """``skeleton x6``, ``6 skeleton``, or ``{is: skeleton, count: 6}``."""
    if isinstance(value, Text):
        match = _COUNTED.match(value.strip())
        if match is None:
            r.wrong(value, "a creature is a name and how many")
            return
        spec.creatures.append(CreatureSpec(
            match[2], int(match[1] or match[3] or 1), line=value.line))
        return
    data = r.keys(value, ("is", "count", "like", *_CREATURE_NOTES),
                  "a creature")
    if "is" not in data:
        r.wrong(value, 'a creature says what it is: "is: skeleton"')
        return
    spec.creatures.append(CreatureSpec(
        str(r.text(data["is"], "a creature")),
        r.number(data["count"], "a count", 1) if "count" in data else 1,
        str(data.get("like") or ""), data.line,
        {str(k): str(v) for k, v in data.items() if k in _CREATURE_NOTES}))


_COINS = ("gold", "silver", "copper")


def _treasure(r: _Reader, out: list[TreasureSpec], value: Any) -> None:
    """``{gold: 60}``, ``{gold: 2d6}``, ``{item: dagger}``, ``dagger``."""
    if isinstance(value, Text):
        out.append(TreasureSpec(
            "item", str(value), line=value.line))
        return
    data = r.keys(value, (*_COINS, "item", "value", "hidden", "name"),
                  "a treasure")
    kinds = [k for k in (*_COINS, "item") if k in data]
    if len(kinds) != 1:
        r.wrong(value, "a treasure is gold, silver, copper or an item")
        return
    kind = kinds[0]
    amount = str(r.text(data[kind], "an amount")) if kind != "item" else ""
    if amount and not re.fullmatch(r"\d+|\d+d\d+([+-]\d+)?", amount):
        r.wrong(data[kind], "an amount is a number or dice: 60, 2d6")
    out.append(TreasureSpec(
        kind, str(data["item"]) if kind == "item" else "", amount,
        "hidden" in data and r.yes(data["hidden"], "hidden"), data.line,
        {k: str(data[k]) for k in ("value", "name") if k in data}))


def _doors(r: _Reader, spec: LevelSpec, data: Any) -> None:
    if data is None:
        return
    if not isinstance(data, Map):
        r.wrong(data, 'doors go by the rooms they join: "5-6: iron"')
        return
    rooms = {p.id for p in spec.plan.rooms if p.numbered}
    for key, value in data.items():
        door = DoorSpec(line=key.line)
        if isinstance(value, Text):
            door.style = r.one_of(value, DOOR_STYLES, "door")
        else:
            fields = r.keys(value, ("is", "state", "look"), "a door")
            if "is" in fields:
                door.style = r.one_of(fields["is"], DOOR_STYLES, "door")
            if "state" in fields:
                door.state = r.one_of(
                    fields["state"], DOOR_STATES, "door state")
            door.look = r.words(fields.get("look"), "a text")
        if key == "default":
            spec.default_door = door
            continue
        pair = key.split("-")
        if len(pair) != 2 or not all(pair):
            r.wrong(key, "doors go by the rooms they join: 5-6")
            continue
        for number in pair:
            if number not in rooms:
                r.wrong(key, f"room {number} is not on the plan")
        spec.doors[tuple(sorted(pair, key=lambda n: (len(n), n)))] = door


def _check_links(r: _Reader, place: Place, data: Map) -> None:
    """``"<": cellers.down`` names the stairs at the other end."""
    for level in place.levels.values():
        for mark, target in level.links.items():
            at = Problem(level.line, 0, "")
            name, _, end = target.partition(".")
            other = place.levels.get(name)
            if not level.has_stairs(mark):
                r.wrong(at, f'level "{level.id}" links "{mark}" but has '
                        "no such stairs")
            elif other is None:
                r.wrong(at, f'no level is called "{name}"'
                        f"{did_you_mean(name, place.levels)}")
            elif end not in ("up", "down"):
                r.wrong(at, f'"{target}": say which stairs, '
                        f"{name}.up or {name}.down")
            elif not other.has_stairs("<" if end == "up" else ">"):
                r.wrong(at, f'level "{name}" has no stairs {end}')
