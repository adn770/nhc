"""Campsite site assembler — inhabited-settlement family.

Replaces the CAMPSITE branch of the retired
``generate_inhabited_settlement_site`` (M4f of sites-unification).
The campsite is a walled FIELD clearing with a single ``campfire``
centrepiece -- no interior walls, no scatter, sit-under-the-sky
shape.
"""

from __future__ import annotations

import random

from nhc.dungeon.model import SurfaceType, Terrain
from nhc.hexcrawl.model import Biome, MinorFeatureType
from nhc.sites._types import SiteTier
from nhc.sites._site import Site
from nhc.sites.campsite import assemble_campsite


def _feature_tiles(surface, tag: str) -> list[tuple[int, int]]:
    return [
        (x, y)
        for x, y, t in surface.iter_world() if t.feature == tag
    ]


class TestAssembleCampsiteBasics:
    def test_returns_a_site(self):
        site = assemble_campsite(
            "c1", random.Random(1),
            feature=MinorFeatureType.CAMPSITE,
            tier=SiteTier.MEDIUM,
        )
        assert isinstance(site, Site)
        assert site.kind == "campsite"

    def test_has_no_buildings(self):
        site = assemble_campsite(
            "c1", random.Random(1),
            feature=MinorFeatureType.CAMPSITE,
            tier=SiteTier.MEDIUM,
        )
        assert site.buildings == []

    def test_has_no_enclosure(self):
        site = assemble_campsite(
            "c1", random.Random(1),
            feature=MinorFeatureType.CAMPSITE,
            tier=SiteTier.MEDIUM,
        )
        assert site.enclosure is None


class TestCampsiteFeatureTile:
    def test_stamps_one_campfire_tile(self):
        site = assemble_campsite(
            "c1", random.Random(1),
            feature=MinorFeatureType.CAMPSITE,
            tier=SiteTier.MEDIUM,
        )
        fires = _feature_tiles(site.surface, "campfire")
        assert len(fires) == 1

    def test_feature_tile_is_walkable(self):
        site = assemble_campsite(
            "c1", random.Random(2),
            feature=MinorFeatureType.CAMPSITE,
            tier=SiteTier.MEDIUM,
        )
        fx, fy = _feature_tiles(site.surface, "campfire")[0]
        tile = site.surface.tile_at(fx, fy)
        assert tile is not None
        assert tile.walkable


class TestCampsiteSurface:
    def test_surface_tagged_as_field(self):
        site = assemble_campsite(
            "c1", random.Random(1),
            feature=MinorFeatureType.CAMPSITE,
            tier=SiteTier.MEDIUM,
        )
        field_tiles = sum(
            1 for t in site.surface.iter_tiles()
            if t.surface_type == SurfaceType.FIELD
        )
        assert field_tiles > 0

    def test_no_interior_walls(self):
        """A campsite is open ground -- no interior walls."""
        site = assemble_campsite(
            "c1", random.Random(1),
            feature=MinorFeatureType.CAMPSITE,
            tier=SiteTier.MEDIUM,
        )
        surface = site.surface
        w, h = surface.width, surface.height
        for y in range(1, h - 1):
            for x in range(1, w - 1):
                tile = surface.tile_at(x, y)
                assert tile is not None
                assert tile.terrain != Terrain.WALL


class TestCampsiteDeterminism:
    def test_same_seed_same_feature_tile(self):
        a = assemble_campsite(
            "c", random.Random(99),
            feature=MinorFeatureType.CAMPSITE,
            tier=SiteTier.MEDIUM,
        )
        b = assemble_campsite(
            "c", random.Random(99),
            feature=MinorFeatureType.CAMPSITE,
            tier=SiteTier.MEDIUM,
        )
        assert (
            _feature_tiles(a.surface, "campfire")
            == _feature_tiles(b.surface, "campfire")
        )


def _things(biome: Biome, water: str = "") -> set[str]:
    out: set[str] = set()
    for seed in range(30):
        site = assemble_campsite(f"c{seed}", random.Random(seed),
                                 biome=biome, water=water)
        x, y = site.heart
        out |= {d.thing for d in site.surface.decor
                if max(abs(d.x - x), abs(d.y - y)) <= 11}
    return out


def test_all_sorts_of_people_camp():
    assert {"tent", "covered-wagon", "stakes", "fence", "sheep",
            "tanning-frame"} <= _things(Biome.GREENLANDS)


def test_a_camp_goes_with_its_land():
    assert "igloo" in _things(Biome.ICELANDS)
    dry = _things(Biome.SANDLANDS)
    assert "camel" in dry and "igloo" not in dry
    assert "fish-rack" in _things(Biome.GREENLANDS, "lake")
