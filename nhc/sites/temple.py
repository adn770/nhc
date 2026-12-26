"""Temple site assembler.

See ``design/biome_features.md`` §6. A temple is a single stone
building with a priest on the ground floor, shared across four
biomes:

- ``mountain``: octagonal stone temple with bare floor surface.
- ``forest``: rectangular stone temple with a GARDEN ring.
- ``sandlands`` / ``icelands``: mysterious variants -- octagonal
  stone with 2-4 perimeter wall tiles dropped back to VOID so
  the building reads as weathered / half-collapsed.

v1 is deliberately minimal: no descent, no enclosure, one
building. M16 will redesign temple layouts (vertical halls,
multi-stair landings); the API here is stable enough that the
swap will be a drop-in.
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
    CircleShape, CrossShape, EntityPlacement, Level, OctagonShape, Rect,
    RectShape, RoomShape, SurfaceType, Terrain, Tile,
)
from nhc.dungeon.room_types import (
    TEMPLE_SERVICES_DEFAULT, TEMPLE_STOCK_DEFAULT,
)
from nhc.sites._site import (
    Site, is_clipped_corner_tile, outside_neighbour, paint_surface_doors,
    stamp_building_door,
)
from nhc.sites._types import SiteTier
from nhc.hexcrawl.model import Biome


# ── Temple tunable constants ─────────────────────────────────

# Per-kind tier table. M6b only supports the default tier
# (SMALL); future tiers can grow when gameplay calls for it.
TEMPLE_DIMS_BY_TIER: dict[SiteTier, tuple[int, int]] = {
    # Surface dims are the previous renderable area + 2 in each
    # axis (1-tile VOID margin on every side per
    # ``design/level_surface_layout.md``); the building pos shifts
    # by (+1, +1) to keep the shrine centred inside the new
    # buildable area.
    SiteTier.SMALL: (46, 36),
}

TEMPLE_SURFACE_WIDTH = TEMPLE_DIMS_BY_TIER[SiteTier.SMALL][0]
TEMPLE_SURFACE_HEIGHT = TEMPLE_DIMS_BY_TIER[SiteTier.SMALL][1]
TEMPLE_CENTRE = (23, 18)
# The plans of a temple, with their sizes: where there are woods, and
# where it stands on bare rock.
TEMPLE_PLANS: tuple[tuple[RoomShape, int, int], ...] = (
    (RectShape(), 8, 8), (RectShape(), 12, 7), (RectShape(), 7, 12),
    (CrossShape(), 12, 12), (CircleShape(), 11, 11),
    (OctagonShape(), 10, 10),
)
TEMPLE_ROCK_PLANS: tuple[tuple[RoomShape, int, int], ...] = (
    (OctagonShape(), 8, 8), (OctagonShape(), 11, 11),
    (CircleShape(), 9, 9), (CrossShape(), 12, 12),
)
TEMPLE_GARDEN_RING = 1
TEMPLE_MYSTERIOUS_DROP_RANGE = (2, 4)
# Tiles of flagstone courtyard hugging the shrine on every side
# (Chebyshev distance 1..N from the footprint). The ring exactly
# one tile beyond that is planted with a flower border.
TEMPLE_PAVED_RING_WIDTH = 2
# Low-density wild scatter on the grass beyond the courtyard +
# flower border (forest temples only — other biomes have no
# grass out there). Per remaining-grass-tile probabilities.
TEMPLE_GRASS_TREE_P = 0.03
TEMPLE_GRASS_BUSH_P = 0.05
TEMPLE_GRASS_FLOWER_P = 0.04


def assemble_temple(
    site_id: str, rng: random.Random,
    biome: Biome | None = None,
    *, tier: SiteTier = SiteTier.SMALL,
) -> Site:
    """Assemble a temple site.

    ``tier`` is accepted for the unified ``Game.enter_site``
    dispatcher API (M6b). Today only ``SMALL`` is supported.

    ``biome`` selects the variant (see module docstring). ``None``
    defaults to the forest layout so legacy call sites without a
    biome still produce a reasonable temple.
    """
    if tier is not SiteTier.SMALL:
        raise ValueError(
            f"temple only supports SiteTier.SMALL; got {tier!r}",
        )
    if biome is None:
        biome = Biome.FOREST

    shape, w, h = rng.choice(
        TEMPLE_PLANS if biome is Biome.FOREST else TEMPLE_ROCK_PLANS)
    base_rect = Rect(
        TEMPLE_CENTRE[0] - w // 2, TEMPLE_CENTRE[1] - h // 2, w, h)
    building = _build_temple_building(
        f"{site_id}_shrine", shape, base_rect, rng,
    )

    # Mysterious variants drop a few perimeter wall tiles back to
    # VOID. Do this BEFORE placing the door so the door is never
    # chosen on a tile that was just removed.
    if biome in (Biome.SANDLANDS, Biome.ICELANDS):
        _drop_perimeter_walls(building, rng)

    door_xy = _place_entry_door(building, rng)
    door_map: dict[tuple[int, int], tuple[str, int, int]] = {}
    if door_xy is not None:
        neighbour = outside_neighbour(building, *door_xy)
        if neighbour is not None:
            door_map[neighbour] = (
                building.id, door_xy[0], door_xy[1],
            )
    building.validate()

    # Priest placement on the ground-floor room centre. Mysterious
    # variants still get one -- but it's a hermit_priest with a
    # reduced service menu (v2 M15) rather than the full-service
    # priest. See design/biome_features.md §8.
    _place_priest(building, biome)
    _apply_mysterious_dressing(building, biome)

    surface = _build_temple_surface(
        f"{site_id}_surface", building, biome,
    )
    _scatter_temple_grass(surface, rng)

    site = Site(
        id=site_id,
        kind="temple",
        buildings=[building],
        surface=surface,
        enclosure=None,
    )
    site.building_doors.update(door_map)
    paint_surface_doors(site, _default_surface_type(biome))
    return site


def _default_surface_type(biome: Biome) -> SurfaceType:
    if biome is Biome.FOREST:
        return SurfaceType.GARDEN
    # Mountain / sandlands / icelands temples have bare stone paths
    # approaching the shrine -- no specific surface category, the
    # Terrain.FLOOR alone carries the walkable semantics.
    return SurfaceType.NONE


def _build_temple_building(
    building_id: str, shape: RoomShape, base_rect: Rect,
    rng: random.Random,
) -> Building:
    # Single floor in v1 (M16 will redesign with vertical halls).
    floors, stair_links = build_floors_with_stairs(
        building_id=building_id,
        base_shape=shape,
        base_rect=base_rect,
        n_floors=1,
        descent=None,
        rng=rng,
        build_floor_fn=lambda idx, n, req: _build_temple_floor(
            building_id, idx, shape, base_rect, n, rng,
            required_walkable=req,
        ),
    )
    floors[0].interior_floor = "stone"
    _stamp_flagstone_floor(floors[0])
    building = Building(
        id=building_id,
        base_shape=shape,
        base_rect=base_rect,
        floors=floors,
        descent=None,
        wall_material="stone",
        interior_floor="stone",
        interior_wall_material=(
            ARCHETYPE_CONFIG["temple"].interior_wall_material
        ),
        roof_material="fishscale",
    )
    building.stair_links = stair_links
    return building


def _build_temple_floor(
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
        archetype="temple",
        tags=["temple"],
        required_walkable=required_walkable,
    )
    level.interior_floor = "stone"
    return level


def _drop_perimeter_walls(
    building: Building, rng: random.Random,
) -> None:
    """Pick 2-4 perimeter wall tiles and revert them to VOID.

    Skips tiles adjacent to a door candidate (no door exists yet
    when this runs, so every perimeter wall tile is eligible).
    """
    ground = building.ground
    footprint = building.base_shape.floor_tiles(building.base_rect)
    perimeter: list[tuple[int, int]] = []
    for (x, y) in footprint:
        for dx in range(-1, 2):
            for dy in range(-1, 2):
                nx, ny = x + dx, y + dy
                if (nx, ny) in footprint:
                    continue
                if not ground.in_bounds(nx, ny):
                    continue
                if ground.tile_at(nx, ny).terrain is Terrain.WALL:
                    perimeter.append((nx, ny))
    perimeter = sorted(set(perimeter))
    if not perimeter:
        return
    lo, hi = TEMPLE_MYSTERIOUS_DROP_RANGE
    drop_count = rng.randint(lo, min(hi, len(perimeter)))
    for (x, y) in rng.sample(perimeter, drop_count):
        ground.set_tile(x, y, Tile(terrain=Terrain.VOID))


def _place_entry_door(
    building: Building, rng: random.Random,
) -> tuple[int, int] | None:
    """Stamp a ``door_closed`` on a perimeter floor tile.

    Requires the adjacent non-floor tile to still be WALL -- if
    the mysterious-variant routine already dropped that wall back
    to VOID, the interior is already "exposed" and no door is
    needed on that side.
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


MYSTERIOUS_BIOMES: frozenset[Biome] = frozenset({
    Biome.SANDLANDS, Biome.ICELANDS,
})

# Bless is the only service a mysterious-temple hermit_priest
# offers -- heal and remove_curse still require the full-service
# priest at a mountain / forest temple (design §8).
HERMIT_PRIEST_SERVICES: tuple[str, ...] = ("bless",)


def _place_priest(building: Building, biome: Biome) -> None:
    ground = building.ground
    if not ground.rooms:
        return
    room = ground.rooms[0]
    footprint = building.base_shape.floor_tiles(building.base_rect)
    cx, cy = room.rect.center
    # Octagonal footprints clip the centre slightly; snap to the
    # closest footprint tile so the priest never lands on VOID.
    if (cx, cy) not in footprint:
        cx, cy = min(
            footprint,
            key=lambda t: (t[0] - cx) ** 2 + (t[1] - cy) ** 2,
        )

    if biome in MYSTERIOUS_BIOMES:
        ground.entities.append(EntityPlacement(
            entity_type="creature", entity_id="hermit_priest",
            x=cx, y=cy,
            extra={
                "temple_services": list(HERMIT_PRIEST_SERVICES),
                "shop_stock": [],
            },
        ))
        return

    ground.entities.append(EntityPlacement(
        entity_type="creature", entity_id="priest",
        x=cx, y=cy,
        extra={
            "temple_services": list(TEMPLE_SERVICES_DEFAULT),
            "shop_stock": list(TEMPLE_STOCK_DEFAULT),
        },
    ))


def _apply_mysterious_dressing(
    building: Building, biome: Biome,
) -> None:
    """Tag the ground-floor room with a biome-specific dressing
    tag so the frontend can paint a flavour tile and look up the
    per-biome lore string.

    Icelands temples carry a ``"cursed_altar"`` tag; sandlands
    temples carry ``"buried_relic"``. Mountain / forest temples
    never get a mysterious dressing tag.
    """
    ground = building.ground
    if not ground.rooms:
        return
    room = ground.rooms[0]
    if biome is Biome.ICELANDS:
        tag = "cursed_altar"
    elif biome is Biome.SANDLANDS:
        tag = "buried_relic"
    else:
        return
    if tag not in room.tags:
        room.tags = list(room.tags) + [tag]


def _build_temple_surface(
    surface_id: str, building: Building, biome: Biome,
) -> Level:
    surface = Level.create_empty(
        surface_id, surface_id, 0,
        TEMPLE_SURFACE_WIDTH, TEMPLE_SURFACE_HEIGHT,
    )
    surface.metadata.theme = "temple"
    surface.metadata.ambient = "temple"
    surface.metadata.prerevealed = True

    # Only the temple footprint blocks the outdoor surface --
    # no 1-tile buffer ring.
    footprint = building.base_shape.floor_tiles(building.base_rect)
    blocked: set[tuple[int, int]] = set(footprint)

    # Chebyshev-distance rings around the footprint, grown by
    # successive 3x3 dilations: a flagstone courtyard hugging the
    # shrine (distance 1..TEMPLE_PAVED_RING_WIDTH) and a planted
    # flower border exactly one ring beyond it.
    prev: set[tuple[int, int]] = set(footprint)
    paved_ring: set[tuple[int, int]] = set()

    def _dilate(tiles: set[tuple[int, int]]) -> set[tuple[int, int]]:
        grown = set(tiles)
        for (x, y) in tiles:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    grown.add((x + dx, y + dy))
        return grown

    for _ in range(TEMPLE_PAVED_RING_WIDTH):
        cur = _dilate(prev)
        paved_ring |= cur - prev
        prev = cur
    flower_ring = _dilate(prev) - prev

    default_surface = _default_surface_type(biome)
    # The outermost row / column on every side stays VOID — that's
    # the 1-tile margin contract per
    # ``design/level_surface_layout.md``.
    for y in range(1, surface.height - 1):
        for x in range(1, surface.width - 1):
            if (x, y) in blocked:
                continue
            if (x, y) in paved_ring:
                tile = Tile(
                    terrain=Terrain.FLOOR,
                    surface_type=SurfaceType.FLAGSTONE,
                )
            elif (x, y) in flower_ring:
                # GARDEN -> GRASS terrain so the theme grass tint
                # paints under the planted flower.
                tile = Tile(
                    terrain=Terrain.GRASS,
                    surface_type=SurfaceType.GARDEN,
                )
                tile.feature = "flower"
            elif default_surface is SurfaceType.GARDEN:
                tile = Tile(
                    terrain=Terrain.GRASS,
                    surface_type=SurfaceType.GARDEN,
                )
            else:
                tile = Tile(
                    terrain=Terrain.FLOOR,
                    surface_type=default_surface,
                )
            surface.set_tile(x, y, tile)
    return surface


def _scatter_temple_grass(
    surface: Level, rng: random.Random,
) -> None:
    """Sparsely dress the grass beyond the courtyard + flower
    border with a few wild trees / bushes / flowers.

    Only plain GARDEN grass with no feature is eligible — the
    flagstone courtyard (FLOOR/FLAGSTONE) and the planted flower
    ring (already ``feature="flower"``) are skipped, as is every
    non-forest biome (its outer ground is bare FLOOR, not grass).
    Low per-tile probabilities keep it a scattering, not a
    thicket, and one feature lands per tile at most.
    """
    for y in range(1, surface.height - 1):
        for x in range(1, surface.width - 1):
            tile = surface.tile_at(x, y)
            if tile.terrain is not Terrain.GRASS:
                continue
            if tile.surface_type is not SurfaceType.GARDEN:
                continue
            if tile.feature is not None:
                continue
            roll = rng.random()
            if roll < TEMPLE_GRASS_TREE_P:
                tile.feature = "tree"
            elif roll < TEMPLE_GRASS_TREE_P + TEMPLE_GRASS_BUSH_P:
                tile.feature = "bush"
            elif roll < (
                TEMPLE_GRASS_TREE_P
                + TEMPLE_GRASS_BUSH_P
                + TEMPLE_GRASS_FLOWER_P
            ):
                tile.feature = "flower"


def _stamp_flagstone_floor(level: Level) -> None:
    """Tag every interior FLOOR tile as ``SurfaceType.FLAGSTONE``.

    Temple ground floors render as quarried slate plates over the
    stone fill, reading as a sacred-space variant of the cobble
    pattern. Skips tiles that already carry a non-NONE surface_type
    so the pattern only paints on plain interior FLOOR tiles.
    """
    for x, y, tile in level.iter_world():
        if tile.terrain is not Terrain.FLOOR:
            continue
        if tile.surface_type is not SurfaceType.NONE:
            continue
        tile.surface_type = SurfaceType.FLAGSTONE
