"""Builder / level walk → ``V5OpEntry(V5PaintOp)``.

:func:`emit_paints` walks ``builder.ctx`` + ``level`` + per-tile
decorator predicates to produce the v5 PaintOp stream — mirrors
the source logic of the FloorOp + DecoratorOp emission branches in
:func:`nhc.rendering._floor_layers._emit_walls_and_floors_ir` /
:func:`_emit_floor_detail_ir`.

Emission order matches the v4 pipeline so PSNR parity with the
existing translator stays tight:

1. Cave systems (one V5PaintOp(Cave) per disjoint cave system).
2. Per non-cave room (Plain family).
3. Merged corridor region (Plain family).
4. Building polygon base fill (Wood or Plain).
5. Per-tile wood floor (Wood family) when ``is_wood`` and no
   building polygon is set.
6. Stone-variant decorators (per-style V5PaintOp(Stone)).
"""

from __future__ import annotations

from typing import Any

from nhc.rendering.ir._fb.MaterialFamily import MaterialFamily
from nhc.rendering.ir._fb.Op import Op
from nhc.rendering.ir._fb.OpEntry import OpEntryT
from nhc.rendering.ir._fb.PaintOp import PaintOpT
from nhc.rendering.emit.materials import (
    EARTH_GRASS,
    EARTH_TRAIL,
    LIQUID_LAVA,
    LIQUID_SHORE,
    LIQUID_WATER,
    SPECIAL_CHASM,
    STONE_ASHLAR,
    STONE_ASHLAR_STAGGERED_JOINT,
    STONE_BRICK,
    STONE_BRICK_RUNNING_BOND,
    STONE_COBBLE_HERRINGBONE,
    STONE_COBBLESTONE,
    STONE_FIELDSTONE,
    STONE_FLAGSTONE,
    STONE_OPUS_ROMANO,
    material_cave,
    material_earth,
    material_liquid,
    material_plain,
    material_special,
    material_stone,
    material_wood,
)


# The sub-patterns of ground that is higher or lower than what is about
# it (``painter/relief.rs``).
RELIEFS = {"knoll": 3, "crag": 4, "hollow": 5, "crater": 6}


def _wrap(paint_op: PaintOpT) -> OpEntryT:
    entry = OpEntryT()
    entry.opType = Op.PaintOp
    entry.op = paint_op
    return entry


def _make_paint_op(
    *, region_ref: str, material, subtract_region_refs: list[str] | None = None
) -> PaintOpT:
    op = PaintOpT()
    op.regionRef = region_ref
    op.subtractRegionRefs = list(subtract_region_refs or [])
    op.material = material
    return op


# Squares that make a quarter of a city, and not a yard or a corner.
BROAD = 60


def _broad_regions(builder: Any, prefix: str) -> set[str]:
    """The regions of a kind with room for a floor of their own."""
    from nhc.rendering._ir_helpers import CELL

    broad = set()
    for region in builder.regions:
        if not region.id.startswith(f"{prefix}."):
            continue
        outline = region.outline
        ring = outline.vertices
        if outline.rings:
            first = outline.rings[0]
            ring = ring[first.start:first.start + first.count]
        twice = sum(a.x * b.y - b.x * a.y
                    for a, b in zip(ring, [*ring[1:], ring[0]]))
        if abs(twice) / 2 >= BROAD * CELL * CELL:
            broad.add(region.id)
    return broad


def _roofless(builder: Any) -> list[tuple[int, Any]]:
    """The roofless buildings of a site seen from above."""
    site = getattr(builder, "site", None)
    if site is None or builder.ctx.level is not getattr(
            site, "surface", None):
        return []
    return [(i, b) for i, b in enumerate(site.buildings or [])
            if getattr(b, "roofless", False)]


def emit_paints(builder: Any) -> list[OpEntryT]:
    """Walk builder.ctx + level to produce V5PaintOp entries.

    Defensive on synthetic fixture builders: returns an empty list
    when the grid (``level._tiles``) is missing.
    """
    from nhc.dungeon.generators.cellular import CaveShape
    from nhc.dungeon.model import (
        CircleShape, CrossShape, HybridShape, LShape, OctagonShape,
        PillShape, PolygonShape, RectShape, TempleShape,
    )
    from nhc.dungeon.model import Terrain
    from nhc.rendering.surfaces import FLOORS
    from nhc.rendering._floor_layers import (
        _collect_cave_systems, _collect_corridor_components,
        _collect_corridor_tiles,
    )
    from nhc.rendering.ir_emitter import _corridor_component_rings

    ctx = builder.ctx
    level = ctx.level
    tiles_grid = getattr(level, "_tiles", None)
    if tiles_grid is None:
        return []

    cave_tiles: set[tuple[int, int]] = (
        set(ctx.cave_tiles) if getattr(ctx, "cave_tiles", None) else set()
    )
    is_wood = getattr(ctx, "interior_finish", "") == "wood"
    # In a house whose rooms chose their floors, the others show its own.
    suppress_rect_rooms = bool(getattr(ctx, "building_polygon", None)) or (
        is_wood and any(getattr(r, "floor", "") for r in level.rooms))
    cave_region_rooms: set[int] = set()
    if cave_tiles:
        for idx, room in enumerate(level.rooms):
            if isinstance(room.shape, CaveShape):
                cave_region_rooms.add(idx)

    # Pre-collect terrain + stone-decorator region ids registered by
    # ``_emit_floor_layers`` / ``emit_regions``. Each "<kind>.<i>" in
    # builder.regions corresponds to one disjoint cluster (water /
    # lava / chasm / grass / paved / brick / flagstone / opus_romano /
    # fieldstone) and gets one PaintOp here.
    terrain_region_ids: dict[str, list[str]] = {
        "water": [], "lava": [], "chasm": [], "grass": [],
        "paved": [], "brick": [], "flagstone": [],
        "opus_romano": [], "fieldstone": [], "pavement": [],
        "ground": [], "inlay": [],
    }
    for region in builder.regions:
        rid = region.id
        if isinstance(rid, bytes):
            rid = rid.decode()
        for prefix in terrain_region_ids:
            if rid.startswith(f"{prefix}."):
                terrain_region_ids[prefix].append(rid)
                break

    result: list[OpEntryT] = []

    # 1. Cave systems.
    if cave_tiles:
        from nhc.rendering._cave_geometry import _cave_raw_exterior_coords
        for i, tile_group in enumerate(_collect_cave_systems(cave_tiles)):
            coords = _cave_raw_exterior_coords(tile_group)
            if not coords or len(coords) < 4:
                continue
            # Translator-side parity: v4 FloorOp(CaveFloor) → Cave-Limestone.
            result.append(_wrap(_make_paint_op(
                region_ref=f"cave.{i}",
                material=material_cave(seed=0),
            )))

    # The works of a ship, under its rooms.
    hull = getattr(level, "hull", None)
    if hull is not None:
        result.append(_wrap(_make_paint_op(
            region_ref="hull", material=FLOORS[hull.bulk](ctx.seed))))

    # 2. Per-room (excluding cave rooms; suppressed when building
    # polygon is set).
    for idx, room in enumerate(level.rooms):
        if idx in cave_region_rooms:
            continue
        if suppress_rect_rooms and not getattr(room, "floor", ""):
            continue
        shape = room.shape
        if not isinstance(shape, (
            RectShape, OctagonShape, LShape, TempleShape,
            CircleShape, PillShape, CrossShape, HybridShape,
            PolygonShape,
        )):
            continue
        result.append(_wrap(_make_paint_op(
            region_ref=room.id,
            material=FLOORS[getattr(room, "floor", "") or "plain"](
                ctx.seed + 333 + idx),
        )))

    # What is laid into their floors.
    for rid in terrain_region_ids["inlay"]:
        n = int(rid.split(".")[1])
        result.append(_wrap(_make_paint_op(
            region_ref=rid,
            material=FLOORS[level.inlays[n].floor](ctx.seed + 91 + n))))

    # 3. Terrain regions — water / lava / chasm / grass clusters
    # picked up by emit_regions land here as PaintOps with the
    # canonical v5 family material. Mirrors the v4 TerrainTintOp's
    # translucent tint over the white floor; the v5 painter's
    # Liquid / Earth / Special families are responsible for the
    # actual color.
    # Grass first: its regions are outlines without holes, and would
    # cover any pond they surround.
    ground = getattr(level.metadata, "ground", "") if getattr(
        level, "metadata", None) else ""
    if not ground and getattr(
            getattr(level, "metadata", None), "soft_shores", False):
        ground = "forest-floor"     # no lawns down there
    for rid in terrain_region_ids["grass"]:
        result.append(_wrap(_make_paint_op(
            region_ref=rid,
            material=(FLOORS[ground](ctx.seed) if ground
                      else material_earth(style=EARTH_GRASS, seed=0)),
        )))
    patches = getattr(level, "patches", None) or []
    for rid in terrain_region_ids["ground"]:
        patch = patches[int(rid.split(".")[1])]
        material = FLOORS[patch.kind](ctx.seed)
        material.subPattern = RELIEFS.get(patch.relief, int(patch.upright))
        result.append(_wrap(_make_paint_op(
            region_ref=rid, material=material)))
    # Buildings without a roof show their floor.
    for i, building in _roofless(builder):
        result.append(_wrap(_make_paint_op(
            region_ref=f"building.{i}",
            material=FLOORS["crazy-paving"](ctx.seed + i))))
    from nhc.rendering.ir_emitter import _authored_outdoors
    authored = _authored_outdoors(builder)
    for rid in terrain_region_ids["water"]:
        water = material_liquid(style=LIQUID_WATER, seed=0)
        if authored:
            water.subPattern = LIQUID_SHORE
            water.seed = ctx.seed
        result.append(_wrap(_make_paint_op(region_ref=rid, material=water)))
    for rid in terrain_region_ids["lava"]:
        result.append(_wrap(_make_paint_op(
            region_ref=rid,
            material=material_liquid(style=LIQUID_LAVA, seed=0),
        )))
    for rid in terrain_region_ids["chasm"]:
        result.append(_wrap(_make_paint_op(
            region_ref=rid,
            material=material_special(style=SPECIAL_CHASM, seed=0),
        )))

    # 4. Corridor (merged) — gated identically to emit_regions and
    # _emit_walls_and_floors_ir's corridor block.
    corridor_tiles = _collect_corridor_tiles(level, cave_tiles)
    if corridor_tiles:
        components = _collect_corridor_components(corridor_tiles)
        has_valid_ring = any(
            ring_coords and len(ring_coords) >= 4
            for comp in components
            for ring_coords, _ in _corridor_component_rings(comp)
        )
        if has_valid_ring:
            result.append(_wrap(_make_paint_op(
                region_ref="corridor",
                material=material_plain(seed=0),
            )))

    # 4. Building floor base fill. A building's interior is the
    # ``dungeon`` region (``build_render_context`` gives it the
    # building's polygon); an empty ``region_ref`` would be dropped by
    # the rasteriser and leave the boards unpainted.
    if getattr(ctx, "building_polygon", None) or is_wood:
        material = material_wood(seed=0) if is_wood else material_plain(seed=0)
        # Paving goes by squares, and would leave the corners of an
        # octagon bare: the base is of the same stone.
        for prefix, name in (("paved", "setts"), ("brick", "brick"),
                             ("flagstone", "flagstone")):
            if suppress_rect_rooms and not is_wood and (
                    terrain_region_ids[prefix]):
                material = FLOORS[name](ctx.seed + 333)
        base = _wrap(_make_paint_op(region_ref="dungeon", material=material))
        # With the building's polygon only the rooms that chose a floor
        # were painted, and theirs goes over the base.
        result.insert(0 if suppress_rect_rooms else len(result), base)

    # 5. Stone-variant decorators — emit one PaintOp per disjoint
    # ``<prefix>.<i>`` region registered by ``_emit_floor_layers``.
    # Gated on the wood short-circuit (the v4 emit returns before the
    # decorator pass when ``interior_finish == "wood"``).
    if not is_wood:
        deco_seed = ctx.seed + 333
        # Settlement assemblers stamp ``surface.metadata.street_material``
        # to override the global ``paved.*`` default per size class
        # (hamlet → FieldStone, village → Cobble Rubble, town →
        # Flagstone, city → Brick FlemishBond). ``pavement_material``
        # similarly overrides the ``pavement.*`` default for the city's
        # open-courtyard plaza (Ashlar StaggeredJoint). ``None`` on
        # either falls back to the global default used by keep /
        # mansion courtyards and synthetic fixtures.
        street_override = getattr(level.metadata, "street_material", None)
        pavement_override = getattr(
            level.metadata, "pavement_material", None,
        )
        broad = _broad_regions(builder, "pavement")
        for region_prefix, style, sub_pattern in (
            # The squares about the streets lie under them; the order is
            # that of ``over`` in ``emit_regions``.
            ("pavement", STONE_ASHLAR, STONE_ASHLAR_STAGGERED_JOINT),
            ("paved", STONE_COBBLESTONE, STONE_COBBLE_HERRINGBONE),
            ("brick", STONE_BRICK, STONE_BRICK_RUNNING_BOND),
            ("flagstone", STONE_FLAGSTONE, 0),
            ("opus_romano", STONE_OPUS_ROMANO, 0),
            ("fieldstone", STONE_FIELDSTONE, 0),
        ):
            for n, rid in enumerate(terrain_region_ids[region_prefix]):
                override = None
                quarters = getattr(level.metadata, "quarters", ())
                if region_prefix == "pavement" and quarters and (
                        own := quarters[n % len(quarters)]) and (
                        rid in broad):
                    result.append(_wrap(_make_paint_op(
                        region_ref=rid, material=FLOORS[own](deco_seed))))
                    continue
                if region_prefix == "paved":
                    override = street_override
                elif region_prefix == "pavement":
                    override = pavement_override
                if override is not None:
                    family, op_style, op_sub = override
                    if family == MaterialFamily.Earth:
                        earth = material_earth(style=op_style, seed=deco_seed)
                        if authored:
                            earth.subPattern = EARTH_TRAIL
                        # A trail goes into the water, not over it.
                        result.append(_wrap(_make_paint_op(
                            region_ref=rid, material=earth,
                            subtract_region_refs=(
                                terrain_region_ids["water"] if authored
                                else []))))
                        continue
                else:
                    op_style = style
                    op_sub = sub_pattern
                result.append(_wrap(_make_paint_op(
                    region_ref=rid,
                    material=material_stone(
                        style=op_style,
                        sub_pattern=op_sub,
                        seed=deco_seed,
                    ),
                )))

    return result

