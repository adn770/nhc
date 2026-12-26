"""Volcanoes, craters and what lies about them."""

from __future__ import annotations

import random

import pytest

from nhc.core.sub_hex_entry import resolve_sub_hex_entry
from nhc.dungeon.model import Terrain
from nhc.hexcrawl._features import _place_upheavals
from nhc.hexcrawl._flowers import place_flower_features
from nhc.hexcrawl.coords import HexCoord
from nhc.hexcrawl.model import (
    FLOWER_COORDS, Biome, HexCell, HexFeatureType as Major,
    MinorFeatureType as Minor, SubHexCell,
)
from nhc.sites._types import SiteTier
from nhc.sites.landmarks import assemble_landmark

HOT = (Major.VOLCANO, Minor.LAVA_FIELD)
GREAT = (Major.VOLCANO, Major.CRATER)


def _site(feature, seed, biome=Biome.MOUNTAIN, **how):
    return assemble_landmark(f"v{seed}", random.Random(seed), feature=feature,
                             biome=biome, tier=SiteTier.MEDIUM, **how)


def _lava(level) -> set:
    return {(x, y) for x, y, t in level.iter_world()
            if t.terrain is Terrain.LAVA}


@pytest.mark.parametrize("feature", HOT)
@pytest.mark.parametrize("water", ["", "river"])
def test_there_is_lava_with_a_shore_of_its_own(feature, water):
    from shapely.geometry import Point
    for seed in range(12):
        level = _site(feature, seed, water=water).surface
        hot = _lava(level)
        assert len(hot) >= 8, seed
        pools = [p for p in level.pools if p.kind == "lava"]
        for x, y in hot:
            assert any(p.polygon.contains(Point(x + 0.5, y + 0.5))
                       for p in pools), seed
        assert not any((d.x, d.y) in hot for d in level.decor), seed


@pytest.mark.parametrize("feature", [
    Major.VOLCANO, Major.CRATER, Minor.CINDER_CONE, Minor.CRATER_LAKE])
def test_the_heart_is_down_in_a_crater(feature):
    for seed in range(12):
        site = _site(feature, seed)
        reliefs = {p.relief for p in site.surface.patches
                   if site.heart in p.squares}
        assert {"knoll", "crater"} <= reliefs, seed


def test_not_all_volcanoes_run_over():
    sizes = {len(_site(Major.VOLCANO, n).surface.pools) and len(
        _lava(_site(Major.VOLCANO, n).surface)) > 45 for n in range(16)}
    assert sizes == {True, False}


def test_a_lake_fills_its_crater():
    for seed in range(12):
        level = _site(Minor.CRATER_LAKE, seed, Biome.HILLS).surface
        bowl = next(p.squares for p in level.patches if p.relief == "crater")
        wet = {(x, y) for x, y, t in level.iter_world()
               if t.terrain is Terrain.WATER}
        assert len(wet & bowl) > 25, seed


@pytest.mark.parametrize("feature", GREAT)
def test_one_can_go_into_what_the_map_marks(feature):
    cell = SubHexCell(coord=HexCoord(0, 0), biome=Biome.MOUNTAIN,
                      major_feature=feature)
    assert resolve_sub_hex_entry(cell) == (
        "site", "landmark", SiteTier.MEDIUM)


def test_a_world_has_both_and_nothing_else_moves_for_them():
    lands = {b: [HexCoord(n, m) for m in range(6)]
             for n, b in enumerate(Biome)}
    cells = {c: HexCell(coord=c, biome=b)
             for b, some in lands.items() for c in some}
    taken = {lands[Biome.MOUNTAIN][0]}
    rng = random.Random(4)
    before = rng.getstate()
    _place_upheavals(cells, lands, taken, rng)
    assert rng.getstate() == before
    for kind in GREAT:
        there = [c for c in cells.values() if c.feature is kind]
        assert 1 <= len(there) <= 2
        assert all(c.coord in taken for c in there)
    assert cells[lands[Biome.MOUNTAIN][0]].feature is Major.NONE


def test_fire_shows_all_about_a_volcano():
    fire = {Minor.LAVA_FIELD, Minor.CINDER_CONE, Minor.FUMAROLES}
    for seed in range(10):
        cells = {c: SubHexCell(coord=c, biome=Biome.MOUNTAIN)
                 for c in FLOWER_COORDS}
        place_flower_features(cells, Major.VOLCANO, Biome.MOUNTAIN,
                              random.Random(seed))
        assert fire <= {c.minor_feature for c in cells.values()}
