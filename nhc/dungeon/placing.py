"""Placement in words: ``altar at north wall``, ``pillar in rows 2x3``.

A phrase is a thing, how many, and where. The grammar is small on
purpose; a mark in the plan is the way to be exact::

    THING [xN] [at WALL wall | along WALL wall | along walls
               | at centre | in corner NW | in corners
               | in rows AxB | at X:Y | on X:Y
               | in ring D [about X:Y] [from A [to B]]]
          [facing SIDE|in|out] [turned DEGREES] [size N] [long N] [deep N]

``X:Y`` count squares from the room's north-west, starting at 1. A
comma will do too, but inside ``[a, b]`` YAML takes it for itself.

``on X:Y`` is a point of the whole plan, in squares and fractions from
its corner, 0:0. ``in ring D`` spreads things about the middle of the
room, or about a point of the plan, on a circle D squares wide: all
round it, the first at the bearing A, or from one bearing to another.
They can face ``in`` or ``out``.

``size`` makes a thing bigger all round. ``long`` and ``deep`` give
its sides in whole squares, along its front and from front to back,
for what can have them (a table, a rug, a bridge).
"""

from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass, field

from nhc.dungeon.model import Decor
from nhc.rendering.things import THINGS
from nhc.utils.words import did_you_mean

Square = tuple[int, int]

SIDES: dict[str, Square] = {
    "north": (0, -1), "south": (0, 1), "west": (-1, 0), "east": (1, 0),
}
OPPOSITE = {"north": "south", "south": "north",
            "west": "east", "east": "west"}

CORNERS = {"nw": (0, 0), "ne": (1, 0), "sw": (0, 1), "se": (1, 1)}


class PlacingError(ValueError):
    """A phrase that cannot be understood, or has no room."""


@dataclass(frozen=True)
class Phrase:
    thing: str
    count: int | None = None
    where: str = ""         # wall, walls, centre, corner, corners, rows, at,
                            # on, ring
    arg: str = ""           # north, nw, "2x3", "4,2"
    along: bool = False
    facing: str = ""
    size: float = 1.0
    long: int = 1
    deep: int = 1
    turn: float = 0.0


# The wire has four bits for each side.
LONGEST = 8


def find_thing(word: str) -> str:
    """Thing id for a word in any of the languages."""
    key = word.strip().lower()
    slug = re.sub(r"[\s_]+", "-", key)
    if slug in THINGS:
        return slug
    for thing in THINGS.values():
        if key in (n.lower() for n in thing.names.values()):
            return thing.id
    if slug.endswith("s") and slug[:-1] in THINGS:
        return slug[:-1]
    names = list(THINGS) + [n for t in THINGS.values()
                            for n in t.names.values()]
    raise PlacingError(
        f'nothing is called "{word}"{did_you_mean(key, names)}')


_FACING = re.compile(r"\bfacing (\w+)")
_TURNED = re.compile(r"\bturned (-?\d+(?:\.\d+)?)")
_RING = re.compile(
    r"\bin (?:a )?ring (\d+(?:\.\d+)?)"
    r"(?: about (\d+(?:\.\d+)?):(\d+(?:\.\d+)?))?"
    r"(?: from (-?\d+(?:\.\d+)?)(?: to (-?\d+(?:\.\d+)?))?)?")
_SIZE = re.compile(r"\bsize (\d+(?:\.\d+)?)")
_LONG = re.compile(r"\b(long|deep) (\d+)\b")
_ROWS = re.compile(r"\bin rows (\d+)\s*x\s*(\d+)\b")
_COUNT = re.compile(r"(?:^|\s)x\s*(\d+)\b")
_WHERE = (
    (re.compile(r"\b(at|along|against) (?:the )?(\w+) wall\b"), "wall"),
    (re.compile(r"\balong (?:the )?walls?\b"), "walls"),
    (re.compile(r"\bat (?:the )?cent(?:re|er)\b"), "centre"),
    (re.compile(r"\bin (?:the )?corner (\w+)\b"), "corner"),
    (re.compile(r"\bin (?:the )?corners\b"), "corners"),
    (re.compile(r"\bat (\d+)\s*[:,]\s*(\d+)\b"), "at"),
    (re.compile(r"\bon (\d+(?:\.\d+)?):(\d+(?:\.\d+)?)"), "on"),
)


def parse_phrase(text: str) -> Phrase:
    rest = text.strip()
    facing = ""
    size = 1.0
    count: int | None = None
    where = arg = ""
    along = False
    if m := _FACING.search(rest):
        facing = m[1]
        if facing not in SIDES and facing not in ("in", "out"):
            raise PlacingError(
                f'"{facing}" is not a side{did_you_mean(facing, SIDES)}')
        rest = rest.replace(m[0], " ")
    turn = 0.0
    if m := _TURNED.search(rest):
        turn = float(m[1])
        rest = rest.replace(m[0], " ")
    if m := _RING.search(rest):
        # (width, first bearing, last one, and the point it is about)
        where, arg = "ring", ",".join(
            (m[1], m[4] or "0", m[5] or "", m[2] or "", m[3] or ""))
        rest = rest.replace(m[0], " ")
    if facing in ("in", "out") and where != "ring":
        raise PlacingError(f'things face "{facing}" in a ring')
    if m := _SIZE.search(rest):
        size = float(m[1])
        rest = rest.replace(m[0], " ")
    sides = {"long": 1, "deep": 1}
    while m := _LONG.search(rest):
        sides[m[1]] = int(m[2])
        if not 1 <= int(m[2]) <= LONGEST:
            raise PlacingError(
                f"a thing is 1 to {LONGEST} squares {m[1]}, not {m[2]}")
        rest = rest.replace(m[0], " ")
    if m := _ROWS.search(rest):
        where, arg = "rows", f"{int(m[1])}x{int(m[2])}"
        if "0" in arg.split("x"):
            raise PlacingError("rows of nothing")
        rest = rest.replace(m[0], " ")
    if m := _COUNT.search(rest):
        count = int(m[1])
        if not count:
            raise PlacingError("x0 places nothing")
        rest = rest.replace(m[0], " ")
    for pattern, kind in _WHERE:
        m = pattern.search(rest)
        if m is None or where:
            continue
        where = kind
        if kind == "wall":
            along, arg = m[1] == "along", m[2]
            if arg not in SIDES:
                raise PlacingError(
                    f'"{arg}" is not a side{did_you_mean(arg, SIDES)}')
        elif kind == "corner":
            arg = m[1]
            if arg not in CORNERS:
                raise PlacingError(
                    f'corners are nw, ne, sw and se, not "{arg}"')
        elif kind in ("at", "on"):
            arg = f"{m[1]},{m[2]}"
        rest = rest.replace(m[0], " ")
    if where == "on" and (count or 1) > 1:
        raise PlacingError("one thing goes on one point")
    word = " ".join(rest.split())
    if re.search(r"\b(at|in|along|against|on|near)\b", word):
        raise PlacingError(f'"{text.strip()}": where is that? Use a wall, '
                           "a corner, the centre, rows or X:Y")
    thing = find_thing(word)
    check_extent(thing, **sides)
    if THINGS[thing].span > 1:
        sides = dict.fromkeys(sides, THINGS[thing].span)
    return Phrase(thing, count, where, arg, along, facing, size, **sides,
                  turn=turn)


def check_extent(thing: str, long: int, deep: int) -> None:
    if (long > 1 or deep > 1) and not THINGS[thing].grows:
        raise PlacingError(
            f'"{thing}" has one shape: "size" makes it bigger')


@dataclass
class Floor:
    """The squares of a room, and which of them are taken."""

    squares: set[Square]
    reserved: set[Square] = field(default_factory=set)
    # Where the plan starts, for what is placed on a point of it, and
    # the middle of the room when its squares do not say it well.
    origin: int = 0
    middle: tuple[float, float] | None = None

    def __post_init__(self) -> None:
        xs = [x for x, _ in self.squares]
        ys = [y for _, y in self.squares]
        self.x0, self.x1 = min(xs), max(xs)
        self.y0, self.y1 = min(ys), max(ys)

    def free(self, s: Square) -> bool:
        return s in self.squares and s not in self.reserved

    def wall(self, side: str) -> list[Square]:
        """Squares against the walls of one side, in reading order."""
        dx, dy = SIDES[side]
        return sorted(
            (s for s in self.squares
             if (s[0] + dx, s[1] + dy) not in self.squares),
            key=lambda s: (s[1], s[0]))

    def nearest(self, x: float, y: float) -> Square | None:
        free = [s for s in self.squares if s not in self.reserved]
        if not free:
            return None
        return min(free, key=lambda s: (
            (s[0] - x) ** 2 + (s[1] - y) ** 2, s[1], s[0]))


def _centred(values: list[int]) -> tuple[int, float]:
    """Middle of a run of squares: a square, and half a step if even."""
    mid = (values[0] + values[-1]) / 2
    base = int(mid)
    return base, mid - base


def _spread(squares: list[Square], count: int) -> list[Square]:
    """``count`` squares of a list, evenly apart."""
    n = len(squares)
    if count >= n:
        return squares
    return [squares[int((i + 0.5) * n / count)] for i in range(count)]


def place(
    phrase: Phrase, floor: Floor, rng: random.Random,
) -> list[Decor]:
    """Squares for a phrase. Takes them from ``floor``."""
    if phrase.where in ("on", "ring") or (
            phrase.where == "centre" and floor.middle
            and (phrase.count or 1) == 1):
        return _points(phrase, floor)
    big = phrase.long > 1 or phrase.deep > 1
    spots = (_big_spots if big else _spots)(phrase, floor, rng)
    flat = THINGS[phrase.thing].flat
    out = []
    # Grown about its middle, a big thing against a wall would go
    # through it: it is moved out until its back touches.
    out_by = 0.0
    if phrase.where in ("wall", "walls") and phrase.size > 1:
        half = phrase.deep / 2
        out_by = max(0.0, (
            half - THINGS[phrase.thing].back) * phrase.size - half + 0.04)
    for x, y, dx, dy, facing in spots:
        if out_by and facing:
            dx += SIDES[facing][0] * out_by
            dy += SIDES[facing][1] * out_by
        out.append(Decor(
            phrase.thing, x, y, facing=phrase.facing or facing,
            size=phrase.size, dx=dx, dy=dy, turn=phrase.turn,
            long=phrase.long, deep=phrase.deep))
        if flat:
            continue            # other things may stand on it
        if big:
            floor.reserved |= covered(out[-1])
            continue
        floor.reserved.add((x, y))
        if dx:
            floor.reserved.add((x + (1 if dx > 0 else -1), y))
        if dy:
            floor.reserved.add((x, y + (1 if dy > 0 else -1)))
        if dx and dy:
            floor.reserved.add((x + (1 if dx > 0 else -1),
                                y + (1 if dy > 0 else -1)))
    return out


def _points(phrase: Phrase, floor: Floor) -> list[Decor]:
    """Things on points of the plan instead of squares."""
    spots: list[tuple[float, float, float]] = []
    if phrase.where == "centre":
        spots = [(*floor.middle, 0.0)]
    elif phrase.where == "on":
        a, b = (float(n) for n in phrase.arg.split(","))
        spots = [(a + floor.origin, b + floor.origin, 0.0)]
    else:
        across, first, last, *about = phrase.arg.split(",")
        a, b = float(across), float(first)
        if about[0]:
            x, y = (float(n) + floor.origin for n in about)
        else:
            x, y = floor.middle or (
                (floor.x0 + floor.x1 + 1) / 2, (floor.y0 + floor.y1 + 1) / 2)
        n = phrase.count or 6
        step = ((float(last) - b) % 360 / max(1, n - 1) if last
                else 360 / n)
        for i in range(n):
            bearing = math.radians(b + step * i)
            # Unturned, a thing looks south: to the middle from the north.
            turn = math.degrees(bearing) if phrase.facing == "in" else (
                math.degrees(bearing) + 180 if phrase.facing == "out"
                else 0.0)
            spots.append((x + a / 2 * math.sin(bearing),
                          y - a / 2 * math.cos(bearing), turn))
    out = []
    for x, y, turn in spots:
        square = (math.floor(x), math.floor(y))
        if square not in floor.squares:
            raise PlacingError(
                f"{x - floor.origin:g}:{y - floor.origin:g} is outside "
                "the room")
        out.append(Decor(
            phrase.thing, *square,
            facing="" if phrase.facing in ("in", "out") else phrase.facing,
            size=phrase.size, dx=x - square[0] - 0.5, dy=y - square[1] - 0.5,
            turn=(turn + phrase.turn) % 360,
            long=phrase.long, deep=phrase.deep))
        if not THINGS[phrase.thing].flat:
            floor.reserved |= covered(out[-1]) | {square}
    return out


def spread(decor: Decor) -> set[Square]:
    """The squares a thing is drawn over, with its ``size``."""
    w, h = _across(decor.long, decor.deep, decor.facing)
    # Things stand a little clear of the edges of their square.
    w, h = w * decor.size - 0.3, h * decor.size - 0.3
    x, y = decor.x + 0.5 + decor.dx, decor.y + 0.5 + decor.dy
    return {
        (i, j)
        for i in range(math.floor(x - w / 2), math.ceil(x + w / 2))
        for j in range(math.floor(y - h / 2), math.ceil(y + h / 2))}


_Spot = tuple[int, int, float, float, str]


def _across(long: int, deep: int, facing: str) -> tuple[int, int]:
    """Width and height on the map of what is turned to ``facing``."""
    return (deep, long) if facing in ("east", "west") else (long, deep)


def covered(decor: Decor) -> set[Square]:
    """The squares a thing stands on, whatever its ``size``."""
    w, h = _across(decor.long, decor.deep, decor.facing)
    left = math.ceil(decor.x + decor.dx - (w - 1) / 2 - 0.01)
    top = math.ceil(decor.y + decor.dy - (h - 1) / 2 - 0.01)
    return {(left + i, top + j) for i in range(w) for j in range(h)}


def _big_spots(
    phrase: Phrase, floor: Floor, rng: random.Random,
) -> list[_Spot]:
    """Places for things of several squares: whole, and on free floor.

    Each wish is a point; the thing goes to the nearest place where it
    fits.
    """
    out: list[_Spot] = []
    taken: set[Square] = set()

    def places(facing: str, wall: str = "") -> list[tuple]:
        w, h = _across(phrase.long, phrase.deep, facing)
        found = []
        for x in range(floor.x0, floor.x1 - w + 2):
            for y in range(floor.y0, floor.y1 - h + 2):
                cells = {(x + i, y + j) for i in range(w) for j in range(h)}
                if not all(floor.free(c) for c in cells) or cells & taken:
                    continue
                if wall:
                    dx, dy = SIDES[wall]
                    back = {c for c in cells
                            if (c[0] + dx, c[1] + dy) not in cells}
                    if any((c[0] + dx, c[1] + dy) in floor.squares
                           for c in back):
                        continue
                found.append((x + (w - 1) / 2, y + (h - 1) / 2, cells))
        return found

    def take(spot: tuple, facing: str) -> None:
        cx, cy, cells = spot
        taken.update(cells)
        x, y = int(cx), int(cy)
        out.append((x, y, cx - x, cy - y, facing))

    def nearest(x: float, y: float, facing: str, wall: str = "",
                within: float = math.inf) -> bool:
        def far(p: tuple) -> tuple:
            return ((p[0] - x) ** 2 + (p[1] - y) ** 2, p[1], p[0])
        found = [p for p in places(facing, wall)
                 if max(abs(p[0] - x), abs(p[1] - y)) <= within]
        if found:
            take(min(found, key=far), facing)
        return bool(found)

    no_room = PlacingError(
        f'no room for "{phrase.thing}", {phrase.long} long and '
        f"{phrase.deep} deep")
    mid_x, mid_y = (floor.x0 + floor.x1) / 2, (floor.y0 + floor.y1) / 2
    count = phrase.count or 1
    facing = phrase.facing
    w, h = _across(phrase.long, phrase.deep, facing)
    if phrase.where in ("wall", "walls"):
        sides = [phrase.arg] if phrase.arg else list(SIDES)
        each = count if phrase.arg else 1
        if not phrase.arg:
            sides = sides[:phrase.count or 4]
        for side in sides:
            flat_wall = side in ("north", "south")
            edge = {"north": floor.y0, "south": floor.y1,
                    "west": floor.x0, "east": floor.x1}[side]
            lo, size = ((floor.x0, floor.x1 - floor.x0 + 1) if flat_wall
                        else (floor.y0, floor.y1 - floor.y0 + 1))
            for i in range(each):
                at = lo + size * (2 * i + 1) / (2 * each) - 0.5
                if not nearest(*((at, edge) if flat_wall else (edge, at)),
                               facing or OPPOSITE[side], side):
                    raise no_room
    elif phrase.where == "centre":
        for _ in range(count):
            if not nearest(mid_x, mid_y, facing):
                raise no_room
    elif phrase.where in ("corner", "corners"):
        names = [phrase.arg] * count if phrase.arg else list(CORNERS)
        for name in names:
            i, j = CORNERS[name]
            if not nearest(floor.x1 - (w - 1) / 2 if i
                           else floor.x0 + (w - 1) / 2,
                           floor.y1 - (h - 1) / 2 if j
                           else floor.y0 + (h - 1) / 2, facing):
                raise no_room
    elif phrase.where == "rows":
        a, b = (int(n) for n in phrase.arg.split("x"))
        for j in range(b):
            for i in range(a):
                nearest(
                    floor.x0 + (floor.x1 - floor.x0 + 1) * (i + 1) / (a + 1)
                    - 0.5,
                    floor.y0 + (floor.y1 - floor.y0 + 1) * (j + 1) / (b + 1)
                    - 0.5, facing, within=0.5)
        if not out:
            raise PlacingError("the rows do not fit the room")
    elif phrase.where == "at":
        i, j = (int(n) for n in phrase.arg.split(","))
        x, y = floor.x0 + i - 1, floor.y0 + j - 1
        cells = {(x + c, y + r) for c in range(w) for r in range(h)}
        if not cells <= floor.squares:
            raise PlacingError(f"at {i}:{j} it goes out of the room")
        take((x + (w - 1) / 2, y + (h - 1) / 2, cells), facing)
    else:
        for _ in range(count):
            found = places(facing)
            if not found:
                raise no_room
            take(rng.choice(found), facing)
    return out


def _spots(
    phrase: Phrase, floor: Floor, rng: random.Random,
) -> list[_Spot]:
    count = phrase.count
    thing = THINGS[phrase.thing]
    if phrase.where == "wall":
        side = phrase.arg
        row = [s for s in floor.wall(side) if floor.free(s)]
        away = OPPOSITE[side]
        if not row:
            raise PlacingError(f"no room at the {side} wall")
        if phrase.along or (count or 1) > 1:
            chosen = _spread(row, count or len(row))
            _enough(chosen, count, phrase)
            return [(x, y, 0.0, 0.0, away) for x, y in chosen]
        # One thing stands in the middle of the wall.
        flat = side in ("north", "south")
        lane = [s for s in row if s[1 if flat else 0] == (
            min if side in ("north", "west") else max
        )(r[1 if flat else 0] for r in row)]
        run = sorted(s[0 if flat else 1] for s in lane)
        base, half = _centred(run)
        line = lane[0][1 if flat else 0]
        at = (base, line) if flat else (line, base)
        pair = (at[0] + 1, at[1]) if flat else (at[0], at[1] + 1)
        if floor.free(at) and (not half or floor.free(pair)):
            return [(*at, half if flat else 0.0,
                     0.0 if flat else half, away)]
        at = min(lane, key=lambda s: abs(s[0 if flat else 1] - base))
        return [(*at, 0.0, 0.0, away)]
    if phrase.where == "walls" or (not phrase.where and thing.wall):
        ring = [(s, side) for side in SIDES for s in floor.wall(side)
                if floor.free(s)]
        seen: set[Square] = set()
        ring = [r for r in ring if not (r[0] in seen or seen.add(r[0]))]
        wanted = count or (len(ring) if phrase.where else 1)
        step = len(ring) / wanted if ring else 0
        chosen_ring = ring if wanted >= len(ring) else [
            ring[int((i + 0.5) * step)] for i in range(wanted)]
        _enough(chosen_ring, count, phrase)
        return [(*s, 0.0, 0.0, OPPOSITE[side]) for s, side in chosen_ring]
    if phrase.where == "centre":
        (x, dx), (y, dy) = (
            _centred([floor.x0, floor.x1]), _centred([floor.y0, floor.y1]))
        if (count or 1) == 1:
            cover = {(x, y), (x + bool(dx), y), (x, y + bool(dy)),
                     (x + bool(dx), y + bool(dy))}
            if all(floor.free(s) for s in cover):
                return [(x, y, dx, dy, "")]
        out = []
        taken: set[Square] = set()
        for _ in range(count or 1):
            s = Floor(floor.squares, floor.reserved | taken).nearest(
                x + dx, y + dy)
            if s is None:
                raise PlacingError("no room left")
            taken.add(s)
            out.append((*s, 0.0, 0.0, ""))
        return out
    if phrase.where in ("corner", "corners"):
        corners = [phrase.arg] if phrase.where == "corner" else list(CORNERS)
        out = []
        taken = set()
        each = (count or 1) if phrase.where == "corner" else 1
        for name in corners:
            i, j = CORNERS[name]
            cx = floor.x1 if i else floor.x0
            cy = floor.y1 if j else floor.y0
            for _ in range(each):
                s = Floor(floor.squares, floor.reserved | taken).nearest(
                    cx, cy)
                if s is None:
                    raise PlacingError("no room left in the corner")
                taken.add(s)
                out.append((*s, 0.0, 0.0, "north" if j else "south"))
        return out
    if phrase.where == "rows":
        a, b = (int(n) for n in phrase.arg.split("x"))
        out = []
        width, height = floor.x1 - floor.x0 + 1, floor.y1 - floor.y0 + 1
        for j in range(b):
            for i in range(a):
                fx = floor.x0 + width * (i + 1) / (a + 1) - 0.5
                fy = floor.y0 + height * (j + 1) / (b + 1) - 0.5
                # On squares or between two of them: halves only.
                fx, fy = round(fx * 2) / 2, round(fy * 2) / 2
                x, y = int(fx), int(fy)
                # What already stands in the way leaves a gap.
                cover = {(x, y), (x + (fx > x), y), (x, y + (fy > y)),
                         (x + (fx > x), y + (fy > y))}
                if all(floor.free(s) for s in cover):
                    out.append((x, y, fx - x, fy - y, ""))
        if not out:
            raise PlacingError("the rows do not fit the room")
        return out
    if phrase.where == "at":
        i, j = (int(n) for n in phrase.arg.split(","))
        at = (floor.x0 + i - 1, floor.y0 + j - 1)
        if at not in floor.squares:
            raise PlacingError(f"{phrase.arg} is outside the room")
        return [(*at, 0.0, 0.0, "")]
    # Nowhere in particular: scattered.
    free = sorted(s for s in floor.squares if s not in floor.reserved)
    wanted = count or 1
    if wanted > len(free):
        raise PlacingError(
            f"only {len(free)} free squares for {wanted}")
    return [(*s, 0.0, 0.0, rng.choice(list(SIDES)))
            for s in rng.sample(free, wanted)]


def _enough(chosen: list, count: int | None, phrase: Phrase) -> None:
    if count and len(chosen) < count:
        raise PlacingError(
            f"room for {len(chosen)} {phrase.thing}, not {count}")
