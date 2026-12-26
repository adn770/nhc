"""Ruin site assembler.

See ``design/biome_features.md`` §6. A ruin is an abandoned
dungeon entrance: a single partial stone building inside a
broken fortification, no service NPCs, with a mandatory 3-floor
descent attached to the building. The surface is populated with
hostile creatures by the standard ``populate_level`` pipeline so
the player has something to fight on arrival.

All ruin geometry lives as module-level constants
(``RUIN_BUILDING_COUNT_RANGE`` etc.) so tuning is a one-line
edit. Surface ring style differs per biome; every other knob is
shared across the five ruin biomes.

Descent wiring (actually letting the player enter the building
and descend) lands in milestone 7 alongside N-floor descent
support in ``_enter_building_descent``.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from nhc.dungeon.building import Building
from nhc.dungeon.generators._stairs import (
    build_floors_with_stairs,
)
from nhc.dungeon.interior._floor import build_building_floor
from nhc.dungeon.interior.registry import ARCHETYPE_CONFIG
from nhc.dungeon.model import (
    CircleShape, CrossShape, Decor, GroundPatch, Level, LShape,
    OctagonShape, Rect, RectShape, RoomShape, SurfaceType, Terrain, Tile,
)
from nhc.dungeon.model import EntityPlacement
from nhc.dungeon.placing import covered
from nhc.dungeon.populator import (
    CREATURE_POOLS, ENCOUNTER_GROUPS, FACTION_POOLS,
)
from nhc.sites._site import (
    Enclosure, Site, is_clipped_corner_tile, outside_neighbour,
    paint_surface_doors, stamp_building_door,
)
from nhc.sites._fallen import leave_footings
from nhc.sites._moat import surround, within
from nhc.sites._parterres import quarters
from nhc.sites._plots import (
    Plot, burials, corners, lay_plots, squares, strew,
)
from nhc.sites._scenery import breach, scatter_rubble
from nhc.sites._tenants import signs_of
from nhc.sites._types import SiteTier
from nhc.hexcrawl.model import Biome, DungeonRef


# ── Ruin tunable constants ───────────────────────────────────

RUIN_BUILDING_COUNT_RANGE = (1, 1)     # single partial building
                                       # in v1; bump later without
                                       # logic change.
RUIN_ENCLOSURE_KIND = "fortification"  # stone reads as ancient;
                                       # future: dict[biome, kind]
                                       # for biome-specific styles.
RUIN_DESCENT_FLOORS = 3
RUIN_DESCENT_TEMPLATE = "procedural:ruin"

RUIN_GATE_LENGTH_TILES = 2
RUIN_MOAT_PROBABILITY = 0.2
RUIN_PARTIAL_WALL_DROP_RANGE = (2, 4)

# Squares of country beyond the wall, on every side, and within the
# 1-tile VOID margin of ``design/level_surface_layout.md``.
RUIN_COUNTRY = 5
RUIN_WALL_ORIGIN = 1 + RUIN_COUNTRY
# Between the wall and what still stands.
RUIN_ENCLOSURE_PADDING = 3


@dataclass(frozen=True)
class RuinPlan:
    """What a ruin was: the building that stands, the size of its walls,
    how many of their corners are cut out, and what lies about."""

    shape: str
    size: tuple[int, int]
    yard: tuple[int, int]
    cut: int = 0
    plots: tuple[Plot, ...] = ()


def _dry_basin(surface: Level, r: Rect, rng: random.Random) -> None:
    """A garden pool with no water left in it."""
    surface.patches.append(GroundPatch("dirt", squares(r) - set(corners(r))))
    surface.decor.append(Decor(
        "statue", r.x + r.width // 2, r.y + r.height // 2,
        turn=rng.uniform(-30, 30)))
    strew(surface, r, rng, (("rubble", 0.9), ("fern", 0.8), ("urn", 0.6),
                            ("bones", 0.4)))


def _overgrown(surface: Level, r: Rect, rng: random.Random) -> None:
    quarters(surface, r, rng.choice(("urn", "statue", "washbasin")))


RUIN_PLANS: dict[str, RuinPlan] = {
    # A manor with its outbuildings, as many ruins are.
    "hall": RuinPlan("rect", (7, 6), (28, 21)),
    "tower": RuinPlan("circle", (9, 9), (27, 24), cut=2),
    "abbey": RuinPlan("cross", (12, 12), (27, 23), cut=1,
                      plots=((burials, (7, 5)),)),
    "villa": RuinPlan("l", (10, 9), (28, 19), plots=(
        (_dry_basin, (6, 4)), (_overgrown, (7, 7)))),
    "fort": RuinPlan("octagon", (9, 9), (27, 26), cut=4),
    "long-house": RuinPlan("rect", (12, 6), (30, 21), cut=1),
}


def _shape_of(plan: RuinPlan, rng: random.Random) -> RoomShape:
    if plan.shape == "l":
        return LShape(rng.choice(LShape._VALID_CORNERS), winged=True)
    return {"circle": CircleShape(), "octagon": OctagonShape(),
            "cross": CrossShape()}.get(plan.shape, RectShape())


def assemble_ruin(
    site_id: str, rng: random.Random,
    biome: Biome | None = None,
    *, tier: SiteTier = SiteTier.TINY, faction: str | None = None,
) -> Site:
    """Assemble a ruin site.

    ``faction`` is who holds it: who is met in the yard, and what they
    keep there.

    ``tier`` is accepted for the unified ``Game.enter_site``
    dispatcher API (M6b). Today only ``TINY`` is supported.

    ``biome`` controls only the surface ring flavour:

    - :attr:`Biome.FOREST` gets a GARDEN ring (ivy / moss).
    - :attr:`Biome.MARSH` gets a FIELD ring (waterlogged ground).
    - :attr:`Biome.DEADLANDS` / :attr:`Biome.SANDLANDS` /
      :attr:`Biome.ICELANDS` use bare FLOOR.

    Every biome uses the same layout recipe, enclosure kind,
    descent depth, and faction pool (v1). Only the surface ring
    differs.
    """
    if tier is not SiteTier.TINY:
        raise ValueError(
            f"ruin only supports SiteTier.TINY; got {tier!r}",
        )
    if biome is None:
        biome = Biome.FOREST

    plan = RUIN_PLANS[rng.choice(list(RUIN_PLANS))]
    (w, h), (wide, high) = plan.size, plan.yard
    if rng.random() < 0.5:
        w, h, wide, high = h, w, high, wide
    yard = Rect(RUIN_WALL_ORIGIN, RUIN_WALL_ORIGIN, wide, high)
    # Up against one of its corners, so there is room for the rest.
    base_rect = Rect(
        rng.choice((yard.x + RUIN_ENCLOSURE_PADDING,
                    yard.x2 - RUIN_ENCLOSURE_PADDING - w)),
        rng.choice((yard.y + RUIN_ENCLOSURE_PADDING,
                    yard.y2 - RUIN_ENCLOSURE_PADDING - h)),
        w, h)
    shape = _shape_of(plan, rng)
    building = _build_ruin_building(
        f"{site_id}_ruin_b0", shape, base_rect, rng,
    )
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

    buildings = [building]
    enclosure = _build_broken_fortification(yard, base_rect, plan.cut, rng)
    surface = _build_ruin_surface(
        f"{site_id}_surface", buildings, enclosure, biome,
    )

    site = Site(
        id=site_id,
        kind="ruin",
        buildings=buildings,
        surface=surface,
        enclosure=enclosure,
    )
    site.building_doors.update(door_map)
    paint_surface_doors(site, _default_surface_type(biome))

    # Populate the surface with hostile creatures. v1 relies on
    # the standard populator (Caves-of-Chaos humanoid pool);
    # design/biome_features.md §8 plans v2 biome-specific faction
    # pools.
    surface.metadata.faction = faction
    # The camp of whoever holds it before all else, or there is no room.
    gates = {(gx + i, gy + j) for gx, gy, _ in enclosure.gates
             for i in range(-3, 4) for j in range(-3, 5)}
    laid = lay_plots(
        site, signs_of(faction), 1, random.Random(f"{site_id}:tenants"),
        within=enclosure.polygon, keep_off=gates)
    _populate_ruin_surface(surface, rng, enclosure)
    building.roofless = True
    breach(enclosure, site_id)
    scatter_rubble(surface, site_id, building)
    laid |= lay_plots(
        site, plan.plots, len(plan.plots),
        random.Random(f"{site_id}:plots"), within=enclosure.polygon,
        keep_off=gates | laid)
    leave_footings(site, keep_off=laid)
    surround(site, biome, moat=RUIN_MOAT_PROBABILITY)
    return site


def _default_surface_type(biome: Biome) -> SurfaceType:
    if biome is Biome.FOREST:
        return SurfaceType.GARDEN
    if biome is Biome.MARSH:
        return SurfaceType.FIELD
    return SurfaceType.NONE


def _build_ruin_building(
    building_id: str, shape: RoomShape, base_rect: Rect,
    rng: random.Random,
) -> Building:
    """Single-floor stone building with a mandatory descent.

    The descent's :class:`DungeonRef` points every floor at the
    ``procedural:ruin`` template; milestone 7 generalises
    ``_enter_building_descent`` so all three floors are reachable.
    """
    descent = DungeonRef(
        template=RUIN_DESCENT_TEMPLATE,
        depth=RUIN_DESCENT_FLOORS,
    )
    floors, stair_links = build_floors_with_stairs(
        building_id=building_id,
        base_shape=shape,
        base_rect=base_rect,
        n_floors=1,
        descent=descent,
        rng=rng,
        build_floor_fn=lambda idx, n, req: _build_ruin_floor(
            building_id, idx, shape, base_rect, n, rng,
            required_walkable=req,
        ),
    )
    floors[0].interior_floor = "stone"
    building = Building(
        id=building_id,
        base_shape=shape,
        base_rect=base_rect,
        floors=floors,
        descent=descent,
        wall_material="stone",
        interior_floor="stone",
        interior_wall_material=(
            ARCHETYPE_CONFIG["ruin"].interior_wall_material
        ),
    )
    building.stair_links = stair_links
    return building


def _build_ruin_floor(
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
        archetype="ruin",
        tags=["ruin_interior"],
        required_walkable=required_walkable,
    )
    level.interior_floor = "stone"
    return level


def _drop_perimeter_walls(
    building: Building, rng: random.Random,
) -> None:
    """Revert 2-4 perimeter wall tiles to VOID.

    Matches the mysterious-temple recipe so "partial walls" reads
    consistently across the two assemblers. Must run before
    ``_place_entry_door`` so the door never lands on a tile that
    is about to be dropped.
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
    lo, hi = RUIN_PARTIAL_WALL_DROP_RANGE
    drop_count = rng.randint(lo, min(hi, len(perimeter)))
    for (x, y) in rng.sample(perimeter, drop_count):
        ground.set_tile(x, y, Tile(terrain=Terrain.VOID))


def _place_entry_door(
    building: Building, rng: random.Random,
    blocked: set[tuple[int, int]] | None = None,
) -> tuple[int, int] | None:
    """Pick a perimeter tile to stamp as the entry door.

    ``blocked`` is the combined footprints of every other
    building in the site; reject candidates whose outside-
    neighbour would fall inside another building's wall. Ruin
    sites carry a single building today but the helper is
    future-proofed for multi-building layouts.
    """
    blocked = blocked or set()
    ground = building.ground
    candidates: list[tuple[int, int]] = []
    for (px, py) in building.shared_perimeter():
        tile = ground.tile_at(px, py)
        if tile.feature is not None:
            continue
        has_wall = False
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nx, ny = px + dx, py + dy
            if not ground.in_bounds(nx, ny):
                continue
            if ground.tile_at(nx, ny).terrain is Terrain.WALL:
                has_wall = True
                break
        if not has_wall:
            continue
        nb = outside_neighbour(building, px, py)
        if (nb is None or nb in blocked
                or is_clipped_corner_tile(building, px, py)):
            continue
        candidates.append((px, py))
    if not candidates:
        return None
    dx, dy = rng.choice(sorted(candidates))
    stamp_building_door(building, dx, dy)
    return (dx, dy)


def _build_broken_fortification(
    yard: Rect, building: Rect, cut: int, rng: random.Random,
) -> Enclosure:
    """The wall about the ``yard`` with a single gate, and ``cut`` of its
    corners left out where they are clear of the ``building``."""
    x0, y0, x1, y1 = yard.x, yard.y, yard.x2, yard.y2
    near = RUIN_ENCLOSURE_PADDING - 1
    polygon: list[tuple[int, int]] = []
    out = set(rng.sample(range(4), cut))
    for n, (x, y, dx, dy) in enumerate((
            (x0, y0, 1, 1), (x1, y0, -1, 1),
            (x1, y1, -1, -1), (x0, y1, 1, -1))):
        # (Three at least: a bite of the wall and not a crack.)
        across, down = rng.randint(3, 6), rng.randint(3, 5)
        inner = (x + dx * across, y + dy * down)
        bite = Rect(min(x, inner[0]), min(y, inner[1]), across, down)
        if n not in out or _touch(bite, building, near):
            polygon.append((x, y))
            continue
        way_in, way_out = (x, inner[1]), (inner[0], y)
        if n % 2:
            way_in, way_out = way_out, way_in
        polygon += [way_in, inner, way_out]
    # The gate is in one of its four long sides.
    long = [(a, b) for a, b in zip(polygon, polygon[1:] + polygon[:1])
            if abs(a[0] - b[0]) + abs(a[1] - b[1]) >= 8]
    a, b = rng.choice(long)
    gate = ((a[0] + b[0]) // 2, (a[1] + b[1]) // 2, RUIN_GATE_LENGTH_TILES)
    return Enclosure(
        kind=RUIN_ENCLOSURE_KIND, polygon=polygon, gates=[gate])


def _touch(a: Rect, b: Rect, by: int) -> bool:
    """Whether two rectangles are within ``by`` squares of each other."""
    return (a.x < b.x2 + by and b.x < a.x2 + by
            and a.y < b.y2 + by and b.y < a.y2 + by)


def _build_ruin_surface(
    surface_id: str, buildings: list[Building],
    enclosure: Enclosure, biome: Biome,
) -> Level:
    surface = Level.create_empty(
        surface_id, surface_id, 0,
        max(x for x, _ in enclosure.polygon) + RUIN_WALL_ORIGIN,
        max(y for _, y in enclosure.polygon) + RUIN_WALL_ORIGIN,
    )
    surface.metadata.theme = "ruin"
    surface.metadata.ambient = "ruin"
    surface.metadata.prerevealed = True

    # Only building footprints block the courtyard surface -- no
    # 1-tile buffer ring. The SVG wall mask handles the visual
    # separation.
    blocked: set[tuple[int, int]] = set()
    for b in buildings:
        blocked |= b.base_shape.floor_tiles(b.base_rect)

    xs = [p[0] for p in enclosure.polygon]
    ys = [p[1] for p in enclosure.polygon]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    default_surface = _default_surface_type(biome)
    # GARDEN / FIELD courtyard tiles render as GRASS terrain so
    # the theme grass tint + blade strokes paint the base look;
    # the surface_type tag layers a hoe-row (GARDEN) or scattered-
    # stone (FIELD) overlay on top (Phase 3a + 3b).
    base_terrain = (
        Terrain.GRASS
        if default_surface in (SurfaceType.GARDEN, SurfaceType.FIELD)
        else Terrain.FLOOR
    )
    for y in range(max(0, min_y), min(surface.height, max_y)):
        for x in range(max(0, min_x), min(surface.width, max_x)):
            if (x, y) in blocked:
                continue
            tile = Tile(
                terrain=base_terrain,
                surface_type=default_surface,
            )
            surface.set_tile(x, y, tile)

    return surface


def _populate_ruin_surface(
    surface: Level, rng: random.Random,
    enclosure: Enclosure | None = None,
) -> None:
    """Place hostile creatures on the ruin surface.

    Ruins are abandoned, so the full ``populate_level`` pass is
    too generous -- it places a recruitable adventurer on
    depth <= 1 which breaks the "no service NPCs" invariant. We
    reuse the populator's depth-1 creature pool and encounter
    size rules but skip the adventurer, item bury, and trap
    passes. When ``surface.metadata.faction`` is set (biome-
    features v2 wires this via
    :func:`place_features._place_ruins`), the faction's
    :data:`FACTION_POOLS` entry drives the creature roll instead
    of the shared depth-1 pool.
    """
    faction = (
        surface.metadata.faction if surface.metadata else None
    )
    if faction and faction in FACTION_POOLS:
        c_pool = FACTION_POOLS[faction]
    else:
        c_pool = CREATURE_POOLS[1]
    c_ids, c_weights = zip(*c_pool)
    encounter_count = 2 + rng.randint(0, 2)

    # (All that the wall leaves out is taken.)
    occupied = {(x, y) for x, y, _ in surface.iter_world()
                if enclosure is not None
                and not within(enclosure.polygon, x + .5, y + .5)}
    occupied |= {s for d in surface.decor for s in covered(d)}
    placed = 0
    max_attempts = encounter_count * 3
    while placed < encounter_count and max_attempts > 0:
        max_attempts -= 1
        _, gmin, gmax = rng.choice(ENCOUNTER_GROUPS)
        size = min(
            rng.randint(gmin, gmax), encounter_count - placed,
        )
        creature_id = rng.choices(
            list(c_ids), weights=list(c_weights), k=1,
        )[0]
        for _ in range(size):
            pos = _pick_surface_tile(surface, occupied, rng)
            if pos is None:
                break
            surface.entities.append(EntityPlacement(
                entity_type="creature", entity_id=creature_id,
                x=pos[0], y=pos[1],
            ))
            occupied.add(pos)
            placed += 1


def _pick_surface_tile(
    surface: Level, occupied: set[tuple[int, int]], rng: random.Random,
) -> tuple[int, int] | None:
    candidates = [
        (x, y) for x, y, tile in surface.iter_world()
        if tile.terrain in (Terrain.FLOOR, Terrain.GRASS)
        and tile.feature is None and (x, y) not in occupied]
    if not candidates:
        return None
    return rng.choice(candidates)
