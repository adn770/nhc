"""What a flower is strewn with, and that all of it can be entered."""

from __future__ import annotations

import asyncio
import collections
import random

import pytest

from nhc.core.sub_hex_entry import resolve_sub_hex_entry
from nhc.entities.registry import EntityRegistry
from nhc.hexcrawl._flowers import (
    _MINOR_POOLS, _RIVERSIDE, _ROADSIDE, generate_flower,
    place_flower_features,
)
from nhc.hexcrawl.coords import HexCoord
from nhc.hexcrawl.model import (
    FLOWER_COORDS, Biome, EdgeSegment, HexCell, HexFeatureType,
    MinorFeatureType as Minor, SubHexCell,
)
from nhc.i18n import init, t

from tests.unit.hexcrawl.test_enter_wild import _enter, game  # noqa: F401

LANDS = [b for b in Biome if b is not Biome.WATER]
LAIRS = {Minor.LAIR, Minor.NEST, Minor.BURROW, Minor.ANIMAL_DEN}


def _flower(biome, seed, edges=()):
    cell = HexCell(coord=HexCoord(0, 0), biome=biome, edges=list(edges))
    return generate_flower(cell, {cell.coord: cell}, seed)


def _small(cells):
    return [c.minor_feature for c in cells.values()
            if c.minor_feature not in LAIRS | {Minor.NONE}]


def test_every_kind_turns_up_somewhere():
    placed = {Minor.NONE} | LAIRS
    for pools in (_MINOR_POOLS, _RIVERSIDE, _ROADSIDE):
        for pool in pools.values():
            placed |= set(pool)
    assert placed == set(Minor)


@pytest.mark.parametrize("biome", LANDS)
def test_every_land_has_plenty_of_kinds(biome):
    assert len(set(_MINOR_POOLS[biome])) >= 8


@pytest.mark.parametrize("biome", LANDS)
def test_a_flower_does_not_repeat_itself(biome):
    for seed in range(40):
        cells = {c: SubHexCell(coord=c, biome=biome) for c in FLOWER_COORDS}
        place_flower_features(
            cells, HexFeatureType.NONE, biome, random.Random(seed))
        most = collections.Counter(_small(cells))
        for kind, n in most.items():
            assert n <= _MINOR_POOLS[biome].count(kind), (seed, kind)


def test_a_patch_of_other_land_has_what_that_land_has():
    for seed in range(40):
        cells = {c: SubHexCell(coord=c, biome=Biome.FOREST if c.q > 0
                               else Biome.GREENLANDS) for c in FLOWER_COORDS}
        place_flower_features(cells, HexFeatureType.NONE, Biome.GREENLANDS,
                              random.Random(seed))
        for cell in cells.values():
            if cell.minor_feature not in LAIRS | {Minor.NONE}:
                assert cell.minor_feature in _MINOR_POOLS[cell.biome]


def test_mills_and_ferries_stand_on_the_river():
    river = EdgeSegment(type="river", entry_edge=0, exit_edge=3)
    seen = collections.Counter()
    for seed in range(60):
        for c in _flower(Biome.GREENLANDS, seed, [river]).cells.values():
            if c.minor_feature in _RIVERSIDE[Biome.GREENLANDS]:
                assert c.has_river
                seen[c.minor_feature] += 1
    assert set(seen) == set(_RIVERSIDE[Biome.GREENLANDS])
    assert 15 < sum(seen.values()) < 60, "often, but not always, and one"


def test_things_happen_by_the_road():
    road = EdgeSegment(type="path", entry_edge=1, exit_edge=4)
    along = 0
    for seed in range(60):
        cells = _flower(Biome.DRYLANDS, seed, [road]).cells.values()
        along += any(c.has_road and c.minor_feature in
                     _ROADSIDE[Biome.DRYLANDS] for c in cells)
    assert 12 < along < 50


@pytest.mark.parametrize("kind", [m for m in Minor if m is not Minor.NONE])
def test_every_kind_is_a_place_with_a_name(kind):
    cell = SubHexCell(coord=HexCoord(0, 0), biome=Biome.HILLS)
    cell.minor_feature = kind
    assert resolve_sub_hex_entry(cell)[1] != "wild"
    names = set()
    for lang in ("en", "ca", "es"):
        init(lang)
        for key in (f"hex.minor.{kind.value}", f"leave_site.exit_{kind.value}"):
            assert t(key) != key, (lang, key)
        names.add(t(f"leave_site.exit_{kind.value}"))
    init("en")
    assert len(names) == 3


def test_the_new_places_can_be_walked(game):  # noqa: F811
    from nhc.sites.landmarks import LANDMARKS

    EntityRegistry.discover_all()
    macro = game.hex_player_position
    cells = game.hex_world.get_cell(macro).flower.cells
    free = [c for c, sc in cells.items()
            if sc.major_feature is HexFeatureType.NONE]
    for i, kind in enumerate(LANDMARKS):
        sub = free[i % len(free)]
        great = isinstance(kind, HexFeatureType)
        cells[sub].minor_feature = Minor.NONE if great else kind
        cells[sub].major_feature = (
            kind if great else HexFeatureType.NONE)
        game._site_cache_manager = None
        game._site_cache.clear()
        game._floor_cache.clear()
        assert _enter(game, macro, sub) == "entered", kind
        assert game._active_site.kind == "landmark"
        assert game._leave_site_narration_key() == (
            f"leave_site.exit_{kind.value}")
        game._exit_to_overland_sync()
    assert asyncio.iscoroutinefunction(game.enter_site)
