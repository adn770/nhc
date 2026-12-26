"""Cottage site assembler.

See ``design/biome_features.md`` §6. A cottage is a tiny one-
building forest site with a GARDEN ring around it and no
entities in v1.
"""

from __future__ import annotations

import random

from nhc.dungeon.building import Building
from nhc.dungeon.generators._stairs import (
    build_floors_with_stairs,
)
from nhc.dungeon.interior._floor import build_building_floor
from nhc.dungeon.interior.registry import ARCHETYPE_CONFIG
from nhc.dungeon.model import (
    CircleShape, EntityPlacement, Level, LShape, OctagonShape, Rect,
    RectShape, RoomShape,
    SurfaceType, Terrain, Tile,
)
from nhc.sites._site import (
    Site, is_clipped_corner_tile, outside_neighbour, paint_surface_doors,
    stamp_building_door,
)
from nhc.sites._types import SiteTier
from nhc.hexcrawl.model import Biome


# ── Cottage tunable constants ────────────────────────────────

# Per-kind tier table. M6b only defines the default tier
# (TINY) so the dispatcher can pass ``tier`` uniformly; further
# tier entries grow as gameplay calls for it.
COTTAGE_DIMS_BY_TIER: dict[SiteTier, tuple[int, int]] = {
    # Surface dims are the previous renderable area + 2 in each
    # axis (1-tile VOID margin on every side per
    # ``design/level_surface_layout.md``); the building pos shifts
    # by (+1, +1) to keep the cottage centred inside the new
    # buildable area.
    SiteTier.TINY: (24, 20),
}

COTTAGE_SURFACE_WIDTH = COTTAGE_DIMS_BY_TIER[SiteTier.TINY][0]
COTTAGE_SURFACE_HEIGHT = COTTAGE_DIMS_BY_TIER[SiteTier.TINY][1]
# How far the walls stand from the edge of the map, at the least.
COTTAGE_YARD = 6
# The shapes of a cottage and their sizes: the second is the depth.
COTTAGE_PLANS: tuple[tuple[str, int, int], ...] = (
    ("rect", 5, 5), ("rect", 7, 5), ("rect", 5, 7), ("rect", 8, 5),
    ("l", 7, 7), ("l", 8, 6), ("circle", 7, 7), ("octagon", 7, 7),
)
COTTAGE_GARDEN_RING = 1

# Phase 4b (M5) vegetation. Cottages are small, so densities are
# lower than the town tables -- a sparser scatter feels right at
# this footprint. Trees keep the canopy / roof clearance; bushes
# stay off the curated GARDEN ring.
COTTAGE_TREE_DENSITY = 0.06
COTTAGE_BUSH_DENSITY = 0.10
COTTAGE_BUSH_NEIGHBOUR_BIAS_MULT = 2.5

# design/biome_features.md §8: three-bucket occupant roll applied
# on cottage assembly. The friendly hermit is the headline
# outcome; the hostile witch adds combat variety; abandoned
# keeps the v1 silent cottage as a plausible find.
COTTAGE_CONTENT_WEIGHTS: list[tuple[str, float]] = [
    ("hermit", 0.40),
    ("witch", 0.30),
    ("abandoned", 0.30),
]


def assemble_cottage(
    site_id: str, rng: random.Random,
    biome: Biome | None = None,
    *, tier: SiteTier = SiteTier.TINY,
) -> Site:
    """Assemble a cottage site.

    ``biome`` is accepted for dispatcher symmetry with the other
    site assemblers; cottages are forest-only in v1 so the
    parameter is ignored for now. TODO (v2): branch on biome for
    mountain / swamp cottages once content supports them.

    ``tier`` is accepted for the unified ``Game.enter_site``
    dispatcher API (M6b). Today only ``TINY`` is supported -- the
    14x12 cottage footprint is intrinsic to the kind.
    """
    del biome  # unused in v1
    if tier is not SiteTier.TINY:
        raise ValueError(
            f"cottage only supports SiteTier.TINY; got {tier!r}",
        )

    plan, w, h = rng.choice(COTTAGE_PLANS)
    base_rect = Rect(
        rng.randint(COTTAGE_YARD, COTTAGE_SURFACE_WIDTH - COTTAGE_YARD - w),
        rng.randint(COTTAGE_YARD, COTTAGE_SURFACE_HEIGHT - COTTAGE_YARD - h),
        w, h)
    shape: RoomShape = {
        "l": LShape(rng.choice(LShape._VALID_CORNERS), winged=True),
        "circle": CircleShape(), "octagon": OctagonShape(),
    }.get(plan, RectShape())
    building = _build_cottage_building(
        f"{site_id}_cottage", shape, base_rect, rng,
    )

    door_xy = _place_entry_door(building, rng)
    door_map: dict[tuple[int, int], tuple[str, int, int]] = {}
    if door_xy is not None:
        neighbour = outside_neighbour(building, *door_xy)
        if neighbour is not None:
            door_map[neighbour] = (
                building.id, door_xy[0], door_xy[1],
            )
    building.validate()

    # v2 populator: roll hermit (friendly) / witch (hostile) /
    # abandoned (empty) per design/biome_features.md §8.
    _roll_cottage_content(building, rng)

    surface = _build_cottage_surface(
        f"{site_id}_surface", building,
    )

    site = Site(
        id=site_id,
        kind="cottage",
        buildings=[building],
        surface=surface,
        enclosure=None,
    )
    site.building_doors.update(door_map)
    paint_surface_doors(site, SurfaceType.GARDEN)
    _scatter_cottage_trees(site, rng)
    _scatter_cottage_bushes(site, rng)
    return site


def _scatter_cottage_trees(
    site: Site, rng: random.Random,
) -> None:
    """Scatter ``tree`` features across FIELD periphery.

    Predicate: FIELD tile, no existing feature, not 4-adjacent
    to the cottage footprint (canopies stay clear of the roof).
    """
    surface = site.surface
    footprints: set[tuple[int, int]] = set()
    for b in site.buildings:
        footprints |= b.base_shape.floor_tiles(b.base_rect)
    door_ring: set[tuple[int, int]] = set()
    for sx, sy in site.building_doors:
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            door_ring.add((sx + dx, sy + dy))
    for x, y, tile in surface.iter_world():
        if tile.terrain is not Terrain.GRASS:
            continue
        if tile.surface_type != SurfaceType.FIELD:
            continue
        if tile.feature is not None:
            continue
        if (x, y) in door_ring:
            continue
        blocked = False
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            if (x + dx, y + dy) in footprints:
                blocked = True
                break
        if blocked:
            continue
        if rng.random() < COTTAGE_TREE_DENSITY:
            tile.feature = "tree"


def _scatter_cottage_bushes(
    site: Site, rng: random.Random,
) -> None:
    """Scatter ``bush`` features across remaining FIELD tiles.

    Predicate: FIELD tile, no existing feature, not in the door
    4-ring. The GARDEN ring is excluded by the FIELD-only check
    (bushes stay off curated planting per cottage design).
    Footprint adjacency is NOT excluded -- the bush canopy stays
    inside its own tile (M3) so it never bleeds onto the roof.
    Neighbour-bias mirrors the town pass at the same multiplier.
    """
    surface = site.surface
    door_ring: set[tuple[int, int]] = set()
    for sx, sy in site.building_doors:
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            door_ring.add((sx + dx, sy + dy))

    bush_set: set[tuple[int, int]] = set()
    for x, y, tile in surface.iter_world():
        if tile.terrain is not Terrain.GRASS:
            continue
        if tile.surface_type != SurfaceType.FIELD:
            continue
        if tile.feature is not None:
            continue
        if (x, y) in door_ring:
            continue
        has_bush_nb = (
            (x - 1, y) in bush_set
            or (x, y - 1) in bush_set
        )
        prob = (
            COTTAGE_BUSH_DENSITY
            * COTTAGE_BUSH_NEIGHBOUR_BIAS_MULT
            if has_bush_nb
            else COTTAGE_BUSH_DENSITY
        )
        if rng.random() < prob:
            tile.feature = "bush"
            bush_set.add((x, y))


def _build_cottage_building(
    building_id: str, shape: RoomShape, base_rect: Rect,
    rng: random.Random,
) -> Building:
    floors, stair_links = build_floors_with_stairs(
        building_id=building_id,
        base_shape=shape,
        base_rect=base_rect,
        n_floors=1,
        descent=None,
        rng=rng,
        build_floor_fn=lambda idx, n, req: _build_cottage_floor(
            building_id, idx, shape, base_rect, n, rng,
            required_walkable=req,
        ),
    )
    floors[0].interior_floor = "wood"
    building = Building(
        id=building_id,
        base_shape=shape,
        base_rect=base_rect,
        floors=floors,
        descent=None,
        wall_material="brick",
        interior_floor="wood",
        interior_wall_material=(
            ARCHETYPE_CONFIG["cottage"].interior_wall_material
        ),
        roof_material="thatch",
    )
    building.stair_links = stair_links
    return building


def _build_cottage_floor(
    building_id: str, floor_idx: int,
    shape: RoomShape, base_rect: Rect,
    n_floors: int, rng: random.Random,
    required_walkable: frozenset[tuple[int, int]] = frozenset(),
) -> Level:
    level = build_building_floor(
        building_id=building_id,
        floor_idx=floor_idx,
        base_shape=shape,
        base_rect=base_rect,
        n_floors=n_floors,
        rng=rng,
        archetype="cottage",
        tags=["cottage_interior"],
        required_walkable=required_walkable,
    )
    level.interior_floor = "wood"
    return level


def _roll_cottage_content(
    building: Building, rng: random.Random,
) -> None:
    """Place exactly one NPC (hermit or witch) on the cottage's
    ground-floor room centre, or leave it empty.

    Rolls from :data:`COTTAGE_CONTENT_WEIGHTS`. Uses the interior
    floor tile closest to the room centre that isn't already a
    door, so the entity never sits under the door-crossing handler
    and the player meets them face-to-face on entry.
    """
    labels, weights = zip(*COTTAGE_CONTENT_WEIGHTS)
    outcome = rng.choices(list(labels), weights=list(weights), k=1)[0]
    if outcome == "abandoned":
        return

    ground = building.ground
    room = ground.rooms[0] if ground.rooms else None
    if room is None:
        return
    rect = room.rect
    cx = rect.x + rect.width // 2
    cy = rect.y + rect.height // 2

    def _usable(x: int, y: int) -> bool:
        tile = ground.tile_at(x, y)
        return (
            tile is not None
            and tile.terrain is Terrain.FLOOR
            and tile.feature is None
        )

    if not _usable(cx, cy):
        fallback: tuple[int, int] | None = None
        for y in range(rect.y, rect.y2):
            for x in range(rect.x, rect.x2):
                if _usable(x, y):
                    fallback = (x, y)
                    break
            if fallback is not None:
                break
        if fallback is None:
            return
        cx, cy = fallback

    ground.entities.append(EntityPlacement(
        entity_type="creature", entity_id=outcome, x=cx, y=cy,
    ))


def _place_entry_door(
    building: Building, rng: random.Random,
) -> tuple[int, int] | None:
    """Stamp a ``door_closed`` on an interior perimeter floor tile.

    Matches the farm / town convention: perimeter floor tiles
    whose neighbour is a WALL are eligible; the door feature sits
    on the floor side so the door-crossing handler can step the
    player from the outside surface tile through the door onto
    the interior.
    """
    ground = building.ground
    candidates: list[tuple[int, int]] = []
    for (px, py) in building.shared_perimeter():
        tile = ground.tile_at(px, py)
        if tile.feature is not None or is_clipped_corner_tile(
                building, px, py):
            continue
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nx, ny = px + dx, py + dy
            if not ground.in_bounds(nx, ny):
                continue
            if ground.tile_at(nx, ny).terrain is Terrain.WALL:
                candidates.append((px, py))
                break
    if not candidates:
        return None
    dx, dy = rng.choice(sorted(candidates))
    stamp_building_door(building, dx, dy)
    return (dx, dy)


def _build_cottage_surface(
    surface_id: str, building: Building,
) -> Level:
    surface = Level.create_empty(
        surface_id, surface_id, 0,
        COTTAGE_SURFACE_WIDTH, COTTAGE_SURFACE_HEIGHT,
    )
    surface.metadata.theme = "cottage"
    surface.metadata.ambient = "forest"
    surface.metadata.prerevealed = True

    # Only the cottage footprint blocks the outdoor surface --
    # no 1-tile buffer ring.
    footprint = building.base_shape.floor_tiles(building.base_rect)
    blocked: set[tuple[int, int]] = set()
    blocked |= footprint

    garden_tiles: set[tuple[int, int]] = set()
    for (x, y) in footprint:
        for dx in range(-COTTAGE_GARDEN_RING - 1,
                        COTTAGE_GARDEN_RING + 2):
            for dy in range(-COTTAGE_GARDEN_RING - 1,
                            COTTAGE_GARDEN_RING + 2):
                ax, ay = x + dx, y + dy
                if (ax, ay) in blocked:
                    continue
                if not surface.in_bounds(ax, ay):
                    continue
                dist = max(abs(dx), abs(dy))
                if dist == COTTAGE_GARDEN_RING + 1:
                    garden_tiles.add((ax, ay))

    # The outermost row / column on every side stays VOID — that's
    # the 1-tile margin contract per
    # ``design/level_surface_layout.md``.
    for y in range(1, surface.height - 1):
        for x in range(1, surface.width - 1):
            if (x, y) in blocked:
                continue
            # GARDEN and FIELD tiles both render on Terrain.GRASS
            # so the theme grass tint + blade strokes paint the
            # base look; the surface_type tag layers a hoe-row
            # (GARDEN) or scattered-stone (FIELD) overlay on top.
            if (x, y) in garden_tiles:
                tile = Tile(
                    terrain=Terrain.GRASS,
                    surface_type=SurfaceType.GARDEN,
                )
            else:
                tile = Tile(
                    terrain=Terrain.GRASS,
                    surface_type=SurfaceType.FIELD,
                )
            surface.set_tile(x, y, tile)
    return surface
