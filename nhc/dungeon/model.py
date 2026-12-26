"""Dungeon data model: Level, Room, Corridor, Tile."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import MISSING, dataclass, field, fields
from enum import Enum, auto
from typing import Any


class FillsDefaults:
    """Dataclass mixin: unpickling gives missing fields their default.

    Autosaves pickle live objects, so a field added since a save was
    written would otherwise be an ``AttributeError`` at first use.
    """

    def __setstate__(self, state: dict) -> None:
        for f in fields(self):
            if f.name in state:
                continue
            if f.default is not MISSING:
                state[f.name] = f.default
            elif f.default_factory is not MISSING:
                state[f.name] = f.default_factory()
        self.__dict__.update(state)


class Terrain(Enum):
    """Tile terrain types."""
    VOID = auto()
    FLOOR = auto()
    WALL = auto()
    WATER = auto()
    LAVA = auto()
    CHASM = auto()
    GRASS = auto()


class SurfaceType(Enum):
    """Walkable-surface category for a tile.

    Mutually exclusive category layered on top of ``Terrain``. See
    ``design/building_generator.md`` section 8.
    """
    NONE = "none"
    CORRIDOR = "corridor"
    TRACK = "track"
    STREET = "street"
    FIELD = "field"
    GARDEN = "garden"
    PALISADE = "palisade"
    FORTIFICATION = "fortification"
    # Paved interior floor — keep / castle ground floors stamp this
    # over Terrain.FLOOR so the cobblestone decorator overlays the
    # stone-floor detail without rebranding the building's
    # ``interior_floor``. See ``rendering_refactor_plan.md`` Phase 2.
    PAVED = "paved"
    # Decorative cobblestone variants. Each is a separate tag so a
    # site can pick the pattern that fits its narrative role:
    # mansions stamp BRICK on stone ground floors, temples stamp
    # FLAGSTONE, town plazas stamp FLAGSTONE on the centerpiece
    # patch, OPUS_ROMANO is the classical Roman/Versailles 4-stone
    # tiling (reserved for grand interiors / forum-like spaces).
    # Each maps to one TileDecorator with its own paint.
    BRICK = "brick"
    FLAGSTONE = "flagstone"
    OPUS_ROMANO = "opus_romano"
    # Open-courtyard pavement — stamped by the city assembler on
    # every walkable tile that's not part of the routed street
    # network. Maps to its own ``pavement.*`` region (default
    # Stone Ashlar StaggeredJoint via the per-size
    # ``pavement_material`` override) so the open plaza reads
    # visually distinct from the routed FlemishBond streets.
    PAVEMENT = "pavement"


@dataclass
class Rect:
    """Axis-aligned rectangle."""
    x: int
    y: int
    width: int
    height: int

    @property
    def x2(self) -> int:
        return self.x + self.width

    @property
    def y2(self) -> int:
        return self.y + self.height

    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.width // 2, self.y + self.height // 2

    def intersects(self, other: Rect) -> bool:
        return (self.x < other.x2 and self.x2 > other.x
                and self.y < other.y2 and self.y2 > other.y)


# ── Room shapes ────────────────────────────────────────────────────


class RoomShape(ABC):
    """Strategy that defines which tiles within a bounding rect are floor."""

    type_name: str = ""

    @abstractmethod
    def floor_tiles(self, rect: Rect) -> set[tuple[int, int]]:
        """Return the set of (x, y) positions that are floor."""

    def perimeter_tiles(self, rect: Rect) -> set[tuple[int, int]]:
        """Floor tiles adjacent to at least one non-floor tile."""
        floor = self.floor_tiles(rect)
        return {
            (x, y) for x, y in floor
            if any(
                (x + dx, y + dy) not in floor
                for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]
            )
        }


class RectShape(RoomShape):
    """Rectangular room — all tiles in the bounding rect are floor."""

    type_name = "rect"

    def floor_tiles(self, rect: Rect) -> set[tuple[int, int]]:
        return {
            (x, y)
            for y in range(rect.y, rect.y2)
            for x in range(rect.x, rect.x2)
        }


class CircleShape(RoomShape):
    """Circular room — true circle centered in the bounding rect.

    Diameter = min(rect.width, rect.height). Both odd and even
    diameters are supported: odd-diameter circles centre on a
    single tile (the equator row passes through the rect's
    leftmost / rightmost tiles); even-diameter circles centre
    between tiles (the rim curves slightly inward at the
    equator, leaving the corner-most tile pairs off the floor).
    """

    type_name = "circle"

    @staticmethod
    def _diameter(rect: Rect) -> int:
        """Effective diameter (fits inside the bounding rect)."""
        return min(rect.width, rect.height)

    def floor_tiles(self, rect: Rect) -> set[tuple[int, int]]:
        d = self._diameter(rect)
        r = (d - 1) / 2
        if r <= 0:
            return set()
        cx = rect.x + (rect.width - 1) / 2
        cy = rect.y + (rect.height - 1) / 2
        r_sq = r * r
        return {
            (x, y)
            for y in range(rect.y, rect.y2)
            for x in range(rect.x, rect.x2)
            if (x - cx) ** 2 + (y - cy) ** 2 <= r_sq
        }

    def cardinal_walls(self, rect: Rect) -> list[tuple[int, int]]:
        """Return the 4 cardinal wall positions (N, S, E, W).

        These are the wall tiles directly outside the circle at
        the north, south, east, and west extremes.
        """
        d = self._diameter(rect)
        r = (d - 1) // 2
        cx = rect.x + (rect.width - 1) // 2
        cy = rect.y + (rect.height - 1) // 2
        return [
            (cx, cy - r - 1),  # north
            (cx, cy + r + 1),  # south
            (cx - r - 1, cy),  # west
            (cx + r + 1, cy),  # east
        ]



class OctagonShape(RoomShape):
    """Octagonal room — rectangle with clipped 45-degree corners."""

    type_name = "octagon"

    def floor_tiles(self, rect: Rect) -> set[tuple[int, int]]:
        clip = max(1, min(rect.width, rect.height) // 3)
        tiles: set[tuple[int, int]] = set()
        for y in range(rect.y, rect.y2):
            for x in range(rect.x, rect.x2):
                lx = x - rect.x
                ly = y - rect.y
                rx = rect.x2 - 1 - x
                ry = rect.y2 - 1 - y
                if (lx + ly < clip
                        or rx + ly < clip
                        or lx + ry < clip
                        or rx + ry < clip):
                    continue
                tiles.add((x, y))
        return tiles


class LShape(RoomShape):
    """L-shaped room — rectangle with one corner cut out.

    The notch is placed in one of the four corners
    (``nw``, ``ne``, ``sw``, ``se``) and sized to ~1/3 of the base
    rect on each axis (min 2 tiles, capped so the remaining L shape
    is at least 2 tiles thick on both arms). A ``winged`` one has arms
    in which there is room to live: a notch of 3 tiles at least, where
    that leaves as much of the rest.
    """

    _VALID_CORNERS = ("nw", "ne", "sw", "se")

    def __init__(self, corner: str = "nw", winged: bool = False) -> None:
        self.corner = corner if corner in self._VALID_CORNERS else "nw"
        self.winged = winged

    @property
    def type_name(self) -> str:
        return f"l_shape_{self.corner}" + ("_winged" if self.winged else "")

    def _notch(self, side: int) -> int:
        least = 3 if self.winged and side >= 6 else 2
        return max(least, min(side // 3, side - 2))

    def _notch_rect(self, rect: Rect) -> Rect:
        nw, nh = self._notch(rect.width), self._notch(rect.height)
        if self.corner == "nw":
            return Rect(rect.x, rect.y, nw, nh)
        if self.corner == "ne":
            return Rect(rect.x2 - nw, rect.y, nw, nh)
        if self.corner == "sw":
            return Rect(rect.x, rect.y2 - nh, nw, nh)
        return Rect(rect.x2 - nw, rect.y2 - nh, nw, nh)

    def floor_tiles(self, rect: Rect) -> set[tuple[int, int]]:
        base = RectShape().floor_tiles(rect)
        notch = RectShape().floor_tiles(self._notch_rect(rect))
        return base - notch


class PillShape(RoomShape):
    """Pill/stadium room — rectangle with two semicircular caps.

    The caps sit on the two short sides, giving a capsule outline.
    The diameter of the caps equals the shorter bounding-rect
    dimension (forced odd for clean integer geometry, matching
    CircleShape). When rect.width >= rect.height the pill is
    horizontal; otherwise it is vertical.
    """

    type_name = "pill"

    @staticmethod
    def _diameter(rect: Rect) -> int:
        """Effective cap diameter (always odd, fits inside rect)."""
        d = min(rect.width, rect.height)
        return d if d % 2 == 1 else d - 1

    def floor_tiles(self, rect: Rect) -> set[tuple[int, int]]:
        d = self._diameter(rect)
        if d <= 0:
            return set()
        r = (d - 1) / 2
        r_sq = r * r
        tiles: set[tuple[int, int]] = set()

        if rect.width >= rect.height:
            # Horizontal pill: caps on left and right.
            cy = rect.y + (rect.height - 1) / 2
            left_cx = rect.x + r
            right_cx = rect.x + rect.width - 1 - r
            for y in range(rect.y, rect.y2):
                if (y - cy) ** 2 > r_sq:
                    continue
                for x in range(rect.x, rect.x2):
                    if x < left_cx:
                        if (x - left_cx) ** 2 + (y - cy) ** 2 <= r_sq:
                            tiles.add((x, y))
                    elif x > right_cx:
                        if (x - right_cx) ** 2 + (y - cy) ** 2 <= r_sq:
                            tiles.add((x, y))
                    else:
                        tiles.add((x, y))
        else:
            # Vertical pill: caps on top and bottom.
            cx = rect.x + (rect.width - 1) / 2
            top_cy = rect.y + r
            bot_cy = rect.y + rect.height - 1 - r
            for x in range(rect.x, rect.x2):
                if (x - cx) ** 2 > r_sq:
                    continue
                for y in range(rect.y, rect.y2):
                    if y < top_cy:
                        if (x - cx) ** 2 + (y - top_cy) ** 2 <= r_sq:
                            tiles.add((x, y))
                    elif y > bot_cy:
                        if (x - cx) ** 2 + (y - bot_cy) ** 2 <= r_sq:
                            tiles.add((x, y))
                    else:
                        tiles.add((x, y))

        return tiles

    def cardinal_walls(self, rect: Rect) -> list[tuple[int, int]]:
        """Return wall positions at the two semicircular cap extremes.

        For a horizontal pill these sit west and east of the rect at
        the central row; for a vertical pill, north and south of the
        rect at the central column. The perpendicular (flat) sides
        have long straight runs and are covered by the generic
        perimeter-run scan, so only the rounded caps need injection.
        """
        if rect.width >= rect.height:
            cy = rect.y + (rect.height - 1) // 2
            return [(rect.x - 1, cy), (rect.x2, cy)]
        cx = rect.x + (rect.width - 1) // 2
        return [(cx, rect.y - 1), (cx, rect.y2)]


class PolygonShape(RoomShape):
    """Any connected set of tiles, with straight walls around it.

    For authored rooms that are none of the regular shapes. A
    ``CaveShape`` holds tiles the same way and is drawn with the
    winding outline of a cavern.
    """

    type_name = "polygon"

    def __init__(self, tiles: set[tuple[int, int]]) -> None:
        self._tiles = frozenset(tiles)

    def floor_tiles(self, rect: Rect) -> set[tuple[int, int]]:
        return set(self._tiles)


class VectorShape(PolygonShape):
    """A room with walls of any shape, and the squares that follow it.

    ``polygon`` is its outline in squares of the level, as Shapely has
    it; ``cuts`` are the openings in it: both ends, and the style of
    what hangs there (``DOOR_STYLES``, ``secret``, or nothing).
    """

    type_name = "vector"

    def __init__(
        self, tiles: set[tuple[int, int]], polygon: Any,
        cuts: list[tuple[float, float, float, float, str]] = (),
    ) -> None:
        super().__init__(tiles)
        self.polygon = polygon
        self.cuts = list(cuts)

    def add(self, tile: tuple[int, int]) -> None:
        self._tiles = self._tiles | {tile}
        self._rim = None

    def rim(self) -> dict[tuple[int, int], set[tuple[int, int]]]:
        """Squares the outline goes into that are not of the room, and
        the squares of the room about each."""
        if getattr(self, "_rim", None) is None:
            from shapely.geometry import box

            near: dict[tuple[int, int], set[tuple[int, int]]] = {}
            for x, y in self._tiles:
                for i in (-1, 0, 1):
                    for j in (-1, 0, 1):
                        at = (x + i, y + j)
                        if at not in self._tiles:
                            near.setdefault(at, set()).add((x, y))
            self._rim = {
                at: own for at, own in near.items()
                if self.polygon.intersection(
                    box(at[0], at[1], at[0] + 1, at[1] + 1)).area > 0.02}
        return self._rim


class CrossShape(RoomShape):
    """Cross-shaped room — a + shape with both symmetry axes.

    The cross has a horizontal bar and a vertical bar intersecting
    at the center of the bounding rect.  Bar width is roughly 1/3
    of the room dimension (at least 2 tiles).
    """

    type_name = "cross"

    def floor_tiles(self, rect: Rect) -> set[tuple[int, int]]:
        cx = rect.x + rect.width // 2
        cy = rect.y + rect.height // 2
        # Bar widths: ~1/3 of dimension, at least 2, at most dim-2
        bar_w = max(2, rect.width // 3)
        bar_h = max(2, rect.height // 3)
        # Center the bars
        h_left = cx - bar_w // 2
        h_right = h_left + bar_w
        v_top = cy - bar_h // 2
        v_bottom = v_top + bar_h
        tiles: set[tuple[int, int]] = set()
        for y in range(rect.y, rect.y2):
            for x in range(rect.x, rect.x2):
                # In horizontal bar (full width, bar_h tall)
                in_h_bar = v_top <= y < v_bottom
                # In vertical bar (full height, bar_w wide)
                in_v_bar = h_left <= x < h_right
                if in_h_bar or in_v_bar:
                    tiles.add((x, y))
        return tiles


class TempleShape(RoomShape):
    """Cross-shaped room with 3 arm ends rounded to a semicircle.

    Built on the same bar geometry as :class:`CrossShape` but each of
    three arm tips is clipped to a semicircular cap; the fourth arm
    (``flat_side``) keeps its rectangular tip. Bar widths are forced
    odd so the caps are symmetric around integer centre lines.
    """

    VALID_SIDES = ("north", "south", "east", "west")

    def __init__(self, flat_side: str = "south") -> None:
        if flat_side not in self.VALID_SIDES:
            flat_side = "south"
        self.flat_side = flat_side
        self.type_name = f"temple_{flat_side[0]}"

    @staticmethod
    def _bar_widths(rect: Rect) -> tuple[int, int, int, int, int, int]:
        """Return (cx, cy, h_left, h_right, v_top, v_bottom).

        Bar widths are forced odd for clean cap centre lines and
        clamped so the bars fit inside the rect.
        """
        bar_w = max(3, rect.width // 3)
        if bar_w % 2 == 0:
            bar_w += 1
        bar_w = min(bar_w, rect.width - (0 if rect.width % 2 else 1))
        bar_h = max(3, rect.height // 3)
        if bar_h % 2 == 0:
            bar_h += 1
        bar_h = min(bar_h, rect.height - (0 if rect.height % 2 else 1))
        cx = rect.x + rect.width // 2
        cy = rect.y + rect.height // 2
        h_left = cx - bar_w // 2
        h_right = h_left + bar_w
        v_top = cy - bar_h // 2
        v_bottom = v_top + bar_h
        return cx, cy, h_left, h_right, v_top, v_bottom

    def floor_tiles(self, rect: Rect) -> set[tuple[int, int]]:
        cx, cy, h_left, h_right, v_top, v_bottom = self._bar_widths(rect)
        bar_w = h_right - h_left
        bar_h = v_bottom - v_top
        r_w = (bar_w - 1) // 2  # cap radius for N/S arms
        r_h = (bar_h - 1) // 2  # cap radius for E/W arms

        tiles: set[tuple[int, int]] = set()
        for y in range(rect.y, rect.y2):
            for x in range(rect.x, rect.x2):
                if v_top <= y < v_bottom or h_left <= x < h_right:
                    tiles.add((x, y))

        # Cap each non-flat arm: clip corners of the last r+1 rows/cols
        # so the tip becomes a semicircle.
        def _clip_vertical(y_tip: int, y_dir: int) -> None:
            """Round the N or S arm tip. y_tip is the outermost row
            of the arm; y_dir is +1 for north (going inward = +1) or
            -1 for south."""
            cap_cy = y_tip + y_dir * r_w
            for dy in range(r_w + 1):
                y = y_tip + y_dir * dy
                for x in range(h_left, h_right):
                    dx = x - cx
                    if dx * dx + (y - cap_cy) ** 2 > r_w * r_w:
                        tiles.discard((x, y))

        def _clip_horizontal(x_tip: int, x_dir: int) -> None:
            cap_cx = x_tip + x_dir * r_h
            for dx in range(r_h + 1):
                x = x_tip + x_dir * dx
                for y in range(v_top, v_bottom):
                    dy = y - cy
                    if (x - cap_cx) ** 2 + dy * dy > r_h * r_h:
                        tiles.discard((x, y))

        if self.flat_side != "north":
            _clip_vertical(rect.y, +1)
        if self.flat_side != "south":
            _clip_vertical(rect.y2 - 1, -1)
        if self.flat_side != "west":
            _clip_horizontal(rect.x, +1)
        if self.flat_side != "east":
            _clip_horizontal(rect.x2 - 1, -1)

        return tiles

    def cardinal_walls(self, rect: Rect) -> list[tuple[int, int]]:
        """Return wall positions just outside each capped arm tip.

        The flat arm is skipped because its long, rectangular edge
        produces normal door candidates via the perimeter-run scan.
        """
        cx, cy, *_ = self._bar_widths(rect)
        walls: list[tuple[int, int]] = []
        if self.flat_side != "north":
            walls.append((cx, rect.y - 1))
        if self.flat_side != "south":
            walls.append((cx, rect.y2))
        if self.flat_side != "west":
            walls.append((rect.x - 1, cy))
        if self.flat_side != "east":
            walls.append((rect.x2, cy))
        return walls


class HybridShape(RoomShape):
    """Composite room — two sub-shapes joined along a split axis.

    The bounding rect is split vertically or horizontally at the
    midpoint. Each half uses a different sub-shape.
    """

    def __init__(
        self,
        left: RoomShape,
        right: RoomShape,
        split: str = "vertical",
    ) -> None:
        self.left = left
        self.right = right
        self.split = split  # "vertical" or "horizontal"
        self.type_name = (
            f"hybrid_{left.type_name}_{right.type_name}_{split[0]}"
        )

    def floor_tiles(self, rect: Rect) -> set[tuple[int, int]]:
        # Split exactly at the midpoint — no overlap needed because
        # CircleShape uses a generous radius (r + 0.5) that naturally
        # covers the seam tiles.
        if self.split == "vertical":
            mid = rect.x + rect.width // 2
            left_rect = Rect(
                rect.x, rect.y, mid - rect.x, rect.height,
            )
            right_rect = Rect(mid, rect.y, rect.x2 - mid, rect.height)
        else:
            mid = rect.y + rect.height // 2
            left_rect = Rect(
                rect.x, rect.y, rect.width, mid - rect.y,
            )
            right_rect = Rect(rect.x, mid, rect.width, rect.y2 - mid)

        base = (
            self.left.floor_tiles(left_rect)
            | self.right.floor_tiles(right_rect)
        )

        # Include diagonal transition tiles between the circle arc
        # endpoints and the rect corners at the seam.  The SVG draws
        # these as straight lines so they appear walkable.
        diag = self._diagonal_tiles(rect, left_rect, right_rect)

        # Clip to bounding rect to prevent overflow
        bounds = RectShape().floor_tiles(rect)
        return (base | diag) & bounds

    def _diagonal_tiles(
        self, rect: Rect,
        left_rect: Rect, right_rect: Rect,
    ) -> set[tuple[int, int]]:
        """Tiles inside the diagonal transition between arc and rect."""
        # Find which sub-shape is the circle
        circle_sub: RoomShape | None = None
        circle_side = ""
        for side, sub in [("left", self.left), ("right", self.right)]:
            if isinstance(sub, CircleShape):
                circle_sub = sub
                circle_side = side
                break
        if circle_sub is None:
            return set()

        # Compute circle geometry (matching SVG calculations)
        if self.split == "vertical":
            sub_r = left_rect if circle_side == "left" else right_rect
            tw, th = sub_r.width, rect.height
            d = circle_sub._diameter(Rect(0, 0, tw, th))
            radius = d / 2
            ccx = sub_r.x + sub_r.width / 2
            ccy = rect.y + rect.height / 2
            # Arc endpoints (top and bottom of semicircle)
            arc_top = (ccx, ccy - radius)
            arc_bot = (ccx, ccy + radius)
            mid = rect.x + rect.width // 2
            if circle_side == "left":
                # Diagonals: arc_top → (mid, rect.y)
                #            arc_bot → (mid, rect.y2)
                corner_top = (mid, rect.y)
                corner_bot = (mid, rect.y2)
            else:
                # Diagonals: arc_top → (mid, rect.y)
                #            arc_bot → (mid, rect.y2)
                corner_top = (mid, rect.y)
                corner_bot = (mid, rect.y2)
        else:
            sub_r = left_rect if circle_side == "left" else right_rect
            tw, th = rect.width, sub_r.height
            d = circle_sub._diameter(Rect(0, 0, tw, th))
            radius = d / 2
            ccx = rect.x + rect.width / 2
            ccy = sub_r.y + sub_r.height / 2
            # Arc endpoints (left and right of semicircle)
            arc_left = (ccx - radius, ccy)
            arc_right = (ccx + radius, ccy)
            mid = rect.y + rect.height // 2
            if circle_side == "left":
                corner_left = (rect.x, mid)
                corner_right = (rect.x2, mid)
            else:
                corner_left = (rect.x, mid)
                corner_right = (rect.x2, mid)

        # Rasterize: include tiles whose center is inside the two
        # diagonal triangles (between arc endpoint and rect corner).
        tiles: set[tuple[int, int]] = set()
        for y in range(rect.y, rect.y2):
            for x in range(rect.x, rect.x2):
                tx, ty = x + 0.5, y + 0.5
                if self.split == "vertical":
                    at_x, at_y = arc_top
                    ab_x, ab_y = arc_bot
                    ct_x, ct_y = corner_top
                    cb_x, cb_y = corner_bot
                    # Upper line from arc_top to corner_top
                    if ct_x != at_x:
                        y_upper = at_y + (ct_y - at_y) * (tx - at_x) / (ct_x - at_x)
                    else:
                        continue
                    # Lower line from arc_bot to corner_bot
                    if cb_x != ab_x:
                        y_lower = ab_y + (cb_y - ab_y) * (tx - ab_x) / (cb_x - ab_x)
                    else:
                        continue
                    # Check tile is in the diagonal zone
                    x_min = min(at_x, ct_x)
                    x_max = max(at_x, ct_x)
                    if x_min <= tx <= x_max and y_upper <= ty <= y_lower:
                        tiles.add((x, y))
                else:
                    al_x, al_y = arc_left
                    ar_x, ar_y = arc_right
                    cl_x, cl_y = corner_left
                    cr_x, cr_y = corner_right
                    # Left line from arc_left to corner_left
                    if cl_y != al_y:
                        x_left = al_x + (cl_x - al_x) * (ty - al_y) / (cl_y - al_y)
                    else:
                        continue
                    # Right line from arc_right to corner_right
                    if cr_y != ar_y:
                        x_right = ar_x + (cr_x - ar_x) * (ty - ar_y) / (cr_y - ar_y)
                    else:
                        continue
                    y_min = min(al_y, cl_y)
                    y_max = max(al_y, cl_y)
                    if y_min <= ty <= y_max and x_left <= tx <= x_right:
                        tiles.add((x, y))

        return tiles


# ── Shape registry ────────────────────────────────────────────────

_SHAPE_REGISTRY: dict[str, type[RoomShape]] = {
    "rect": RectShape,
    "circle": CircleShape,
    "octagon": OctagonShape,
    "cross": CrossShape,
    "pill": PillShape,
}

# Predefined hybrid combinations for serialization
_HYBRID_PRESETS: dict[str, tuple[str, str, str]] = {
    "hybrid_circle_rect_v": ("circle", "rect", "vertical"),
    "hybrid_rect_circle_v": ("rect", "circle", "vertical"),
    "hybrid_circle_rect_h": ("circle", "rect", "horizontal"),
    "hybrid_rect_circle_h": ("rect", "circle", "horizontal"),
    "hybrid_hex_rect_v": ("hex", "rect", "vertical"),
    "hybrid_rect_hex_v": ("rect", "hex", "vertical"),
    "hybrid_hex_rect_h": ("hex", "rect", "horizontal"),
    "hybrid_rect_hex_h": ("rect", "hex", "horizontal"),
    "hybrid_octagon_rect_v": ("octagon", "rect", "vertical"),
    "hybrid_rect_octagon_v": ("rect", "octagon", "vertical"),
    "hybrid_octagon_rect_h": ("octagon", "rect", "horizontal"),
    "hybrid_rect_octagon_h": ("rect", "octagon", "horizontal"),
}


def shape_from_type(type_name: str | None) -> RoomShape:
    """Resolve a shape type string to a RoomShape instance."""
    name = type_name or "rect"
    # Check simple shapes first
    cls = _SHAPE_REGISTRY.get(name)
    if cls:
        return cls()
    # Temple variants: temple_n / _s / _e / _w
    if name.startswith("temple_"):
        side_char = name[len("temple_"):]
        sides = {
            "n": "north", "s": "south",
            "e": "east", "w": "west",
        }
        return TempleShape(flat_side=sides.get(side_char, "south"))
    # L-shape variants: l_shape_nw / _ne / _sw / _se
    if name.startswith("l_shape_"):
        corner, _, wings = name[len("l_shape_"):].partition("_")
        if corner in LShape._VALID_CORNERS:
            return LShape(corner=corner, winged=wings == "winged")
    # Check hybrid presets
    preset = _HYBRID_PRESETS.get(name)
    if preset:
        left_name, right_name, split = preset
        return HybridShape(
            _SHAPE_REGISTRY[left_name](),
            _SHAPE_REGISTRY[right_name](),
            split,
        )
    return RectShape()


@dataclass(slots=True)
class Tile:
    """Single map cell.

    ``slots=True``: a city assembles ~27k tiles (183 building floors +
    surface), and ``Level.create_empty`` was the top generation cost
    after the cluster-packing fix. Slots drop the per-instance
    ``__dict__`` — ~1.7x faster construction and ~44% less memory per
    tile. (Pickle state shape changes, so pre-slots autosaves no
    longer load; acceptable — start a new game.)
    """
    terrain: Terrain = Terrain.WALL
    feature: str | None = None  # door, stairs_up, stairs_down, trap, etc.
    explored: bool = False
    visible: bool = False
    door_side: str = ""  # "north","south","east","west" — which tile edge
                         # the door sits on (set at generation time)
    opened_at_turn: int | None = None  # turn when door was opened
    buried: list[str] = field(default_factory=list)  # hidden item IDs
    dug_floor: bool = False  # True after first floor dig (second dig = fall)
    dug_wall: bool = False  # True when a wall was dug into a passage
    surface_type: SurfaceType = SurfaceType.NONE
    door_style: str = ""  # what the door is made of, for maps that draw
                          # doors: "iron", "stone"... (see DOOR_STYLES)
    blocked: bool = False  # furniture stands here (``settle.py``)
    boarded: bool = False  # a plank was laid over the hole here

    @classmethod
    def empty(cls) -> Tile:
        """Construct a VOID tile via the positional fast path.

        ``create_empty`` builds ~190k of these per city, so the slotted
        ``__init__`` is called positionally (~1.5x faster than the
        keyword form). The single positional argument pins to the first
        slot — ``terrain`` — guarded by ``TestTileEmpty`` so a field
        insertion ahead of ``terrain`` can't silently corrupt it.
        """
        return cls(Terrain.VOID)

    @property
    def walkable(self) -> bool:
        if self.feature == "door_secret":
            return False
        # (slots of older saves lack the field)
        if getattr(self, "blocked", False):
            return False
        return (self.terrain in (Terrain.FLOOR, Terrain.WATER, Terrain.GRASS)
                or getattr(self, "boarded", False))

    @property
    def is_hole(self) -> bool:
        """A chasm or lava that nobody has laid a plank over."""
        return (self.terrain in (Terrain.CHASM, Terrain.LAVA)
                and not getattr(self, "boarded", False))

    @property
    def blocks_sight(self) -> bool:
        if self.feature in ("door_secret", "door_closed", "door_locked"):
            return True
        return self.terrain in (Terrain.WALL, Terrain.VOID)


@dataclass
class Room(FillsDefaults):
    """Room metadata (for AI/narrative, overlays the tile grid)."""
    id: str
    rect: Rect
    shape: RoomShape = field(default_factory=RectShape)
    tags: list[str] = field(default_factory=list)
    description: str = ""
    connections: list[str] = field(default_factory=list)
    dressing: dict[str, str] = field(default_factory=dict)
    # What the room is made of, by the names of rendering/surfaces.py.
    # Empty (and ``None`` for wear) leaves it to the renderer.
    floor: str = ""
    walls: str = ""
    wear: tuple[str, ...] | None = None
    # Shown when the player first walks in (authored rooms).
    name: str = ""
    entered: bool = False
    # What a generated room is called: ``name`` and ``text`` under this
    # key of the locales, so that it is said in the player's language.
    called: str = ""
    # The kind of thing that opens its hidden vault, once all of them
    # in the room have been used.
    seal: str = ""

    def floor_tiles(self) -> set[tuple[int, int]]:
        """Return the set of (x, y) tiles belonging to this room."""
        return self.shape.floor_tiles(self.rect)


@dataclass
class Corridor:
    """Corridor connecting rooms."""
    id: str
    points: list[tuple[int, int]] = field(default_factory=list)
    connects: list[str] = field(default_factory=list)


@dataclass
class EntityPlacement:
    """Entity spawn point within a level."""
    entity_type: str    # "creature", "item", "feature"
    entity_id: str      # Registry ID: "goblin", "potion_healing", etc.
    x: int = 0
    y: int = 0
    extra: dict = field(default_factory=dict)  # patrol routes, hidden, dc, etc.


@dataclass
class Decor:
    """A thing placed on a level for the eye.

    ``thing`` is an id of the registry (``nhc/rendering/things.py``).
    Decor is scenery until its level comes into play, when the solid
    things start to block (``settle.py``). A bump then uses them.
    """
    thing: str
    x: int
    y: int
    facing: str = ""        # "north", "south", "east", "west"
    size: float = 1.0       # in squares, about the tile's centre
    dx: float = 0.0         # shift from the tile's centre, in squares
    dy: float = 0.0
    turn: float = 0.0       # degrees clockwise beyond its facing
    long: int = 1           # squares along its front, and from front
    deep: int = 1           # to back, about the same centre
    look: str = ""          # what an author says of it
    # What an author put in it: item id, and dice for how much gold.
    holds: tuple[tuple[str, str], ...] = ()
    used: bool = False      # searched, or drunk from
    shoved: int = 0         # how many times it was pushed (``_heavy.py``)
    secret: bool = False    # the author hides it from the players


@dataclass
class Hull:
    """The outer wall about rooms of any shape (``VectorShape``)."""
    polygon: Any
    bulk: str = "machinery"     # the floor drawn where no room is
    walls: str = "hull"         # what it is made of (``WALLS``)
    buried: bool = True         # in the rock, drawn about it
    cuts: list[tuple[float, float, float, float, str]] = field(
        default_factory=list)


@dataclass
class Run:
    """What goes along a line: a pipe, a cable, a track..."""
    kind: str
    points: list[tuple[float, float]]
    width: float = 0.0          # in squares; 0 is its usual one


@dataclass
class Pool:
    """Water, lava or a chasm with a shore of any shape.

    The squares in it have its terrain, but for those a bridge goes over.
    """
    kind: str                   # "water", "lava", "chasm"
    polygon: Any                # in squares of the level


@dataclass
class Inlay:
    """A piece of another floor, of any shape, laid into a room's.

    It is only for the eye. What of it lies outside the rooms is not
    drawn.
    """
    floor: str                  # one of ``FLOORS`` in ``surfaces.py``
    polygon: Any                # in squares of the level


@dataclass
class GroundPatch:
    """A piece of ground unlike the rest: a field, a path, a bog.

    ``kind`` is an earth of ``nhc/rendering/surfaces.py``. Crops grow in
    rows, which go up and down the map when ``upright``.
    """
    kind: str
    squares: set[tuple[int, int]]
    upright: bool = False
    soft: bool = False      # with a flowing edge, as wild ground has
    # How it stands out of the land: "knoll", "crag", "hollow"
    # or "crater".
    relief: str = ""
    # Its outline if it has one of its own: a Shapely shape, in squares.
    shape: object = None


@dataclass
class StairLook:
    """How stairs are drawn; the tile's feature says which way."""
    style: str = ""         # see ``STAIR_STYLES`` in ``emit/fixture.py``
    going: str = ""         # the side they lead to; else the wall's
    size: float = 1.0
    dx: float = 0.0
    dy: float = 0.0


@dataclass
class LevelMetadata(FillsDefaults):
    """Level-wide narrative and theming data."""
    theme: str = "dungeon"
    difficulty: int = 1
    feeling: str = "normal"
    narrative_hooks: list[str] = field(default_factory=list)
    faction: str | None = None
    ambient: str = ""
    # Pools in rooms have a shoreline, and do not keep to the squares.
    soft_shores: bool = False
    # The ground of an open place, in place of grass, and the thing its
    # trees are drawn as, when they are not the leafy ones.
    ground: str = ""
    trees: str = ""
    template: str | None = None
    # Site surfaces (town, keep, ruin, cottage, temple courtyards)
    # ship prerevealed so the client renders the layout without fog
    # and the SVG pipeline skips dungeon-style hatching. Entity and
    # secret visibility stay gated by FOV.
    prerevealed: bool = False
    # Per-surface override for the ``paved.*`` PaintOp material. Set
    # by settlement assemblers so each size class (hamlet / village
    # / town / city) renders its street network with a distinctive
    # stone style + sub-pattern. ``None`` falls back to the global
    # default (Stone Cobblestone Herringbone) used by keep / mansion
    # courtyards and synthetic fixtures. Encoded as a
    # ``(family, style, sub_pattern)`` triple of int constants from
    # ``nhc/rendering/emit/materials.py``.
    street_material: tuple[int, int, int] | None = None
    # Per-surface override for the ``pavement.*`` PaintOp material.
    # Set by the city assembler so the open plaza / courtyard
    # tiles outside the routed FlemishBond streets render as
    # Ashlar StaggeredJoint dressed stone. ``None`` falls back to
    # the global default (Stone Ashlar Staggered) for any other
    # caller that taps ``SurfaceType.PAVEMENT``.
    pavement_material: tuple[int, int, int] | None = None
    # What the quarters of a city are paved with, one after another:
    # floors of ``surfaces.py``, or "" for the usual pavement.
    quarters: tuple[str, ...] = ()
    # What lies about the floor: "" leaves it to the theme; "stones"
    # keeps the pebbles but no bones or webs; "none" is swept clean.
    litter: str = ""


# ─── Interior edge-wall primitive ─────────────────────────────
#
# Interior partitioning walls live on tile edges, not tiles. An
# edge is stored as ``(x, y, side)`` with ``side ∈ {"north",
# "west"}`` so each physical edge has exactly one key in the
# set. ``canonicalize`` normalizes any four-sided form to the
# canonical pair; ``edge_between`` returns the edge crossed by
# an orthogonal step.


_CANONICAL_EDGE_SIDES = ("north", "west")
_EDGE_SIDE_MIRROR = {
    "south": (0, 1, "north"),   # south of (x, y) = north of (x, y+1)
    "east":  (1, 0, "west"),    # east of (x, y)  = west of (x+1, y)
}


def canonicalize(
    x: int, y: int, side: str,
) -> tuple[int, int, str]:
    """Normalize an edge triple to canonical form.

    Canonical form keeps ``side ∈ {"north", "west"}`` only. South
    and east forms are rewritten as the north / west of the
    mirror tile so every physical edge maps to a single triple.
    """
    if side in _CANONICAL_EDGE_SIDES:
        return (x, y, side)
    mirror = _EDGE_SIDE_MIRROR.get(side)
    if mirror is None:
        raise ValueError(f"unknown edge side: {side!r}")
    dx, dy, canon_side = mirror
    return (x + dx, y + dy, canon_side)


def edge_between(
    a: tuple[int, int], b: tuple[int, int],
) -> tuple[int, int, str]:
    """Return the canonical edge crossed by the step ``a -> b``.

    Raises ``ValueError`` if ``a`` and ``b`` are not orthogonally
    adjacent (or are the same tile)."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    if (dx, dy) == (0, 1):
        return (bx, by, "north")            # b is below a
    if (dx, dy) == (0, -1):
        return (ax, ay, "north")            # a is below b
    if (dx, dy) == (1, 0):
        return (bx, by, "west")             # b is right of a
    if (dx, dy) == (-1, 0):
        return (ax, ay, "west")             # a is right of b
    raise ValueError(
        f"edge_between only accepts orthogonal adjacency; "
        f"got {a} -> {b}"
    )


@dataclass
class Level(FillsDefaults):
    """A single dungeon level."""
    id: str
    name: str
    depth: int
    width: int
    height: int
    # Physical tile grid, indexed ``_tiles[local_y][local_x]``. PRIVATE
    # on purpose: a building floor offsets it from world coordinates
    # (see ``origin_x`` / ``origin_y``), so a raw world-coord index
    # would silently read the wrong cell. All access routes through
    # ``tile_at`` / ``set_tile`` / ``iter_world`` / ``iter_local`` /
    # ``iter_tiles`` / ``iter_rows`` so the offset is handled in one
    # place. Construction injects the grid via the ``_tiles=`` keyword.
    _tiles: list[list[Tile]] = field(default_factory=list)
    rooms: list[Room] = field(default_factory=list)
    corridors: list[Corridor] = field(default_factory=list)
    entities: list[EntityPlacement] = field(default_factory=list)
    metadata: LevelMetadata = field(default_factory=LevelMetadata)
    building_id: str | None = None
    floor_index: int | None = None
    interior_floor: str = "stone"  # stone | wood (building floors)
    # Interior partitioning walls as canonical edges. See
    # ``canonicalize`` / ``edge_between``. Stamped by partitioners,
    # consulted by FOV / movement / the SVG renderer.
    interior_edges: set[tuple[int, int, str]] = field(
        default_factory=set,
    )
    # Edges with a wall about a site on them (``sites/_walls.py``): they
    # stop whoever walks, and are drawn from the site.
    walls: set[tuple[int, int, str]] = field(default_factory=set)
    # Teleporter pad pairs keyed by tile coord. Symmetric by
    # convention — if (a, b) maps to (c, d) then (c, d) maps back
    # to (a, b). Stamped by the mage-residence assemblers; empty
    # on ordinary levels.
    teleporter_pairs: dict[
        tuple[int, int], tuple[int, int]
    ] = field(default_factory=dict)
    # The pads that lead to another level, and its depth; where they come
    # out is in ``stair_targets``, as for any stairs.
    teleporter_depths: dict[tuple[int, int], int] = field(
        default_factory=dict)
    # Glass in the outer walls of a building: a square, and its side.
    windows: list[tuple[int, int, str]] = field(default_factory=list)
    # Scenery placed by site assemblers and authored places.
    decor: list[Decor] = field(default_factory=list)
    settled: bool = False   # its solid things block
    # Squares whose centrepiece (or fishing) has given what it had.
    spent: set[tuple[int, int]] = field(default_factory=set)
    told: set[str] = field(default_factory=set)     # kinds of thing met
    # Stairs of this level → the square they lead to on the next one.
    # Authored dungeons may have several between the same two levels;
    # empty leaves it to the first matching stairs found.
    stair_targets: dict[
        tuple[int, int], tuple[int, int]
    ] = field(default_factory=dict)
    # Ground of another kind than the level's own.
    patches: list[GroundPatch] = field(default_factory=list)
    # Stairs that are more than a plain flight into the nearest wall.
    stair_looks: dict[tuple[int, int], StairLook] = field(
        default_factory=dict)
    # Where a cave opens to the outside: the squares of its mouths, and
    # the side each opens on.
    mouths: list[tuple[int, int, str]] = field(default_factory=list)
    # The building around this floor, as a ``Site`` of one building, when
    # the level is walked like a dungeon floor but is drawn as a
    # building's (the towers of authored places).
    shell: Any = None
    # The ship this level is a deck of, and what runs along it.
    hull: Hull | None = None
    runs: list[Run] = field(default_factory=list)
    # Pools that do not go by squares.
    pools: list[Pool] = field(default_factory=list)
    inlays: list[Inlay] = field(default_factory=list)
    # World-space origin of the tile grid. Surfaces and dungeons keep
    # ``(0, 0)`` so ``tiles[y][x]`` is a world coordinate. Building
    # floors allocate a footprint-sized grid anchored at the building's
    # world position (``origin = base_rect.x - 1, base_rect.y - 1``) to
    # avoid ~96% VOID padding — every door / stair / entry coordinate
    # stays a *world value*, only the physical array is offset. All grid
    # access routes through ``tile_at`` / ``set_tile`` / ``iter_world``
    # so the offset is invisible to callers.
    origin_x: int = 0
    origin_y: int = 0

    @classmethod
    def create_empty(cls, id: str, name: str, depth: int,
                     width: int, height: int,
                     origin_x: int = 0, origin_y: int = 0) -> Level:
        """Create a level filled with void.

        ``origin_x`` / ``origin_y`` anchor the grid in world space; the
        default ``(0, 0)`` keeps surfaces and dungeons world-indexed.
        """
        empty = Tile.empty
        tiles = [
            [empty() for _ in range(width)]
            for _ in range(height)
        ]
        return cls(
            id=id, name=name, depth=depth,
            width=width, height=height, _tiles=tiles,
            origin_x=origin_x, origin_y=origin_y,
        )

    @property
    def xs(self) -> range:
        """The columns there are, counted as the world does: the floors
        of a building start where it stands and not at 0."""
        return range(self.origin_x, self.origin_x + self.width)

    @property
    def ys(self) -> range:
        return range(self.origin_y, self.origin_y + self.height)

    def in_bounds(self, x: int, y: int) -> bool:
        return (self.origin_x <= x < self.origin_x + self.width
                and self.origin_y <= y < self.origin_y + self.height)

    def tile_at(self, x: int, y: int) -> Tile | None:
        """Return the tile at world ``(x, y)``, or ``None`` if OOB."""
        # (in_bounds, written out: nothing is called as often as this)
        x -= self.origin_x
        y -= self.origin_y
        if 0 <= x < self.width and 0 <= y < self.height:
            return self._tiles[y][x]
        return None

    def set_tile(self, x: int, y: int, tile: Tile) -> None:
        """Replace the tile at world ``(x, y)`` through the origin.

        Use for the replace-the-whole-Tile writes (shell walls, plaza
        stamps) that ``tile_at`` mutation can't express. Out-of-bounds
        writes raise ``IndexError`` — loud, never silent corruption.
        """
        if not self.in_bounds(x, y):
            raise IndexError(
                f"set_tile({x}, {y}) outside grid "
                f"origin=({self.origin_x}, {self.origin_y}) "
                f"size=({self.width}, {self.height})"
            )
        self._tiles[y - self.origin_y][x - self.origin_x] = tile

    def iter_world(self) -> Iterator[tuple[int, int, Tile]]:
        """Yield ``(world_x, world_y, tile)`` for every cell.

        Replaces ``for y, row in enumerate(level.tiles)`` sweeps that
        treat the index as a world coordinate; the yielded coordinates
        are world values regardless of the grid's offset. Use this for
        game logic (FOV, AoE, stairs, doors) that reasons in world
        space.
        """
        oy = self.origin_y
        ox = self.origin_x
        for ry, row in enumerate(self._tiles):
            wy = ry + oy
            for rx, tile in enumerate(row):
                yield rx + ox, wy, tile

    def iter_local(self) -> Iterator[tuple[int, int, Tile]]:
        """Yield ``(local_x, local_y, tile)`` — physical array indices.

        Use this for renderers that build a canvas sized to the grid
        itself (``width`` × ``height``): the coordinates address the
        local frame, so a footprint-sized building floor emits onto a
        footprint-sized canvas. World-anchored overlays are translated
        by ``-origin`` to match.
        """
        for ly, row in enumerate(self._tiles):
            for lx, tile in enumerate(row):
                yield lx, ly, tile

    def iter_tiles(self) -> Iterator[Tile]:
        """Yield every tile, no coordinates.

        Replaces ``for row in level.tiles: for tile in row`` sweeps
        (FOV clear, terrain counts) that don't care where a cell is.
        """
        for row in self._tiles:
            yield from row

    def iter_rows(self) -> Iterator[list[Tile]]:
        """Yield the physical tile rows top-to-bottom.

        For serialization and client grid building, which need the raw
        ``height`` × ``width`` array. Coordinate consumers should use
        ``iter_world`` / ``iter_local`` instead.
        """
        yield from self._tiles
