"""Ruin site assembler (milestone 6).

Ruins are abandoned dungeon entrances: a single partial building
inside a broken fortification, no service NPCs, with a mandatory
3-floor descent declared on the building. See
``design/biome_features.md`` §6.
"""

from __future__ import annotations

import random

import pytest

from nhc.dungeon.model import SurfaceType, Terrain
from nhc.dungeon.settle import settle
from nhc.sites._moat import within
from nhc.sites.ruin import (
    RUIN_BUILDING_COUNT_RANGE,
    RUIN_DESCENT_FLOORS,
    RUIN_DESCENT_TEMPLATE,
    RUIN_ENCLOSURE_KIND,
    assemble_ruin,
)
from nhc.hexcrawl.model import Biome


# ---------------------------------------------------------------------------
# Structural invariants
# ---------------------------------------------------------------------------


class TestRuinStructure:
    def test_assemble_ruin_returns_site_with_ruin_kind(self) -> None:
        site = assemble_ruin(
            "r1", random.Random(0), biome=Biome.FOREST,
        )
        assert site.kind == "ruin"

    def test_assemble_ruin_has_one_building(self) -> None:
        lo, hi = RUIN_BUILDING_COUNT_RANGE
        for seed in range(8):
            site = assemble_ruin(
                f"r_{seed}", random.Random(seed), biome=Biome.FOREST,
            )
            assert lo <= len(site.buildings) <= hi

    def test_assemble_ruin_has_fortification_enclosure_with_broken_gate(
        self,
    ) -> None:
        site = assemble_ruin(
            "r2", random.Random(0), biome=Biome.FOREST,
        )
        assert site.enclosure is not None
        assert site.enclosure.kind == RUIN_ENCLOSURE_KIND
        # Broken gate: the ruin still exposes a gate on the
        # enclosure so the player has a natural landing point,
        # but it's conceptually "broken" (structural details
        # live on the surface rendering in v2).
        assert len(site.enclosure.gates) >= 1

    def test_assemble_ruin_has_partial_walls_on_perimeter(
        self,
    ) -> None:
        """Reuses the mysterious-temple trick: 2-4 perimeter wall
        tiles are swapped back to VOID so the building reads as
        half-collapsed."""
        site = assemble_ruin(
            "r3", random.Random(1), biome=Biome.FOREST,
        )
        b = site.buildings[0]
        ground = b.ground
        footprint = b.base_shape.floor_tiles(b.base_rect)
        perimeter: set[tuple[int, int]] = set()
        for (x, y) in footprint:
            for dx in range(-1, 2):
                for dy in range(-1, 2):
                    nx, ny = x + dx, y + dy
                    if (nx, ny) in footprint:
                        continue
                    if not ground.in_bounds(nx, ny):
                        continue
                    perimeter.add((nx, ny))
        void_count = sum(
            1 for (x, y) in perimeter
            if ground.tile_at(x, y).terrain is Terrain.VOID
        )
        assert 2 <= void_count <= 4


# ---------------------------------------------------------------------------
# Mandatory descent
# ---------------------------------------------------------------------------


class TestRuinDescent:
    def test_assemble_ruin_building_has_stairs_down_on_ground(
        self,
    ) -> None:
        site = assemble_ruin(
            "r4", random.Random(0), biome=Biome.FOREST,
        )
        b = site.buildings[0]
        ground = b.ground
        found = any(
            tile.feature == "stairs_down"
            for x, y, tile in ground.iter_world()
        )
        assert found

    def test_assemble_ruin_descent_is_mandatory_and_3_floors(
        self,
    ) -> None:
        site = assemble_ruin(
            "r5", random.Random(0), biome=Biome.FOREST,
        )
        b = site.buildings[0]
        assert b.descent is not None
        assert b.descent.depth == RUIN_DESCENT_FLOORS
        assert RUIN_DESCENT_FLOORS == 3

    def test_ruin_descent_template_is_procedural_ruin(self) -> None:
        site = assemble_ruin(
            "r6", random.Random(0), biome=Biome.FOREST,
        )
        b = site.buildings[0]
        assert b.descent is not None
        assert b.descent.template == RUIN_DESCENT_TEMPLATE
        assert RUIN_DESCENT_TEMPLATE == "procedural:ruin"


# ---------------------------------------------------------------------------
# Biome-specific surface flavour
# ---------------------------------------------------------------------------


_RUIN_BIOMES = [
    Biome.FOREST, Biome.DEADLANDS, Biome.MARSH,
    Biome.SANDLANDS, Biome.ICELANDS,
]


@pytest.mark.parametrize("biome", _RUIN_BIOMES)
def test_ruin_surface_has_biome_appropriate_floor_tiles(
    biome: Biome,
) -> None:
    """Every ruin biome must produce a walkable surface; the ring
    style (GARDEN for forest, FIELD for marsh, bare for the rest)
    is a flavour choice but the surface must have walkable floor
    tiles regardless."""
    site = assemble_ruin(
        f"r_{biome.value}", random.Random(0), biome=biome,
    )
    # Phase 3a routed GARDEN tiles to Terrain.GRASS for the theme
    # grass tint; both FLOOR and GRASS count as walkable surface.
    walkable = sum(
        1 for t in site.surface.iter_tiles()
        if t.terrain in (Terrain.FLOOR, Terrain.GRASS)
    )
    assert walkable > 0
    surface_types = {
        t.surface_type for t in site.surface.iter_tiles()
        if t.terrain in (Terrain.FLOOR, Terrain.GRASS)
    }
    if biome is Biome.FOREST:
        assert SurfaceType.GARDEN in surface_types
    elif biome is Biome.MARSH:
        assert SurfaceType.FIELD in surface_types


# ---------------------------------------------------------------------------
# Abandoned: no service NPCs
# ---------------------------------------------------------------------------


def test_ruin_has_no_service_npcs() -> None:
    """Ruins are abandoned -- no merchant, priest, or innkeeper."""
    site = assemble_ruin(
        "r_abandoned", random.Random(0), biome=Biome.FOREST,
    )
    service_ids = {"merchant", "priest", "innkeeper", "adventurer"}
    for b in site.buildings:
        for f in b.floors:
            for e in f.entities:
                assert e.entity_id not in service_ids, (
                    f"ruin {site.id} has {e.entity_id} "
                    f"(expected no service NPCs)"
                )
    for e in site.surface.entities:
        assert e.entity_id not in service_ids


# ── every ruin was something else ─────────────────────────────

def test_ruins_are_of_many_plans() -> None:
    sites = [assemble_ruin("r", random.Random(s)) for s in range(60)]
    assert len({s.buildings[0].base_shape.type_name for s in sites}) >= 6
    assert len({len(s.enclosure.polygon) for s in sites}) >= 4
    assert len({(s.surface.width, s.surface.height) for s in sites}) >= 6
    assert len({repr(s.buildings[0].base_rect) for s in sites}) >= 10


def test_the_wall_goes_round_the_building_and_the_way_in_is_free() -> None:
    for seed in range(60):
        site = assemble_ruin("r", random.Random(seed))
        wall = site.enclosure.polygon
        for at, b in zip(wall, wall[1:] + wall[:1]):
            assert (at[0] == b[0]) != (at[1] == b[1]), seed
        building = site.buildings[0]
        for x, y in building.base_shape.floor_tiles(building.base_rect):
            assert within(wall, x + .5, y + .5), seed
        for x, y in site.building_doors:
            assert within(wall, x + .5, y + .5), seed
        for e in site.surface.entities:
            assert within(wall, e.x + .5, e.y + .5), seed
        # From the gate to the door, on foot.
        settle(site.surface)
        (gx, gy, _), = site.enclosure.gates
        todo = [(gx + i, gy + j) for i in (-1, 0) for j in (-1, 0)
                if within(wall, gx + i + .5, gy + j + .5)]
        done = set()
        while todo:
            x, y = at = todo.pop()
            tile = site.surface.tile_at(x, y)
            if (at in done or tile is None or not tile.walkable
                    or not within(wall, x + .5, y + .5)):
                continue
            done.add(at)
            todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        assert set(site.building_doors) <= done, seed


def test_no_fallen_house_stands_on_the_graves_nor_in_the_garden() -> None:
    kept = {"grave-cross", "gravestone", "statue", "hedge", "fence"}
    seen = set()
    for seed in range(60):
        surface = assemble_ruin("r", random.Random(seed)).surface
        for d in surface.decor:
            if d.thing in kept:
                seen.add(d.thing)
                assert (surface.tile_at(d.x, d.y).surface_type
                        is not SurfaceType.FLAGSTONE), (seed, d)
    assert {"gravestone", "statue"} <= seen
