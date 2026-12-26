"""What stands on the roofs of a site: chimneys over the fires inside,
windows to the light, dormers, weathervanes, nests, what the years
have left, and now and then a cat."""

from __future__ import annotations

from typing import Any
from zlib import crc32

from nhc.dungeon.model import Decor, LShape, RectShape

_FIRES = frozenset({"hearth", "oven", "stove"})
_SMOKING = 6            # of ten houses
_CHIMNEY = 1.6          # larger than its fire, to be seen on a map
_OFF_EAVES = 0.5        # squares
# A house has one flue for all its fires, a large one two, well apart.
_LARGE = 90             # squares
_APART = 4

_DARK_ROOFS = frozenset({"thatch", "wood"})     # no glass in these
_WINDOWS = 4            # of ten houses
_VANES = 4              # of ten pointed roofs; and nests on
_NESTS = 1
_CATS = 1               # of ten houses
_DORMERS = 6            # of ten houses with a slope for them
_BETWEEN = 6            # squares from one to the next
_DEEP = 3.5             # from the ridge to the eaves, at the least
_MOSSY, _PATCHED, _ROOST = 4, 2, 2      # of ten houses
_LEAST = 6              # squares, for a roof to have a slope with room

Square = tuple[int, int]


def on_the_roofs(site: Any) -> list[Any]:
    out: list[Any] = []
    for building in getattr(site, "buildings", None) or []:
        if getattr(building, "roofless", False) or not building.floors:
            continue
        flues = _flues(building)
        out += flues + _finery(building, flues)
    return out


def chimneys(site: Any) -> list[Any]:
    """Each over a fire that there is inside, so that who sees the roof
    knows where the kitchen is."""
    return [d for d in on_the_roofs(site) if "chimney" in d.thing]


def _number(building: Any, what: str) -> int:
    """Always the same for a building, with no generator to share."""
    return crc32(f"{building.id}:{what}".encode())


def _luck(building: Any, what: str) -> int:
    return _number(building, what) % 10


def _pick(building: Any, what: str, squares: list[Square]) -> Square:
    return squares[_number(building, f"{what} at") % len(squares)]


def _flues(building: Any) -> list[Any]:
    inside = building.base_shape.floor_tiles(building.base_rect)

    def clear(x: int, y: int, i: int, j: int) -> float:
        """How far to move off the eaves, that way."""
        return _OFF_EAVES * (((x - i, y - j) not in inside)
                             - ((x + i, y + j) not in inside))

    fires = [d for d in building.floors[0].decor
             if d.thing in _FIRES and (d.x, d.y) in inside]
    chosen = fires[:1]
    if len(inside) >= _LARGE:
        chosen += [d for d in fires[1:] if max(
            abs(d.x - fires[0].x), abs(d.y - fires[0].y)) >= _APART][:1]
    smokes = crc32(building.id.encode()) % 10 < _SMOKING
    return [
        Decor("smoking-chimney" if smokes and n == 0 else "chimney",
              fire.x, fire.y, size=_CHIMNEY,
              dx=clear(fire.x, fire.y, 1, 0), dy=clear(fire.x, fire.y, 0, 1))
        for n, fire in enumerate(chosen)]


def _finery(building: Any, flues: list[Any]) -> list[Any]:
    """Only on the usual roofs, whose slopes and tops are known."""
    rect, shape = building.base_rect, building.base_shape
    if (getattr(building, "roof_style", None)
            or not isinstance(shape, (RectShape, LShape))
            or min(rect.width, rect.height) < _LEAST):
        return []
    out: list[Any] = []
    pointed = isinstance(shape, RectShape) and rect.width == rect.height
    if pointed:
        luck = _luck(building, "top")
        thing = ("stork-nest" if luck < _NESTS else
                 "weathervane" if luck < _NESTS + _VANES else "")
        x, y = rect.x + rect.width // 2, rect.y + rect.height // 2
        half = 0.0 if rect.width % 2 else -0.5
        if thing and _free(x, y, flues, 2):
            out.append(Decor(thing, x, y, size=1.5, dx=half, dy=half))
    out += _dormers(building, flues + out)
    slopes = [s for s in _slopes(building) if _free(*s, flues + out, 3)]
    if (slopes and _luck(building, "window") < _WINDOWS
            and building.roof_material not in _DARK_ROOFS):
        x, y = _pick(building, "skylight", slopes)
        out.append(Decor("skylight", x, y, size=1.3))
        slopes = [s for s in slopes if _free(*s, out, 3)]
    out += _pigeons(building, flues + out)
    for thing, share in (
            ("roof-moss", _MOSSY), ("roof-patch", _PATCHED)):
        if slopes and _luck(building, thing) < share:
            x, y = _pick(building, thing, slopes)
            out.append(Decor(
                thing, x, y, size=(2.0 if thing == "roof-moss" else 1.3)
                + _number(building, thing) % 9 / 10))
            slopes = [s for s in slopes if _free(*s, out, 3)]
    if slopes and _luck(building, "cat") < _CATS:
        x, y = _pick(building, "cat", slopes)
        out.append(Decor(
            "cat", x, y, size=1.5, turn=float(_number(building, "turn") % 360)))
    return out


def _ridged(building: Any) -> bool:
    rect = building.base_rect
    return (isinstance(building.base_shape, RectShape)
            and rect.width != rect.height)


def _dormers(building: Any, others: list[Any]) -> list[Any]:
    """A row of them half way down a slope, or down both; on a pointed
    roof, one to each side."""
    if (not isinstance(building.base_shape, RectShape)
            or _luck(building, "dormers") >= _DORMERS):
        return []
    rect = building.base_rect
    long, short = max(rect.width, rect.height), min(rect.width, rect.height)
    if short / 2 < _DEEP + (0 if _ridged(building) else 1):
        return []
    cx, cy = rect.x + (rect.width - 1) / 2, rect.y + (rect.height - 1) / 2
    down = short / 4 + 0.3
    if _ridged(building):
        count = max(1, min(4, long // _BETWEEN))
        step = long / count
        along = [(n - (count - 1) / 2) * step for n in range(count)]
        ways = (1, -1) if _luck(building, "both slopes") < 5 else (1,)
        flat = rect.width > rect.height
        at = [((a, way * down) if flat else (way * down, a),
               ("south" if way > 0 else "north") if flat
               else "east" if way > 0 else "west")
              for way in ways for a in along]
    else:
        down += 0.8
        at = [((0, down), "south"), ((0, -down), "north"),
              ((down, 0), "east"), ((-down, 0), "west")]
    out = []
    for (i, j), facing in at:
        x, y = round(cx + i), round(cy + j)
        if _free(x, y, others, 2):
            out.append(Decor("dormer", x, y, size=1.7, facing=facing,
                             dx=cx + i - x, dy=cy + j - y))
    return out


def _pigeons(building: Any, others: list[Any]) -> list[Any]:
    """In a row on the ridge."""
    if not _ridged(building) or _luck(building, "pigeons") >= _ROOST:
        return []
    rect = building.base_rect
    cx, cy = rect.x + (rect.width - 1) / 2, rect.y + (rect.height - 1) / 2
    start = _number(building, "roost") % 5 / 2 - 2
    out = []
    for n in range(3 + _number(building, "flock") % 3):
        far = start + n * 0.8
        x, y = ((cx + far, cy) if rect.width > rect.height
                else (cx, cy + far))
        if _free(round(x), round(y), others, 2):
            out.append(Decor(
                "pigeon", round(x), round(y), size=0.7,
                dx=x - round(x), dy=y - round(y),
                turn=float(_number(building, f"pigeon {n}") % 360)))
    return out


def _free(x: int, y: int, others: list[Any], far: int) -> bool:
    return all(max(abs(x - o.x), abs(y - o.y)) >= far for o in others)


def _slopes(building: Any) -> list[Square]:
    """The squares off the eaves, and off the ridge and the hips."""
    rect = building.base_rect
    inside = building.base_shape.floor_tiles(rect)
    cx, cy = rect.x + rect.width / 2, rect.y + rect.height / 2
    out = []
    for x, y in sorted(inside):
        if any((x + i, y + j) not in inside
               for i in (-1, 0, 1) for j in (-1, 0, 1)):
            continue
        a, b = abs(x + 0.5 - cx), abs(y + 0.5 - cy)
        if rect.width == rect.height and isinstance(
                building.base_shape, RectShape):
            clear = abs(a - b) > 1.4
        else:
            clear = (b if rect.width > rect.height else a) >= 1.0
        if clear:
            out.append((x, y))
    return out
