"""The small marked sites, each in its own piece of country."""

from __future__ import annotations

import random

import pytest

from nhc.core.actions._nature import DENIZENS, den_dwellers
from nhc.dungeon.model import Terrain
from nhc.dungeon.settle import settle
from nhc.entities.registry import EntityRegistry
from nhc.hexcrawl.model import (
    Biome, HexFeatureType as Major, MinorFeatureType as Minor,
)
from nhc.rendering.things import THINGS
from nhc.sites._types import SiteTier
from nhc.sites.campsite import assemble_campsite
from nhc.sites.clearing import assemble_clearing
from nhc.sites.den import assemble_den
from nhc.sites.graveyard import assemble_graveyard
from nhc.sites.orchard import assemble_orchard
from nhc.sites.sacred import assemble_sacred
from nhc.sites.wayside import assemble_wayside

LANDS = [b for b in Biome if b is not Biome.WATER]
KINDS = [
    (assemble_campsite, Minor.CAMPSITE, "campfire"),
    (assemble_orchard, Minor.ORCHARD, "tree"),
    (assemble_graveyard, Major.GRAVEYARD, "tomb_entrance"),
    (assemble_den, Minor.LAIR, "den_mouth"),
    (assemble_den, Minor.NEST, "den_mouth"),
    (assemble_clearing, Minor.MUSHROOM_RING, "mushrooms"),
    (assemble_clearing, Minor.HERB_PATCH, "herbs"),
    (assemble_clearing, Minor.HOLLOW_LOG, "hollow_log"),
    (assemble_clearing, Minor.BONE_PILE, "bones"),
    (assemble_sacred, Minor.SHRINE, "shrine"),
    (assemble_sacred, Minor.CAIRN, "cairn"),
    (assemble_sacred, Major.STONES, "monolith"),
    (assemble_sacred, Major.CRYSTALS, "crystals"),
    (assemble_sacred, Major.WONDER, "wonder"),
    (assemble_sacred, Major.PORTAL, "portal"),
    (assemble_wayside, Minor.WELL, "well"),
    (assemble_wayside, Minor.SIGNPOST, "signpost"),
    (assemble_wayside, Major.NONE, "landmark"),
]
every_kind = pytest.mark.parametrize(
    "assemble,feature,tag", KINDS, ids=[k[1].value + "_" + k[2]
                                        for k in KINDS])


def _reached(level, start) -> set:
    seen, todo = {start}, [start]
    while todo:
        x, y = todo.pop()
        for at in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            tile = level.tile_at(*at)
            if at not in seen and tile is not None and tile.walkable:
                seen.add(at)
                todo.append(at)
    return seen


@every_kind
@pytest.mark.parametrize("water", ["", "river", "lake"])
def test_one_can_get_to_the_heart_of_it(assemble, feature, tag, water):
    for seed, biome in enumerate(LANDS):
        for tier in (SiteTier.TINY, SiteTier.SMALL):
            site = assemble(
                f"p{seed}", random.Random(seed), feature=feature,
                biome=biome, tier=tier, water=water, road=seed % 2 == 0)
            level = site.surface
            assert level.tile_at(*site.heart).feature == tag
            assert level.tile_at(*site.heart).terrain is not Terrain.WATER
            settle(level)
            entry = (level.width // 2, level.height - 2)
            assert level.tile_at(*entry).walkable
            near = {(site.heart[0] + i, site.heart[1] + j)
                    for i in (-1, 0, 1) for j in (-1, 0, 1)}
            assert near & _reached(level, entry), (seed, tier, water)
            for d in level.decor:
                assert d.thing in THINGS and level.in_bounds(d.x, d.y)


@every_kind
def test_no_two_are_alike(assemble, feature, tag):
    looks, sizes = set(), set()
    for seed in range(10):
        site = assemble(f"p{seed}", random.Random(seed), feature=feature,
                        biome=Biome.HILLS)
        s = site.surface
        sizes.add((s.width, s.height))
        looks.add(tuple((d.thing, d.x, d.y) for d in s.decor))
    assert len(looks) == 10 and len(sizes) >= 7


@every_kind
def test_nothing_walls_it_in(assemble, feature, tag):
    level = assemble("p", random.Random(1), feature=feature,
                     biome=Biome.FOREST).surface
    assert not any(t.terrain is Terrain.WALL for t in level.iter_tiles())


@every_kind
def test_nothing_grows_over_it(assemble, feature, tag):
    for seed in range(8):
        site = assemble(f"p{seed}", random.Random(seed), feature=feature,
                        biome=Biome.FOREST)
        x, y = site.heart
        for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            assert site.surface.tile_at(x + i, y + j).feature != "tree"


def test_a_place_with_no_room_makes_some():
    from nhc.sites.wild import Country
    land = Country("x", random.Random(1), Biome.GREENLANDS)
    land.flood((x, y) for x in range(land.w) for y in range(land.h))
    x, y = land.room_for(3)
    assert land.surface.tile_at(x, y).terrain is Terrain.GRASS
    plot = land.plot_for(15, 12)
    assert land.surface.tile_at(plot.x, plot.y).terrain is Terrain.GRASS


def test_what_lives_in_a_den_lies_near_it():
    EntityRegistry.discover_all()
    for kinds in DENIZENS.values():
        for kind in kinds:
            assert EntityRegistry.get_creature(kind)
    seen = 0
    for seed in range(40):
        site = assemble_den(f"d{seed}", random.Random(seed),
                            feature=Minor.LAIR, biome=Biome.FOREST)
        about = den_dwellers(site.surface, random.Random(seed), site.heart)
        seen += bool(about)
        for kind, (x, y) in about:
            assert kind in DENIZENS["forest_beasts"]
            assert max(abs(x - site.heart[0]), abs(y - site.heart[1])) <= 3
    assert 5 < seen < 35


def test_tracks_lead_to_the_den():
    tracked = near = 0
    for seed in range(20):
        site = assemble_den(f"d{seed}", random.Random(seed),
                            feature=Minor.LAIR, biome=Biome.HILLS)
        prints = [(d.x, d.y) for d in site.surface.decor
                  if d.thing == "paw-prints"]
        tracked += len(prints) >= 4
        if prints:
            # A cliff may hide the last of them.
            near += min(max(abs(x - site.heart[0]), abs(y - site.heart[1]))
                        for x, y in prints) <= 6
    assert 8 <= tracked < 20 and near >= 8


def test_lairs_and_nests_are_of_many_kinds():
    def all_of(feature):
        reliefs, things = set(), set()
        for seed in range(30):
            site = assemble_den(f"d{seed}", random.Random(seed),
                                feature=feature, biome=Biome.HILLS)
            x, y = site.heart
            reliefs |= {p.relief for p in site.surface.patches
                        if (x, y) in p.squares or (x, y - 1) in p.squares}
            things |= {d.thing for d in site.surface.decor
                       if max(abs(d.x - x), abs(d.y - y)) <= 5}
        return reliefs, things
    reliefs, things = all_of(Minor.LAIR)
    assert {"crag", "knoll"} <= reliefs
    assert {"hole", "fallen-tree", "boulder"} <= things
    reliefs, things = all_of(Minor.NEST)
    assert "crag" in reliefs and "logs" in things


def test_graves_lie_in_rows_or_rounds_or_by_families():
    seen = set()
    for seed in range(40):
        surface = assemble_graveyard(f"g{seed}", random.Random(seed)).surface
        stones = [d for d in surface.decor
                  if d.thing in ("gravestone", "grave-cross")]
        if len(stones) < 6:
            assert sum(d.thing == "grave-mound" for d in surface.decor) > 5
            seen.add("mounds")
        elif any(d.turn for d in stones):
            seen.add("rounds")
        elif sum(d.thing == "hedge" and d.long == 4
                 for d in surface.decor) > 1:
            seen.add("families")
        else:
            seen.add("rows")
    assert seen == {"mounds", "rounds", "families", "rows"}


def test_what_grows_is_of_its_land():
    def grown(biome):
        return {d.thing for seed in range(8) for d in assemble_clearing(
            f"c{seed}", random.Random(seed), feature=Minor.BONE_PILE,
            biome=biome).surface.decor}
    assert "cactus" in grown(Biome.SANDLANDS)
    assert "fern" in grown(Biome.FOREST)
    assert not {"cactus", "fern"} & grown(Biome.ICELANDS)
