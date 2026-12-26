"""Builder / level walk → ``V5OpEntry(V5StrokeOp)``.

:func:`emit_strokes` walks ``builder.ctx`` + ``level`` + ``site``
to produce the v5 wall stroke stream — mirrors the
ExteriorWallOp / InteriorWallOp / CorridorWallOp emission order
across :func:`_emit_walls_and_floors_ir`,
:func:`emit_site_overlays`, and :func:`emit_building_overlays`.

Ordering matches the v4 IR_STAGES sequence so the v5 op stream
stays positionally identical to the legacy translator output:

1. Per RectShape room ExteriorWallOp(DungeonInk).
2. Per smooth-shape room ExteriorWallOp(DungeonInk).
3. Per disjoint cave system ExteriorWallOp(CaveInk).
4. Single CorridorWallOp(DungeonInk).
5. Site enclosure ExteriorWallOp (when ``builder.site`` is set
   and the level is the site's surface).
6. Building-floor InteriorWallOps + masonry ExteriorWallOp (when
   ``builder.site`` is set and ``level.building_id`` matches one
   of ``site.buildings``).
"""

from __future__ import annotations

from typing import Any

from nhc.rendering._outline_helpers import site_walls
from nhc.rendering.ir._fb.CornerStyle import CornerStyle
from nhc.rendering.ir._fb.CutStyle import CutStyle
from nhc.rendering.ir._fb.MaterialFamily import MaterialFamily
from nhc.rendering.ir._fb.Op import Op
from nhc.rendering.ir._fb.OpEntry import OpEntryT
from nhc.rendering.ir._fb.StrokeOp import StrokeOpT
from nhc.rendering.ir._fb.WallTreatment import WallTreatment
from nhc.rendering.emit.materials import (
    STONE_ASHLAR, STONE_BRICK, WOOD_OAK,
    wall_material_adobe, wall_material_deck, wall_material_fortification,
    wall_material_masonry,
    wall_material_palisade, wall_material_partition,
    wall_material_plain_stroke,
)


def _wrap(stroke_op: StrokeOpT) -> OpEntryT:
    entry = OpEntryT()
    entry.opType = Op.StrokeOp
    entry.op = stroke_op
    return entry


def _make_stroke_op(
    *,
    region_ref: str = "",
    outline: Any | None = None,
    wall_material: Any,
    cuts: list[Any] | None = None,
) -> StrokeOpT:
    op = StrokeOpT()
    op.regionRef = region_ref
    op.outline = outline
    op.wallMaterial = wall_material
    op.cuts = list(cuts or [])
    return op


def _room_walls(room: Any, seed: int) -> Any:
    """Wall material of a room: its own, or the plain stroke."""
    name = getattr(room, "walls", "")
    if not name:
        return wall_material_plain_stroke()
    from nhc.rendering.surfaces import WALLS
    return WALLS[name](seed + 0xBE71)


def emit_strokes(builder: Any) -> list[OpEntryT]:
    """Walk builder.ctx + level + site to produce V5StrokeOp entries.

    Defensive on synthetic fixture builders: skips the dungeon-path
    (rect / smooth / cave / corridor) layer when the level lacks
    per-tile data, but still surfaces site / building strokes when
    the matching builder.site stub is present.
    """
    from nhc.dungeon.generators.cellular import CaveShape
    from nhc.dungeon.model import (
        CircleShape, CrossShape, HybridShape, LShape, OctagonShape,
        PillShape, PolygonShape, RectShape, TempleShape, VectorShape,
    )
    from nhc.rendering._cave_geometry import _cave_raw_exterior_coords
    from nhc.rendering._floor_layers import (
        _collect_cave_systems, _collect_corridor_tiles,
    )
    from nhc.rendering._outline_helpers import (
        cuts_for_cave_mouths, cuts_for_doorless_openings, cuts_for_room_corridor_openings,
        cuts_for_room_doors, cuts_of_shape,
    )

    ctx = builder.ctx
    level = ctx.level
    result: list[OpEntryT] = []

    if getattr(level, "_tiles", None) is not None:
        cave_tiles: set[tuple[int, int]] = (
            set(ctx.cave_tiles)
            if getattr(ctx, "cave_tiles", None) else set()
        )
        cave_region_rooms: set[int] = set()
        if cave_tiles:
            for idx, room in enumerate(level.rooms):
                if isinstance(room.shape, CaveShape):
                    cave_region_rooms.add(idx)
        suppress_room_walls = bool(getattr(ctx, "building_polygon", None))

        # Special rooms in a dug floor: what has to do with corridors
        # goes by squares, and what is between two of them by its wall.
        vectors = {
            s for room in level.rooms if isinstance(room.shape, VectorShape)
            for s in room.floor_tiles()
        } if getattr(level, "hull", None) is None else None

        # 1. Rect rooms.
        if not suppress_room_walls:
            for room in level.rooms:
                if not isinstance(room.shape, (RectShape, PolygonShape)):
                    continue
                wm = _room_walls(room, ctx.seed)
                cuts = (
                    cuts_of_shape(room.shape.cuts)
                    + _cuts_dug(room, level, vectors)
                    if isinstance(room.shape, VectorShape) else
                    cuts_for_room_doors(room, level)
                    + cuts_for_room_corridor_openings(room, level)
                )
                result.append(_wrap(_make_stroke_op(
                    region_ref=room.id,
                    outline=(_masonry_line(room.shape.polygon, wm)
                             if isinstance(room.shape, VectorShape)
                             else None),
                    wall_material=wm,
                    cuts=cuts,
                )))

        # 2. Smooth-shape rooms.
        if not suppress_room_walls:
            for idx, room in enumerate(level.rooms):
                if idx in cave_region_rooms:
                    continue
                shape = room.shape
                if not isinstance(shape, (
                    OctagonShape, LShape, TempleShape, CircleShape,
                    PillShape, CrossShape, HybridShape,
                )):
                    continue
                wm = _room_walls(room, ctx.seed)
                cuts = (
                    cuts_for_room_doors(room, level)
                    + cuts_for_doorless_openings(room, level)
                )
                result.append(_wrap(_make_stroke_op(
                    region_ref=room.id,
                    wall_material=wm,
                    cuts=cuts,
                )))

        # 3. Cave systems.
        if cave_tiles:
            for i, tile_group in enumerate(_collect_cave_systems(cave_tiles)):
                coords = _cave_raw_exterior_coords(tile_group)
                if not coords or len(coords) < 4:
                    continue
                wm = wall_material_plain_stroke()
                result.append(_wrap(_make_stroke_op(
                    region_ref=f"cave.{i}",
                    wall_material=wm,
                    cuts=cuts_for_cave_mouths(level, set(tile_group)),
                )))

        # 4. Corridor (single op).
        corridor_tiles = _collect_corridor_tiles(level, cave_tiles)
        if corridor_tiles:
            wm = wall_material_plain_stroke()
            result.append(_wrap(_make_stroke_op(
                region_ref="corridor",
                wall_material=wm,
                cuts=[],
            )))

    result.extend(_emit_hull_strokes(level))

    # 5. Site enclosure (when site.surface == level).
    site = getattr(builder, "site", None)
    if site is not None and level is getattr(site, "surface", None):
        result.extend(_emit_site_enclosure_strokes(builder, site))
        for i, b in enumerate(getattr(site, "buildings", None) or []):
            if getattr(b, "roofless", False):
                result.extend(_emit_building_floor_strokes(
                    builder, b, b.ground, building_index=i))

    # 6. Building-floor walls (when level.building_id matches a
    # building in site.buildings).
    if site is not None:
        building_id = getattr(level, "building_id", None)
        if building_id is not None:
            for i, b in enumerate(getattr(site, "buildings", []) or []):
                if b.id == building_id:
                    result.extend(_emit_building_floor_strokes(
                        builder, b, level, building_index=i,
                    ))
                    break

    return result


def _cuts_dug(room: Any, level: Any, vectors: set | None) -> list[Any]:
    """Openings of a room of any shape to the corridors about it."""
    from nhc.rendering._outline_helpers import (
        cuts_for_room_corridor_openings, cuts_for_room_doors,
    )

    if vectors is None:
        return []
    return (cuts_for_room_doors(room, level, but=vectors)
            + cuts_for_room_corridor_openings(room, level))


def _masonry_line(polygon: Any, wall: Any) -> Any:
    """A coarser outline for walls that are laid stone by stone.

    A curve has more corners than stones; on sides as long as a couple
    of them the courses read as masonry. ``None`` for any other wall.
    """
    from nhc.rendering._ir_helpers import CELL
    from nhc.rendering._outline_helpers import outline_from_polygon

    if wall.treatment != WallTreatment.Masonry:
        return None
    ring = polygon.simplify(0.02).exterior.coords
    return outline_from_polygon(
        [(x * CELL, y * CELL) for x, y in list(ring)[:-1]])


def _emit_hull_strokes(level: Any) -> list[OpEntryT]:
    """The skin of a ship, and what runs along its decks."""
    from nhc.rendering._ir_helpers import CELL
    from nhc.rendering._outline_helpers import (
        cuts_of_shape, outline_from_polygon,
    )
    from nhc.rendering.surfaces import RUNS, WALLS

    result: list[OpEntryT] = []
    for run in getattr(level, "runs", None) or []:
        result.append(_wrap(_make_stroke_op(
            outline=outline_from_polygon(
                [(x * CELL, y * CELL) for x, y in run.points], closed=False),
            wall_material=wall_material_deck(RUNS[run.kind], run.width))))
    hull = getattr(level, "hull", None)
    if hull is not None:
        from nhc.rendering.ir_emitter import (
            _multiring_outline, _vector_rings,
        )
        wall = WALLS[hull.walls](0)
        # Not by its region: through an opening one sees what is
        # outside, and not the works that the region is painted with.
        result.append(_wrap(_make_stroke_op(
            outline=_masonry_line(hull.polygon, wall) or _multiring_outline(
                _vector_rings(hull.polygon)),
            wall_material=wall, cuts=cuts_of_shape(hull.cuts))))
    return result


# ``Enclosure.corners`` → block drawn at each corner.
_CORNERS: dict[str, int] = {
    "merlon": CornerStyle.Merlon, "diamond": CornerStyle.Diamond,
    "round": CornerStyle.Round, "crow": CornerStyle.Crow,
}


def _emit_site_enclosure_strokes(
    builder: Any, site: Any,
) -> list[OpEntryT]:
    """The walls of a site, the outer one first."""
    return [op for n, (region, wall) in enumerate(site_walls(site))
            for op in _emit_wall_strokes(builder, region, wall, n)]


def _emit_wall_strokes(
    builder: Any, region: str, enclosure: Any, n: int,
) -> list[OpEntryT]:
    """One :class:`Enclosure`, ``n``-th of its site, as a stroke.

    Gate format dispatch:

    - Real :class:`Site.Enclosure` ships ``(x, y, length_tiles)``
      int triples; we project them to ``(edge_idx, t, half_px)``
      via closest-edge mapping (same logic as
      :func:`emit_site_overlays`).
    - Synthetic fixtures ship pre-projected ``(edge_idx, t,
      half_px)`` triples (detected via float in slots 1 / 2);
      passed through unchanged.
    """
    from nhc.rendering._outline_helpers import (
        cuts_for_enclosure_gates, project_site_gate_cut,
    )
    from nhc.rendering._ir_helpers import CELL, PADDING

    kind = enclosure.kind
    coords_px = [
        (float(x * CELL), float(y * CELL))
        for (x, y) in enclosure.polygon
    ]
    poly_px = [
        (PADDING + x * CELL, PADDING + y * CELL)
        for (x, y) in enclosure.polygon
    ]

    raw_gates = list(enclosure.gates or [])
    gates_param: list[tuple[int, float, float]] = []
    for gate in raw_gates:
        if (
            len(gate) == 3
            and isinstance(gate[1], float)
        ):
            # Pre-projected (edge_idx, t_center, half_px).
            gates_param.append(
                (int(gate[0]), float(gate[1]), float(gate[2]))
            )
            continue
        # Real Site format: (x, y, length_tiles) — project the gate's
        # centre onto the nearest wall edge so the opening covers the
        # gate's full tile span (not half a gate too far north).
        gates_param.append(project_site_gate_cut(gate, poly_px))
    cuts = cuts_for_enclosure_gates(
        coords_px, gates_param, CutStyle.WoodGate,
    ) + cuts_for_enclosure_gates(
        coords_px,
        [(edge, at, half * CELL)
         for edge, at, half in getattr(enclosure, "gaps", None) or []],
        0,      # CutStyle.None: an opening and nothing in it
    ) + cuts_for_enclosure_gates(
        coords_px,
        [(edge, at, half * CELL) for edge, at, half in getattr(
            enclosure, "water_gates", None) or []],
        CutStyle.PortcullisGate,
    )
    base_seed = builder.ctx.seed
    rng_seed = (base_seed + 0xE101 + n) & 0xFFFFFFFFFFFFFFFF
    corner_style = getattr(enclosure, "corner_style", None)
    if corner_style is None:
        corner_style = _CORNERS.get(
            getattr(enclosure, "corners", ""), CornerStyle.Merlon)
    if kind == "palisade":
        wm = wall_material_palisade(
            corner_style=corner_style, seed=rng_seed,
        )
    else:
        wm = wall_material_fortification(
            corner_style=corner_style, seed=rng_seed,
        )
    return [_wrap(_make_stroke_op(
        region_ref=region,
        wall_material=wm,
        cuts=cuts,
    ))]


def _emit_building_floor_strokes(
    builder: Any, building: Any, level: Any, *, building_index: int,
) -> list[OpEntryT]:
    """Replicate :func:`emit_building_walls` as v5 strokes."""
    from nhc.rendering._outline_helpers import (
        cuts_for_building_doors, outline_from_polygon,
    )
    from nhc.rendering._ir_helpers import CELL
    from nhc.rendering.ir_emitter import (
        _coalesced_interior_edges, _tile_corner_delta,
    )

    # Map building.interior_wall_material → v5 partition (family, style).
    _PARTITION_FAMILY_STYLE: dict[str, tuple[int, int]] = {
        "stone": (MaterialFamily.Stone, STONE_ASHLAR),
        "brick": (MaterialFamily.Stone, STONE_BRICK),
        "wood":  (MaterialFamily.Wood,  WOOD_OAK),
    }
    # Map building.wall_material → v5 masonry (family, style).
    _MASONRY_FAMILY_STYLE: dict[str, tuple[int, int]] = {
        "brick": (MaterialFamily.Stone, STONE_BRICK),
        "stone": (MaterialFamily.Stone, STONE_ASHLAR),
    }

    # Walls without courses of brick or stone to draw.
    _PLAIN_WALLS: dict[str, Any] = {
        "adobe": wall_material_adobe,
        "wood": lambda seed: wall_material_partition(
            family=MaterialFamily.Wood, style=WOOD_OAK, seed=seed),
    }

    result: list[OpEntryT] = []

    edges = _coalesced_interior_edges(level)
    if edges:
        family, style = _PARTITION_FAMILY_STYLE.get(
            getattr(building, "interior_wall_material", "stone"),
            (MaterialFamily.Stone, STONE_ASHLAR),
        )
        wm = wall_material_partition(family=family, style=style, seed=0)
        for (ax, ay, a_corner, bx, by, b_corner) in edges:
            adx, ady = _tile_corner_delta(a_corner)
            bdx, bdy = _tile_corner_delta(b_corner)
            point_a = ((ax + adx) * CELL, (ay + ady) * CELL)
            point_b = ((bx + bdx) * CELL, (by + bdy) * CELL)
            outline = outline_from_polygon(
                [point_a, point_b], closed=False,
            )
            result.append(_wrap(_make_stroke_op(
                outline=outline,
                wall_material=wm,
                cuts=[],
            )))

    wall_material = getattr(building, "wall_material", None)
    if wall_material in _PLAIN_WALLS:
        result.append(_wrap(_make_stroke_op(
            region_ref=f"building.{building_index}",
            wall_material=_PLAIN_WALLS[wall_material](seed=0),
            cuts=cuts_for_building_doors(building, level),
        )))
    if wall_material in _MASONRY_FAMILY_STYLE:
        family, style = _MASONRY_FAMILY_STYLE[wall_material]
        base_seed = builder.ctx.seed
        rng_seed = (
            base_seed + 0xBE71 + building_index
        ) & 0xFFFFFFFFFFFFFFFF
        wm = wall_material_masonry(
            family=family, style=style,
            corner_style=CornerStyle.Merlon, seed=rng_seed,
        )
        cuts = cuts_for_building_doors(building, level)
        result.append(_wrap(_make_stroke_op(
            region_ref=f"building.{building_index}",
            wall_material=wm,
            cuts=cuts,
        )))

    return result
