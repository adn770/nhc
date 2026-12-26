"""Roll, keep, edit: write a generated level as a place file.

The plan, the rooms, the doors, what stands in them and who lives there
become text that compiles back to the same squares, ready to be changed
by hand. What the format cannot say (patches of grass) is left out, and
noted at the top of the file.
"""

from __future__ import annotations

import re
import string
from collections import Counter

from nhc.authoring.plan import MARKS
from nhc.dungeon.generators.cellular import CaveShape
from nhc.dungeon.model import Decor, Level, Room, SurfaceType, Terrain
from nhc.dungeon.placing import SIDES, Square, covered
from nhc.rendering.things import THINGS

_DOORS = {"door_closed": "+", "door_locked": "+", "door_secret": "s",
          "door_open": "/"}
_STAIRS = {"stairs_up": "<", "stairs_down": ">"}
_GROUND = {Terrain.LAVA: "lava", Terrain.CHASM: "chasm"}
# (with the Greek ones that are like no other, for a floor full of things)
_LETTERS = [c for c in string.ascii_uppercase + string.ascii_lowercase
            + "ΓΔΘΛΞΠΣΦΨΩαβγδεζηθλμξπρστφχψω" if c not in MARKS]


def freeze(level: Level, place_id: str, seed: int = 0) -> str:
    """The text of a place file for ``level``."""
    notes: list[str] = []
    cave = any(isinstance(r.shape, CaveShape) for r in level.rooms)
    marks, legend = _things(level, notes)
    squares = _squares(level, marks, notes)
    numbered = _number(level, squares, notes)
    xs, ys = [x for x, _ in squares], [y for _, y in squares]
    rows = [
        "".join(squares.get((x, y), " ")
                for x in range(min(xs), max(xs) + 1)).rstrip()
        for y in range(min(ys), max(ys) + 1)]
    out = [f"# {n}" for n in notes]
    out += [f"place: {place_id}", f"seed: {seed}"]
    if cave:
        out.append("walls: cave")
    elif level.metadata.theme != "dungeon":
        out.append(f"theme: {level.metadata.theme}")
    out += ["plan: |"] + [f"  {row}".rstrip() for row in rows]
    out += _stairs(level)
    if legend:
        out.append("marks:")
        out += [f"  {letter}: {what}" for letter, what in legend]
    rooms = []
    for number, room in numbered:
        rooms += _room(level, number, room)
    if rooms:
        out += ["rooms:"] + rooms
    out += _locked(level, numbered)
    return "\n".join(out) + "\n"


def _stairs(level: Level) -> list[str]:
    """What the stairs are, when they are more than a flight."""
    said = {}
    for at, look in level.stair_looks.items():
        words = [look.style] if look.style else []
        if look.going:
            words.append(f"going {look.going}")
        if look.size != 1.0:
            words.append(f"size {look.size:.2g}")
        mark = _STAIRS.get(level.tile_at(*at).feature or "")
        if words and mark:
            said.setdefault(mark, " ".join(words))
    if not said:
        return []
    return ["stairs: {" + ", ".join(
        f'"{m}": {w}' for m, w in sorted(said.items())) + "}"]


def _squares(level: Level, marks: dict[Square, str],
             notes: list[str]) -> dict[Square, str]:
    """Every square of the plan, as its mark."""
    squares: dict[Square, str] = {}
    lost: Counter[str] = Counter()
    mouths = {(x, y) for x, y, _ in level.mouths}
    traps = {(e.x, e.y) for e in level.entities
             if e.entity_id.startswith("trap_")}
    for x, y, tile in level.iter_world():
        if tile.terrain in (Terrain.VOID, Terrain.WALL):
            continue
        if tile.terrain is Terrain.WATER:
            mark = "~"
        elif tile.terrain in _GROUND:
            mark = marks[x, y]
        elif tile.feature in _DOORS:
            mark = _DOORS[tile.feature]
        elif tile.surface_type in (SurfaceType.CORRIDOR, SurfaceType.TRACK):
            mark = "#"
        else:
            mark = _STAIRS.get(tile.feature or "", ".")
        if mark == "#" and tile.feature in _STAIRS:
            mark = _STAIRS[tile.feature]
        if mark == "." and (x, y) in mouths:
            mark = "@"
        elif mark == "." and (x, y) in marks:
            mark = marks[x, y]
        elif mark == "." and (x, y) in traps:
            mark = "^"
        if tile.terrain is Terrain.GRASS:
            lost[tile.terrain.name.lower()] += 1
        squares[x, y] = mark
    notes += [f"{n} squares of {what} were written as floor"
              for what, n in sorted(lost.items())]
    return squares


def _cramped(room: Room, squares: dict[Square, str]) -> bool:
    """Whether a number of two figures does not fit in a room."""
    own = {s for s in room.floor_tiles() if squares.get(s) == "."}
    return not any((x + 1, y) in own for x, y in own)


def _number(level: Level, squares: dict[Square, str], notes: list[str],
            ) -> list[tuple[int, Room]]:
    """Write the rooms' numbers on free floor near their middles. Those
    with little of it come first, for the numbers of one figure."""
    numbered = []
    order = sorted(level.rooms, key=lambda r: (r.rect.y, r.rect.x))
    if len(order) > 9:
        order.sort(key=lambda r: not _cramped(r, squares))
    for room in order:
        own = {s for s in room.floor_tiles() if squares.get(s) == "."}
        number = len(numbered) + 1
        text = str(number)
        cx, cy = room.rect.center
        spots = [
            (x, y) for x, y in own
            if all((x + i, y) in own for i in range(len(text)))]
        if not spots:
            # No room to write it: it stays unnumbered.
            own = room.floor_tiles()
            lost = Counter(e.entity_id for e in level.entities
                           if (e.x, e.y) in own
                           and e.entity_type in ("creature", "item"))
            notes += [f"{n} {what} in a room too full to have a number "
                      "was left out" for what, n in sorted(lost.items())]
            continue
        x, y = min(spots, key=lambda s: (
            abs(s[0] - cx) + abs(s[1] - cy), s[1], s[0]))
        for i, digit in enumerate(text):
            squares[x + i, y] = digit
        numbered.append((number, room))
    return numbered


def _things(level: Level, notes: list[str],
            ) -> tuple[dict[Square, str], list[tuple[str, str]]]:
    """A letter for each kind of thing, and where each stands."""
    marks: dict[Square, str] = {}
    letters: dict[str, str] = {}
    moved = 0
    # A plan has no way to say what lies in a passage or on a table.
    decors: list[Decor] = []
    away: Counter[str] = Counter()
    for decor in level.decor:
        if _in_passage(level, decor.x, decor.y):
            away[f"a {decor.thing} in a passage"] += 1
        elif THINGS[decor.thing].laid:
            away[f"a {decor.thing} on a table"] += 1
        else:
            decors.append(decor)
    notes += [f"{what} was left out" + (f", {n} times" if n > 1 else "")
              for what, n in sorted(away.items())]
    for x, y, tile in level.iter_world():
        if tile.terrain in _GROUND:
            what = _GROUND[tile.terrain]
            marks[x, y] = letters.setdefault(
                what, _LETTERS[len(letters)])
    for decor in decors:
        if decor.long == decor.deep == 1:
            continue
        # Drawn on the plan, square by square, as one joined thing.
        cells = covered(decor)
        if any(c in marks or not _bare(level, *c) for c in cells):
            notes.append(f"a {decor.thing} had no clear floor and was "
                         "left out")
            continue
        what = (f"{{thing: {decor.thing}, "
                f"facing: {decor.facing or 'south'}, join: yes}}")
        near = {marks.get((x + dx, y + dy)) for x, y in cells
                for dx, dy in SIDES.values()}
        key = what
        while letters.get(key) in near and key in letters:
            key += " "              # a letter of its own, not to merge
        if key not in letters and len(letters) == len(_LETTERS):
            notes.append(f"a {decor.thing} was left out: no letter left")
            continue
        letter = letters.setdefault(key, _LETTERS[len(letters) % len(_LETTERS)])
        marks.update(dict.fromkeys(cells, letter))
    for decor in decors:
        if decor.long > 1 or decor.deep > 1:
            continue
        what = f"{{thing: {decor.thing}"
        if decor.facing:
            what += f", facing: {decor.facing}"
        if decor.size != 1.0:
            what += f", size: {decor.size:.2g}"
        what += "}"
        if what == f"{{thing: {decor.thing}}}":
            what = decor.thing
        if what not in letters:
            if len(letters) < len(_LETTERS):
                letters[what] = _LETTERS[len(letters)]
            else:
                # The same thing, though it faces another way.
                alike = re.compile(rf"({{thing: )?{decor.thing}(?![\w-])")
                what = next((w for w in letters if alike.match(w)
                             and "join" not in w), "")
        # Two things on a square: the second goes beside it.
        at = next((
            (decor.x + dx, decor.y + dy)
            for dx, dy in ((0, 0), *SIDES.values())
            if (decor.x + dx, decor.y + dy) not in marks
            and (dx == dy == 0 or _bare(level, decor.x + dx, decor.y + dy))),
            None)
        if not what or at is None:
            notes.append(f"a {decor.thing} was left out: "
                         + ("no square for it" if what else "no letter left"))
            continue
        moved += bool(decor.dx or decor.dy)
        marks[at] = letters[what]
    if moved:
        notes.append(f"{moved} things stood between two squares and now "
                     "stand on one")
    return marks, [(letter, what.strip())
                   for what, letter in letters.items()]


def _in_passage(level: Level, x: int, y: int) -> bool:
    tile = level.tile_at(x, y)
    return tile is not None and tile.surface_type in (
        SurfaceType.CORRIDOR, SurfaceType.TRACK)


def _bare(level: Level, x: int, y: int) -> bool:
    """True for plain room floor, which a mark can stand on."""
    tile = level.tile_at(x, y)
    return (tile is not None and tile.terrain is Terrain.FLOOR
            and not tile.feature and not _in_passage(level, x, y))


def _room(level: Level, number: int, room: Room) -> list[str]:
    own = room.floor_tiles()
    here = [e for e in level.entities if (e.x, e.y) in own]
    creatures = Counter(
        e.entity_id for e in here if e.entity_type == "creature")
    treasure = [
        f"{{gold: {e.extra.get('gold_dice', '1d6')}}}"
        if e.entity_id == "gold" else e.entity_id
        for e in here if e.entity_type == "item"]
    fields = []
    if room.floor:
        fields.append(f"floor: {room.floor}")
    if creatures:
        fields.append("creatures: [" + ", ".join(
            f"{c} x{n}" if n > 1 else c
            for c, n in creatures.items()) + "]")
    if treasure:
        fields.append("treasure: [" + ", ".join(treasure) + "]")
    if not fields:
        return []
    return [f"  {number}:"] + [f"    {f}" for f in fields]


def _locked(level: Level, numbered: list[tuple[int, Room]]) -> list[str]:
    """Locked doors cannot be told on the plan; say how many there are."""
    count = sum(t.feature == "door_locked" for t in level.iter_tiles())
    if not count:
        return []
    return [f"# {count} doors were locked. To lock one, under \"doors\":",
            "#   1-2: {state: locked}"]
