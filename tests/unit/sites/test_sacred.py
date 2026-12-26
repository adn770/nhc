"""Sacred site assembler.

Single-monument centrepiece on a walled FIELD plaza with an
OPUS_ROMANO paved patch around the centrepiece tile (the
"sacred approach"). Covers the SHRINE / STANDING_STONE / CAIRN
minor features and the CRYSTALS / STONES / WONDER / PORTAL
major features under one shape; the tier parameter accommodates
both minor (SMALL) and major (MEDIUM) callers.
"""

from __future__ import annotations

import random

from nhc.dungeon.model import SurfaceType
from nhc.hexcrawl.model import HexFeatureType, MinorFeatureType
from nhc.sites._types import SiteTier
from nhc.sites._site import Site
from nhc.sites.sacred import assemble_sacred


def _feature_tiles(surface, tag: str) -> list[tuple[int, int]]:
    return [
        (x, y)
        for x, y, t in surface.iter_world() if t.feature == tag
    ]


class TestAssembleSacredBasics:
    def test_returns_a_site(self):
        site = assemble_sacred(
            "s1", random.Random(1),
            feature=MinorFeatureType.SHRINE,
            tier=SiteTier.MEDIUM,
        )
        assert isinstance(site, Site)
        assert site.kind == "sacred"

    def test_has_no_buildings(self):
        site = assemble_sacred(
            "s1", random.Random(1),
            feature=MinorFeatureType.SHRINE,
            tier=SiteTier.MEDIUM,
        )
        assert site.buildings == []

    def test_has_no_enclosure(self):
        site = assemble_sacred(
            "s1", random.Random(1),
            feature=MinorFeatureType.SHRINE,
            tier=SiteTier.MEDIUM,
        )
        assert site.enclosure is None


class TestSacredFeatureTags:
    def test_minor_shrine(self):
        site = assemble_sacred(
            "s", random.Random(1),
            feature=MinorFeatureType.SHRINE,
            tier=SiteTier.MEDIUM,
        )
        assert len(_feature_tiles(site.surface, "shrine")) == 1

    def test_minor_standing_stone(self):
        site = assemble_sacred(
            "s", random.Random(1),
            feature=MinorFeatureType.STANDING_STONE,
            tier=SiteTier.MEDIUM,
        )
        assert len(_feature_tiles(site.surface, "monolith")) == 1

    def test_minor_cairn(self):
        site = assemble_sacred(
            "s", random.Random(1),
            feature=MinorFeatureType.CAIRN,
            tier=SiteTier.MEDIUM,
        )
        assert len(_feature_tiles(site.surface, "cairn")) == 1

    def test_major_crystals(self):
        site = assemble_sacred(
            "s", random.Random(1),
            feature=HexFeatureType.CRYSTALS,
            tier=SiteTier.MEDIUM,
        )
        assert len(_feature_tiles(site.surface, "crystals")) == 1

    def test_major_stones_alias_monolith(self):
        site = assemble_sacred(
            "s", random.Random(1),
            feature=HexFeatureType.STONES,
            tier=SiteTier.MEDIUM,
        )
        assert len(_feature_tiles(site.surface, "monolith")) == 1

    def test_major_wonder(self):
        site = assemble_sacred(
            "s", random.Random(1),
            feature=HexFeatureType.WONDER,
            tier=SiteTier.MEDIUM,
        )
        assert len(_feature_tiles(site.surface, "wonder")) == 1

    def test_major_portal(self):
        site = assemble_sacred(
            "s", random.Random(1),
            feature=HexFeatureType.PORTAL,
            tier=SiteTier.MEDIUM,
        )
        assert len(_feature_tiles(site.surface, "portal")) == 1

    def test_unknown_feature_falls_back_to_shrine(self):
        site = assemble_sacred(
            "s", random.Random(1),
            feature=MinorFeatureType.WELL,
            tier=SiteTier.MEDIUM,
        )
        assert len(_feature_tiles(site.surface, "shrine")) == 1

    def test_feature_tile_is_walkable(self):
        site = assemble_sacred(
            "s", random.Random(1),
            feature=MinorFeatureType.SHRINE,
            tier=SiteTier.MEDIUM,
        )
        cx, cy = _feature_tiles(site.surface, "shrine")[0]
        tile = site.surface.tile_at(cx, cy)
        assert tile is not None
        assert tile.walkable


class TestSacredSurface:
    def test_surface_tagged_as_field(self):
        site = assemble_sacred(
            "s", random.Random(1),
            feature=MinorFeatureType.SHRINE,
            tier=SiteTier.MEDIUM,
        )
        field_tiles = sum(
            1 for t in site.surface.iter_tiles()
            if t.surface_type == SurfaceType.FIELD
        )
        assert field_tiles > 0


class TestSacredDeterminism:
    def test_same_seed_same_feature_tile(self):
        a = assemble_sacred(
            "s", random.Random(99),
            feature=MinorFeatureType.SHRINE,
            tier=SiteTier.MEDIUM,
        )
        b = assemble_sacred(
            "s", random.Random(99),
            feature=MinorFeatureType.SHRINE,
            tier=SiteTier.MEDIUM,
        )
        assert (
            _feature_tiles(a.surface, "shrine")
            == _feature_tiles(b.surface, "shrine")
        )


def test_some_shrines_are_paved_and_some_are_not():
    paved = []
    for seed in range(30):
        surface = assemble_sacred(
            f"s{seed}", random.Random(seed),
            feature=MinorFeatureType.SHRINE).surface
        heart = _feature_tiles(surface, "shrine")[0]
        stones = {(x, y) for x, y, t in surface.iter_world()
                  if t.surface_type is SurfaceType.OPUS_ROMANO}
        assert len(stones) <= 60
        assert not stones or heart in stones
        paved.append(len(stones))
    assert 0 in paved and len(set(paved)) >= 4


def _settings(feature) -> tuple[set[str], set[str]]:
    """What stands within ten squares of some, and the lie of their
    ground."""
    things, reliefs = set(), set()
    for seed in range(40):
        site = assemble_sacred(f"s{seed}", random.Random(seed),
                               feature=feature)
        x, y = site.heart
        things |= {d.thing for d in site.surface.decor
                   if max(abs(d.x - x), abs(d.y - y)) <= 10}
        reliefs |= {p.relief for p in site.surface.patches
                    if {(x, y), (x, y - 1)} & p.squares}
    return things, reliefs


def test_shrines_have_many_settings():
    things, reliefs = _settings(MinorFeatureType.SHRINE)
    assert {"stone-wall", "idol", "lotus-leaves", "pillar"} <= things
    assert {"crag", "knoll"} <= reliefs


def test_stones_stand_in_rounds_and_rows():
    counts = set()
    for seed in range(40):
        surface = assemble_sacred(
            f"s{seed}", random.Random(seed),
            feature=MinorFeatureType.STANDING_STONE).surface
        counts.add(sum(d.thing == "monolith" for d in surface.decor))
    assert min(counts) <= 8 and max(counts) >= 15


def test_cairns_are_on_heights_and_in_ships_of_stone():
    things, reliefs = _settings(MinorFeatureType.CAIRN)
    assert {"cairn", "boulder", "monolith", "banner"} <= things
    assert {"crag", "knoll"} <= reliefs
