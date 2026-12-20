"""The text plan: one character to the square.

Turns rows of marks into squares, rooms, doors and stairs. It knows
nothing of levels; ``compile.py`` does the rest.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from nhc.authoring.problems import Problem
from nhc.dungeon.placing import OPPOSITE, SIDES, Square

FLOOR = "."
PASSAGE = "#"
WATER = "~"
DOOR = "+"
SECRET = "s"
OPEN = "/"
TRAP = "^"
RUBBLE = "%"
UP = "<"
DOWN = ">"
MOUTH = "@"

MARKS: dict[str, str] = {
    FLOOR: "floor", PASSAGE: "passage", WATER: "water", DOOR: "door",
    SECRET: "secret door", OPEN: "open door", TRAP: "trap",
    RUBBLE: "rubble", UP: "stairs up", DOWN: "stairs down",
    MOUTH: "a way out of a cave",
}
DOORS = {DOOR: "door_closed", SECRET: "door_secret", OPEN: "door_open"}


@dataclass
class PlanRoom:
    id: str                             # its number, as written
    squares: set[Square]
    label: tuple[float, float]          # centre of the number
    numbered: bool = True
    number: frozenset[Square] = frozenset()     # where it is written


@dataclass
class PlanDoor:
    at: Square
    feature: str                        # Tile.feature
    side: str                           # the edge it hangs from
    joins: tuple[str, str]              # room ids; "" is a passage


@dataclass
class Plan:
    rows: list[str]
    line: int = 0                       # of the first row in the file
    column: int = 0
    cave: bool = False
    # Some of the rooms are caves, though the level is not.
    caves: bool = False
    # Squares where the cave opens to the outside, and on what side.
    mouths: list[tuple[Square, str]] = field(default_factory=list)
    squares: dict[Square, str] = field(default_factory=dict)
    rooms: list[PlanRoom] = field(default_factory=list)
    doors: list[PlanDoor] = field(default_factory=list)
    marks: dict[str, list[Square]] = field(default_factory=dict)
    problems: list[Problem] = field(default_factory=list)

    @property
    def width(self) -> int:
        return max((len(r) for r in self.rows), default=0)

    @property
    def height(self) -> int:
        return len(self.rows)

    def problem(self, at: Square, message: str,
                warning: bool = False) -> None:
        self.problems.append(Problem(
            self.line + at[1], self.column + at[0], message, warning))

    def room_at(self, at: Square) -> PlanRoom | None:
        return next((r for r in self.rooms if at in r.squares), None)

    def stairs(self, mark: str) -> list[Square]:
        return [s for s, c in self.squares.items() if c == mark]


def neighbours(at: Square) -> list[Square]:
    return [(at[0] + dx, at[1] + dy) for dx, dy in SIDES.values()]


def patches(squares: set[Square]) -> list[set[Square]]:
    """Sets of squares that touch, in reading order."""
    left = set(squares)
    out: list[set[Square]] = []
    for start in sorted(squares, key=lambda s: (s[1], s[0])):
        if start not in left:
            continue
        left.discard(start)
        patch, todo = {start}, deque([start])
        while todo:
            for near in neighbours(todo.popleft()):
                if near in left:
                    left.discard(near)
                    patch.add(near)
                    todo.append(near)
        out.append(patch)
    return out


def parse_plan(
    text: str, *, line: int = 0, column: int = 0, cave: bool = False,
    caves: bool = False,
    things: frozenset[str] | set[str] = frozenset(),
) -> Plan:
    """Read a plan. ``things`` are the marks the file declares itself."""
    rows = [r.rstrip() for r in text.split("\n")]
    while rows and not rows[-1]:
        rows.pop()
    plan = Plan(rows, line, column, cave, caves)
    numbers: list[tuple[str, list[Square]]] = []
    unknown: dict[str, Square] = {}     # where each is first seen
    for y, row in enumerate(rows):
        x = 0
        while x < len(row):
            c = row[x]
            if c.isdigit():
                end = x
                while end < len(row) and row[end].isdigit():
                    end += 1
                at = [(i, y) for i in range(x, end)]
                numbers.append((row[x:end], at))
                for s in at:
                    plan.squares[s] = FLOOR
                x = end
                continue
            if c in things:
                plan.squares[x, y] = FLOOR
                plan.marks.setdefault(c, []).append((x, y))
            elif c in MARKS:
                plan.squares[x, y] = c
            elif c != " ":
                unknown.setdefault(c, (x, y))
            x += 1
    for c, at in unknown.items():
        plan.problem(at, f'unknown mark "{c}"; '
                     'say what it is under "marks"')
    _find_rooms(plan, numbers)
    _hang_doors(plan)
    _open_mouths(plan)
    return plan


_STEPS = {"north": (0, -1), "south": (0, 1), "west": (-1, 0),
          "east": (1, 0)}


def _open_mouths(plan: Plan) -> None:
    """The side each run of ``@`` opens on: away from the cave."""
    for patch in patches(
            {s for s, c in plan.squares.items() if c == MOUTH}):
        first = min(patch, key=lambda s: (s[1], s[0]))
        if not (plan.cave or plan.caves):
            plan.problem(first, '"@" is the mouth of a cave: '
                         'say "walls: cave"')
            continue

        def beyond(side: str) -> list[bool]:
            dx, dy = _STEPS[side]
            return [(x + dx, y + dy) in plan.squares for x, y in patch]

        opposite = {"north": "south", "south": "north",
                    "west": "east", "east": "west"}
        sides = [s for s in _STEPS
                 if not any(beyond(s)) and all(beyond(opposite[s]))]
        if not sides:
            plan.problem(first, 'the "@" of a mouth go in a line at the '
                         "edge of the cave, with floor behind each")
            continue
        plan.mouths += [(s, sides[0]) for s in sorted(patch)]


def _find_rooms(
    plan: Plan, numbers: list[tuple[str, list[Square]]],
) -> None:
    """Patches of floor, each with its number.

    Squares that are only stairs belong to the passage they end.
    """
    open_squares = {
        s for s, c in plan.squares.items()
        if c != PASSAGE and c not in DOORS}
    seen: dict[str, Square] = {}
    for number, at in numbers:
        if number in seen:
            plan.problem(at[0], f"room {number} is already on the plan")
        seen[number] = at[0]
    unnumbered = 0
    for patch in patches(open_squares):
        inside = [(n, at) for n, at in numbers if at[0] in patch]
        if not inside:
            if all(plan.squares[s] in (UP, DOWN) for s in patch):
                for s in patch:
                    if not any(plan.squares.get(n) in (PASSAGE, *DOORS)
                               for n in neighbours(s)):
                        plan.problem(s, "stairs that nothing reaches")
                continue
            unnumbered += 1
            xs = [x for x, _ in patch]
            ys = [y for _, y in patch]
            plan.rooms.append(PlanRoom(
                f"unnumbered-{unnumbered}", patch,
                ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2),
                numbered=False))
            continue
        if len(inside) > 1 and not plan.cave:
            names = " and ".join(n for n, _ in inside)
            plan.problem(
                inside[1][1][0], f"rooms {names} share one floor; part "
                'them with a door or a passage, or say "walls: cave"')
        parts = _share(patch, inside) if plan.cave else {
            inside[0][0]: patch}
        for n, at in inside:
            if n not in parts:
                continue
            middle = (at[0][0] + at[-1][0]) / 2
            plan.rooms.append(PlanRoom(
                n, parts[n], (middle, float(at[0][1])),
                number=frozenset(at)))


def _share(
    patch: set[Square], inside: list[tuple[str, list[Square]]],
) -> dict[str, set[Square]]:
    """Give each square of a cavern to the number nearest on foot."""
    owner: dict[Square, str] = {}
    todo: deque[Square] = deque()
    for number, at in inside:
        for s in at:
            owner[s] = number
            todo.append(s)
    while todo:
        s = todo.popleft()
        for near in neighbours(s):
            if near in patch and near not in owner:
                owner[near] = owner[s]
                todo.append(near)
    parts: dict[str, set[Square]] = {n: set() for n, _ in inside}
    for s, number in owner.items():
        parts[number].add(s)
    return parts


def _order(room: PlanRoom) -> tuple[int, int, str]:
    return (0 if room.numbered else 1,
            int(room.id) if room.id.isdigit() else 0, room.id)


def _hang_doors(plan: Plan) -> None:
    """Find the wall each door hangs from.

    The door's square is part of the passage; the door itself hangs on
    the edge of the room beside it. Between two rooms, on that of the
    lower number.
    """
    owner = {s: r for r in plan.rooms for s in r.squares}
    for at, mark in plan.squares.items():
        if mark not in DOORS:
            continue
        near = {side: (at[0] + dx, at[1] + dy)
                for side, (dx, dy) in SIDES.items()}
        rooms = {side: owner[s] for side, s in near.items() if s in owner}
        ways = [side for side, s in near.items() if s in plan.squares]
        name = MARKS[mark]
        if not rooms:
            plan.problem(at, f"a {name} has to touch a room")
            continue
        if len(ways) < 2:
            plan.problem(at, f"a {name} that leads nowhere")
            continue
        across = [side for side in rooms if OPPOSITE[side] in ways]
        if not across:
            across = sorted(rooms, key=lambda s: _order(rooms[s]))
        side = min(across, key=lambda s: _order(rooms[s]))
        # A passage that touches the room beside its door opens into it
        # there too, which is seldom meant.
        room = rooms[side]
        for s in near.values():
            if plan.squares.get(s) == PASSAGE and any(
                    n in room.squares for n in neighbours(s)):
                plan.problem(s, f"this passage runs along room {room.id} "
                             "and opens into it beside the door",
                             warning=True)
        other = rooms.get(OPPOSITE[side])
        if other is None:
            other = next((r for s, r in rooms.items()
                          if s != side and r is not rooms[side]), None)
        plan.doors.append(PlanDoor(
            at, DOORS[mark], side,
            (rooms[side].id, other.id if other else "")))
