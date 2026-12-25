"""Shapes in words: ``ring 20 14 at 30:18 from 90 to 270``.

For floors that squares cannot draw. A shape is a kind, its measures and
where its middle is, all in squares and fractions of them; ``0:0`` is
the north-west corner of the plan. Angles are those of a compass, in
degrees: 0 is north and 90 is east. A list of shapes adds up, and what
begins with ``cut`` is taken away from what came before, and with
``keep`` only what both have in common stays::

    circle D at X:Y             rect WxH at X:Y [round R]
    ellipse WxH at X:Y          hexagon D at X:Y   octagon D at X:Y
    ring OUTER INNER at X:Y     wedge D at X:Y from A to B
    polygon X:Y X:Y X:Y...      blob X:Y X:Y X:Y...
    star POINTS OUTER INNER at X:Y      gear TEETH OUTER INNER at X:Y
    flower PETALS D at X:Y              crescent D at X:Y
    spiral WIDTH D TURNS at X:Y         (a passage winding in)
    triangle D at X:Y           cross D ARM at X:Y
    arch WxH at X:Y             lens WxH at X:Y     (as an eye is)
    heart D at X:Y              drop D at X:Y
    tube WIDTH [curved] through X:Y X:Y...

Any of them can be ``torn`` (ragged, like broken metal) or ``rough``
(uneven, like rock), be turned with ``turn DEGREES``, have its corners
taken off with ``round R``, and be doubled by a mirror: ``mirrored 32``
stands at X 32 and gives it a twin to the other side, ``flipped 20`` lies
at Y 20 and gives it one above or below. ``hollow W`` leaves only its
rim, W wide. ``x6 about X:Y`` repeats it all round a point, turned as it
goes, and ``x4 by DX:DY`` in a row, each so far from the last.

Lines go ``[curved] through X:Y X:Y...`` or ``along SHAPE``, round the
edge of any of the above. They can be mirrored and repeated as well.
"""

from __future__ import annotations

import math
import random
import re
from collections.abc import Callable, Iterable
from typing import Any

from shapely import affinity
from shapely.geometry import LineString, Point as Dot, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import linemerge, nearest_points, unary_union

from nhc.utils.words import did_you_mean

Point = tuple[float, float]

KINDS = ("circle", "ellipse", "rect", "hexagon", "octagon", "ring", "wedge",
         "star", "gear", "flower", "crescent", "spiral",
         "triangle", "cross", "arch", "lens", "heart", "drop",
         "polygon", "blob", "tube")
_NUMBER = r"\d+(?:\.\d+)?"
_POINT = re.compile(rf"(-?{_NUMBER}):(-?{_NUMBER})")
MOST_COPIES = 72
_SIDES = 96         # of a whole circle
_MEASURES = {
    "circle": (1, "a circle is one number, its width: circle 7"),
    "ellipse": (2, "an ellipse is as wide and high as: ellipse 8x5"),
    "rect": (2, "a rect is as wide and high as: rect 8x5"),
    "hexagon": (1, "a hexagon is one number, its width: hexagon 7"),
    "octagon": (1, "an octagon is one number, its width: octagon 7"),
    "ring": (2, "a ring has two widths: ring 12 8"),
    "wedge": (1, "a wedge is one number, the width of its circle"),
    "tube": (1, "a tube is one number, its width: tube 2"),
    "star": (3, "a star has its points and two widths: star 5 10 4"),
    "gear": (3, "a gear has its teeth and two widths: gear 10 12 9"),
    "flower": (2, "a flower has its petals and its width: flower 4 13"),
    "crescent": (1, "a crescent is one number, its width: crescent 9"),
    "spiral": (3, "a spiral is as wide as its passage, as wide in all, and "
                  "goes round so many times: spiral 2 15 2"),
    "triangle": (1, "a triangle is one number, its width: triangle 8"),
    "cross": (2, "a cross has its width and that of its arms: cross 9 3"),
    "arch": (2, "an arch is as wide and high as: arch 6x9"),
    "lens": (2, "a lens is as wide and high as: lens 12x5"),
    "heart": (1, "a heart is one number, its width: heart 9"),
    "drop": (1, "a drop is one number, its width: drop 6"),
    "polygon": (0, "a polygon is only its points"),
    "blob": (0, "a blob is only its points"),
}


def compass(angle: float, r: float, at: Point = (0.0, 0.0)) -> Point:
    """The point at that bearing and distance."""
    a = math.radians(angle)
    return at[0] + r * math.sin(a), at[1] - r * math.cos(a)


def smooth(points: list[Point], closed: bool = False) -> list[Point]:
    """A curve through the points (Catmull-Rom, centripetal enough)."""
    n = len(points)
    if n < 3:
        return points
    out: list[Point] = []
    for i in range(n if closed else n - 1):
        if closed:
            p = [points[(i + k) % n] for k in (-1, 0, 1, 2)]
        else:
            p = [points[min(max(i + k, 0), n - 1)] for k in (-1, 0, 1, 2)]
        steps = max(4, math.ceil(math.dist(p[1], p[2]) * 3))
        for s in range(steps):
            t = s / steps
            out.append(tuple(
                0.5 * (2 * p[1][a] + (p[2][a] - p[0][a]) * t
                       + (2 * p[0][a] - 5 * p[1][a] + 4 * p[2][a]
                          - p[3][a]) * t * t
                       + (3 * p[1][a] - p[0][a] - 3 * p[2][a]
                          + p[3][a]) * t ** 3)
                for a in (0, 1)))
    if not closed:
        out.append(points[-1])
    return out


def _take(pattern: str, text: str) -> tuple[re.Match | None, str]:
    match = re.search(pattern, text)
    if match is None:
        return None, text
    return match, text[:match.start()] + " " + text[match.end():]


def _copies(text: str) -> tuple[Callable[[Any], list[Any]], str]:
    """How a shape or a line is doubled and repeated, and the rest of
    the text."""
    about, rest = _take(
        rf"\bx(\d+) about (-?{_NUMBER}):(-?{_NUMBER})", text)
    by, rest = _take(rf"\bx(\d+) by (-?{_NUMBER}):(-?{_NUMBER})", rest)
    mirror, rest = _take(rf"\bmirrored (?:at )?({_NUMBER})", rest)
    flip, rest = _take(rf"\bflipped (?:at )?({_NUMBER})", rest)
    for said in (about, by):
        if said and not 2 <= int(said[1]) <= MOST_COPIES:
            raise ValueError(
                f"a shape is repeated two or more times, up to {MOST_COPIES}")

    def spread(geom: Any) -> list[Any]:
        out = [geom]
        if mirror:
            at = (float(mirror[1]), 0)
            out += [affinity.scale(g, -1, 1, origin=at) for g in out]
        if flip:
            at = (0, float(flip[1]))
            out += [affinity.scale(g, 1, -1, origin=at) for g in out]
        if by:
            dx, dy = float(by[2]), float(by[3])
            out = [affinity.translate(g, dx * i, dy * i)
                   for i in range(int(by[1])) for g in out]
        if about:
            n, at = int(about[1]), (float(about[2]), float(about[3]))
            out = [affinity.rotate(g, 360 * i / n, origin=at)
                   for i in range(n) for g in out]
        return out

    return spread, rest


def parse_lines(text: str) -> list[LineString]:
    """The lines of a phrase: through points, or along a shape."""
    said = " ".join(text.split())
    if not said.startswith("along "):
        spread, rest = _copies(said)
        return spread(parse_path(rest))
    op, shape = parse_shape(said.removeprefix("along "))
    if op:
        raise ValueError(f'a line goes along a shape, without "{op}"')
    return [LineString(ring.coords)
            for part in getattr(shape, "geoms", (shape,))
            for ring in (part.exterior, *part.interiors)]


def parse_path(text: str) -> LineString:
    """``[curved] [through] X:Y X:Y...`` as a line."""
    curved, rest = _take(r"\bcurved\b", text)
    points = [(float(x), float(y)) for x, y in _POINT.findall(rest)]
    rest = re.sub(r"\bthrough\b", " ", _POINT.sub(" ", rest)).split()
    if rest:
        raise ValueError(f'what is "{rest[0]}"?')
    if len(points) < 2:
        raise ValueError("a line goes through two points or more: "
                         "through 3:4 9:4")
    return LineString(smooth(points) if curved else points)


def _arc(start: float, end: float) -> list[float]:
    """Bearings from one to the other, clockwise."""
    sweep = (end - start) % 360 or 360
    n = max(2, math.ceil(sweep / 360 * _SIDES))
    return [start + sweep * i / n for i in range(n + 1)]


def _uneven(polygon: Polygon, text: str, step: float, reach: float,
            curved: bool) -> Polygon:
    """Its outline moved in and out, the same way every time."""
    rng = random.Random(text)
    line = polygon.exterior
    n = max(5, round(line.length / step))
    points = []
    for i in range(n):
        at = (i + (0 if curved else rng.uniform(-0.38, 0.38))) / n
        here = line.interpolate(at % 1.0, normalized=True)
        ahead = line.interpolate((at + 0.002) % 1.0, normalized=True)
        dx, dy = ahead.x - here.x, ahead.y - here.y
        far = math.hypot(dx, dy) or 1.0
        # Teeth of every size, some of them long.
        by = rng.choice((0.25, 0.5, 0.8, 1.0, 1.7)) * reach * (
            1 if i % 2 else -1)
        if curved:
            by = rng.uniform(-reach, reach)
        points.append((here.x - dy / far * by, here.y + dx / far * by))
    out = Polygon(smooth(points, closed=True) if curved else points)
    return out if out.is_valid else out.buffer(0)


def parse_shape(text: str) -> tuple[str, Any]:
    """One shape, after what it does to those before it: ``cut``,
    ``keep``, or nothing if it adds to them."""
    said = " ".join(text.split())
    op, rest = _take(r"^(?:cut|keep)\b", said)
    spread, rest = _copies(rest)
    torn, rest = _take(r"\btorn\b", rest)
    rough, rest = _take(r"\brough\b", rest)
    turn, rest = _take(rf"\bturn (-?{_NUMBER})", rest)
    rounded, rest = _take(rf"\bround ({_NUMBER})", rest)
    hollow, rest = _take(rf"\bhollow ({_NUMBER})", rest)
    span, rest = _take(rf"\bfrom (-?{_NUMBER}) to (-?{_NUMBER})", rest)
    words = rest.split()
    kind = words[0] if words else ""
    if kind not in KINDS:
        raise ValueError(f'no shape is called "{kind}"'
                         f"{did_you_mean(kind, KINDS)}: {', '.join(KINDS)}")
    rest = " ".join(words[1:])

    if kind in ("polygon", "blob", "tube"):
        size, rest = _take(rf"^({_NUMBER})(?![:.\d])", rest)
        if kind == "tube":
            if size is None:
                raise ValueError(_MEASURES[kind][1])
            out = parse_path(rest).buffer(
                float(size[1]) / 2, quad_segs=12, cap_style="round")
        else:
            points = [(float(x), float(y)) for x, y in _POINT.findall(rest)]
            left = _POINT.sub(" ", rest).split()
            if left:
                raise ValueError(f'what is "{left[0]}"?')
            if len(points) < 3:
                raise ValueError(f"a {kind} has three points or more")
            out = Polygon(smooth(points, closed=True) if kind == "blob"
                          else points)
            out = out if out.is_valid else out.buffer(0)
    else:
        at, rest = _take(rf"\bat (-?{_NUMBER}):(-?{_NUMBER})", rest)
        sizes = [float(n) for n in re.findall(_NUMBER, rest)]
        left = re.sub(rf"{_NUMBER}|(?<=\d)\s*x\s*(?=\d)|(?<= )x(?= )", " ",
                      rest).replace(" x ", " ").split()
        if left:
            raise ValueError(f'what is "{left[0]}"?')
        if len(sizes) != _MEASURES[kind][0] or not all(sizes):
            raise ValueError(_MEASURES[kind][1])
        if at is None:
            raise ValueError(f"a {kind}: where is it? Say the middle of it, "
                             "like at 12:8")
        out = _about(kind, sizes, (float(at[1]), float(at[2])),
                     (float(span[1]), float(span[2])) if span else None)
        span = None
    if span is not None:
        raise ValueError('"from A to B" is for rings and wedges')
    if rounded:
        r = float(rounded[1])
        out = out.buffer(-r, join_style="mitre").buffer(r, quad_segs=12)
    if turn:
        out = affinity.rotate(out, float(turn[1]), origin=out.envelope.centroid)
    if torn:
        out = _uneven(out, said, 1.1, 0.5, curved=False)
    if rough:
        out = _uneven(out, said, 1.6, 0.45, curved=True)
    if hollow:
        out = out.difference(out.buffer(-float(hollow[1]),
                                        join_style="mitre"))
    copies = spread(out)
    if len(copies) > 1:
        out = unary_union(copies)
    if out.is_empty:
        raise ValueError("there is nothing left of it")
    return op[0] if op else "", out


def _about(kind: str, sizes: list[float], at: Point,
           span: tuple[float, float] | None) -> Polygon:
    """The shapes that have a middle."""
    if span and kind not in ("ring", "wedge"):
        raise ValueError('"from A to B" is for rings and wedges')
    if kind == "rect":
        w, h = sizes[0] / 2, sizes[1] / 2
        return Polygon([(at[0] - w, at[1] - h), (at[0] + w, at[1] - h),
                        (at[0] + w, at[1] + h), (at[0] - w, at[1] + h)])
    if kind in ("hexagon", "octagon"):
        n = 6 if kind == "hexagon" else 8
        # An octagon has flat sides to the four winds.
        r = sizes[0] / 2 if n == 6 else sizes[0] / 2 / math.cos(math.pi / 8)
        first = 90 if n == 6 else 22.5
        return Polygon([compass(first + 360 * i / n, r, at)
                        for i in range(n)])
    if kind in ("circle", "ellipse"):
        w, h = sizes[0] / 2, sizes[-1] / 2
        return Polygon([
            (at[0] + w * x, at[1] + h * y)
            for x, y in (compass(360 * i / _SIDES, 1) for i in range(_SIDES))])
    if kind == "star":
        n = int(sizes[0])
        if n < 3 or sizes[2] >= sizes[1]:
            raise ValueError("a star has three points or more, and its outer "
                             "width comes first: star 5 10 4")
        return Polygon([compass(180 * i / n, sizes[1 + i % 2] / 2, at)
                        for i in range(2 * n)])
    if kind == "gear":
        return _gear(int(sizes[0]), sizes[1] / 2, sizes[2] / 2, at)
    if kind == "flower":
        return _flower(int(sizes[0]), sizes[1] / 2, at)
    if kind == "crescent":
        r = sizes[0] / 2
        return Dot(at).buffer(r, quad_segs=24).difference(
            Dot(at[0] + r * 0.62, at[1]).buffer(r * 0.8, quad_segs=24))
    if kind in _DRAWN:
        return _DRAWN[kind](sizes, at)
    if kind == "spiral":
        return _spiral(*sizes, at)
    if kind == "wedge":
        if span is None:
            raise ValueError('a wedge goes "from A to B", in degrees')
        return Polygon([at] + [compass(a, sizes[0] / 2, at)
                               for a in _arc(*span)])
    outer, inner = sizes
    if inner >= outer:
        raise ValueError("the outer side of a ring comes first: ring 12 8")
    if span is None or (span[1] - span[0]) % 360 == 0:
        whole = [compass(360 * i / _SIDES, 1) for i in range(_SIDES)]
        return Polygon(
            [(at[0] + outer / 2 * x, at[1] + outer / 2 * y)
             for x, y in whole],
            [[(at[0] + inner / 2 * x, at[1] + inner / 2 * y)
              for x, y in whole]])
    arc = _arc(*span)
    return Polygon([compass(a, outer / 2, at) for a in arc]
                   + [compass(a, inner / 2, at) for a in reversed(arc)])


def _triangle(sizes: list[float], at: Point) -> Polygon:
    half = sizes[0] / 2
    up = half * math.sqrt(3) / 2
    return Polygon([(at[0], at[1] - up), (at[0] + half, at[1] + up),
                    (at[0] - half, at[1] + up)])


def _cross(sizes: list[float], at: Point) -> Polygon:
    out, arm = sizes[0] / 2, sizes[1] / 2
    if arm >= out:
        raise ValueError("a cross is wider than its arms: cross 9 3")
    corner = [(arm, -out), (arm, -arm), (out, -arm)]
    points = []
    for _ in range(4):
        points += [(at[0] + x, at[1] + y) for x, y in corner]
        corner = [(-y, x) for x, y in corner]
    return Polygon(points)


def _arch(sizes: list[float], at: Point) -> Polygon:
    """Square to the south and round to the north."""
    r, high = sizes[0] / 2, sizes[1]
    if high < r:
        raise ValueError("an arch is at least as high as half its width: "
                         "arch 6x9")
    top, foot = at[1] - high / 2, at[1] + high / 2
    return Polygon([compass(a, r, (at[0], top + r)) for a in _arc(270, 90)]
                   + [(at[0] + r, foot), (at[0] - r, foot)])


def _lens(sizes: list[float], at: Point) -> Polygon:
    """What two circles share, its corners to the east and west."""
    half, up = sizes[0] / 2, sizes[1] / 2
    if up > half:
        raise ValueError("a lens is wider than it is high: lens 12x5, and "
                         "turn 90 stands it up")
    r = (half ** 2 + up ** 2) / (2 * up)
    return Dot(at[0], at[1] + r - up).buffer(r, quad_segs=48).intersection(
        Dot(at[0], at[1] - r + up).buffer(r, quad_segs=48))


def _heart(sizes: list[float], at: Point) -> Polygon:
    line = Polygon([
        (16 * math.sin(a) ** 3,
         -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a)
           - math.cos(4 * a)))
        for a in (math.tau * i / _SIDES for i in range(_SIDES))])
    return _fitted(line, sizes[0], sizes[0], at)


def _drop(sizes: list[float], at: Point) -> Polygon:
    """Round to the south, and it ends in a point to the north."""
    line = Polygon([
        (math.sin(a) * math.sin(a / 2) ** 1.5, -math.cos(a))
        for a in (math.tau * i / _SIDES for i in range(_SIDES))])
    return _fitted(line, sizes[0], sizes[0] * 1.5, at)


def _fitted(shape: Polygon, wide: float, high: float, at: Point) -> Polygon:
    """Made as big as that, with the middle of its frame there."""
    x0, y0, x1, y1 = shape.bounds
    shape = affinity.scale(shape, wide / (x1 - x0), high / (y1 - y0),
                           origin=(0, 0))
    x0, y0, x1, y1 = shape.bounds
    return affinity.translate(
        shape, at[0] - (x0 + x1) / 2, at[1] - (y0 + y1) / 2)


_DRAWN: dict[str, Callable[[list[float], Point], Polygon]] = {
    "triangle": _triangle, "cross": _cross, "arch": _arch, "lens": _lens,
    "heart": _heart, "drop": _drop,
}


def _gear(teeth: int, outer: float, inner: float, at: Point) -> Polygon:
    """Blunt teeth, one of them to the north."""
    if teeth < 3:
        raise ValueError("a gear has three teeth or more")
    if inner >= outer:
        raise ValueError("of a gear the outer width comes first: gear 10 12 9")
    step = 360 / teeth
    points = []
    for i in range(teeth):
        for part, r in ((-0.31, inner), (-0.2, outer), (0.2, outer),
                        (0.31, inner)):
            points.append(compass(step * (i + part), r, at))
    return Polygon(points)


def _flower(petals: int, r: float, at: Point) -> Polygon:
    """Circles about a middle one, the first to the north."""
    if petals < 3:
        raise ValueError("a flower has three petals or more")
    # Neighbours just touch, or a little less when there are few.
    half = math.sin(math.pi / petals)
    petal = min(r * half / (1 + half), r * 0.36)
    out = [Dot(at).buffer(max(r - petal * 1.35, petal), quad_segs=24)
           if petals > 4 else Dot(at).buffer(r - petal * 1.5, quad_segs=24)]
    out += [Dot(compass(360 * i / petals, r - petal, at)).buffer(
        petal, quad_segs=24) for i in range(petals)]
    # (without the pinpricks left where two petals meet the middle)
    return Polygon(unary_union(out).exterior)


def _spiral(width: float, across: float, turns: float, at: Point) -> Polygon:
    """A passage from a round space in the middle out to the north."""
    r = across / 2 - width / 2
    pitch = r / turns
    if pitch < width + 0.8:
        raise ValueError(
            f"a spiral {across:g} wide has no room for {turns:g} turns of "
            f"a passage {width:g} wide")
    n = math.ceil(turns * _SIDES / 2)
    line = LineString([
        compass(360 * turns * i / n, r * i / n, at) for i in range(n + 1)])
    return line.buffer(width / 2, quad_segs=12, cap_style="round")


def parse_shapes(texts: Iterable[str]):
    """A list of shapes put together, as a polygon (or several)."""
    out = Polygon()
    for text in texts:
        op, shape = parse_shape(text)
        out = (out.difference(shape) if op == "cut"
               else out.intersection(shape) if op == "keep"
               else unary_union([out, shape]))
    if out.geom_type == "GeometryCollection":
        out = unary_union([g for g in out.geoms if g.area])
    return orient(out) if out.geom_type == "Polygon" else out


# ── Walls and openings ─────────────────────────────────────────


def pieces_of(line) -> list[LineString]:
    """The lines of a shared wall, joined where they meet."""
    if line.geom_type == "MultiLineString" or line.geom_type == (
            "GeometryCollection"):
        lines = [g for g in line.geoms if g.length > 1e-6
                 and g.geom_type in ("LineString", "LinearRing")]
        line = linemerge(lines) if lines else LineString()
    return [g for g in getattr(line, "geoms", (line,)) if g.length > 1e-6]


def nearest(a, b) -> tuple[Dot, Dot]:
    """The point of each shape that is nearest to the other."""
    return nearest_points(a, b)


def chord(pieces: list[LineString], spot: Dot, wide: float):
    """Both ends of an opening along a wall, and its middle."""
    piece = min(pieces, key=lambda p: p.distance(spot))
    half = min(wide, piece.length) / 2
    while True:
        s = min(max(piece.project(spot), half), piece.length - half)
        a, b = piece.interpolate(s - half), piece.interpolate(s + half)
        # (a torn wall goes in and out: more of it makes the same gap)
        if a.distance(b) > wide * 0.95 or half + 0.05 > (
                piece.length / 2) or half > wide:
            break
        half += 0.05
    return (a.x, a.y, b.x, b.y), piece.interpolate(s)
