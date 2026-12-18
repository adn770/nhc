"""Placement in words: ``altar at north wall``, ``pillar in rows 2x3``.

A phrase is a thing, how many, and where. The grammar is small on
purpose; a mark in the plan is the way to be exact::

    THING [xN] [at WALL wall | along WALL wall | along walls
               | at centre | in corner NW | in corners
               | in rows AxB | at X:Y]
          [facing SIDE] [size N]

``X:Y`` count squares from the room's north-west, starting at 1. A
comma will do too, but inside ``[a, b]`` YAML takes it for itself.
"""

from __future__ import annotations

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
    where: str = ""         # wall, walls, centre, corner, corners, rows, at
    arg: str = ""           # north, nw, "2x3", "4,2"
    along: bool = False
    facing: str = ""
    size: float = 1.0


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
_SIZE = re.compile(r"\bsize (\d+(?:\.\d+)?)")
_ROWS = re.compile(r"\bin rows (\d+)\s*x\s*(\d+)\b")
_COUNT = re.compile(r"(?:^|\s)x\s*(\d+)\b")
_WHERE = (
    (re.compile(r"\b(at|along|against) (?:the )?(\w+) wall\b"), "wall"),
    (re.compile(r"\balong (?:the )?walls?\b"), "walls"),
    (re.compile(r"\bat (?:the )?cent(?:re|er)\b"), "centre"),
    (re.compile(r"\bin (?:the )?corner (\w+)\b"), "corner"),
    (re.compile(r"\bin (?:the )?corners\b"), "corners"),
    (re.compile(r"\bat (\d+)\s*[:,]\s*(\d+)\b"), "at"),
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
        if facing not in SIDES:
            raise PlacingError(
                f'"{facing}" is not a side{did_you_mean(facing, SIDES)}')
        rest = rest.replace(m[0], " ")
    if m := _SIZE.search(rest):
        size = float(m[1])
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
        elif kind == "at":
            arg = f"{m[1]},{m[2]}"
        rest = rest.replace(m[0], " ")
    word = " ".join(rest.split())
    if re.search(r"\b(at|in|along|against|on|near)\b", word):
        raise PlacingError(f'"{text.strip()}": where is that? Use a wall, '
                           "a corner, the centre, rows or X:Y")
    return Phrase(find_thing(word), count, where, arg, along, facing, size)


@dataclass
class Floor:
    """The squares of a room, and which of them are taken."""

    squares: set[Square]
    reserved: set[Square] = field(default_factory=set)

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
    spots = _spots(phrase, floor, rng)
    out = []
    # Grown about its middle, a big thing against a wall would go
    # through it: it is moved out until its back touches.
    out_by = 0.0
    if phrase.where in ("wall", "walls") and phrase.size > 1:
        out_by = max(0.0, (
            0.5 - THINGS[phrase.thing].back) * phrase.size - 0.46)
    for x, y, dx, dy, facing in spots:
        if out_by and facing:
            dx += SIDES[facing][0] * out_by
            dy += SIDES[facing][1] * out_by
        out.append(Decor(
            phrase.thing, x, y, facing=phrase.facing or facing,
            size=phrase.size, dx=dx, dy=dy))
        floor.reserved.add((x, y))
        if dx:
            floor.reserved.add((x + (1 if dx > 0 else -1), y))
        if dy:
            floor.reserved.add((x, y + (1 if dy > 0 else -1)))
    return out


_Spot = tuple[int, int, float, float, str]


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
            cover = {(x, y), (x + bool(dx), y), (x, y + bool(dy))}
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
