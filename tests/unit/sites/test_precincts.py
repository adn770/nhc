"""Temples have grounds of their own."""

from __future__ import annotations

import random

import pytest

from nhc.dungeon.model import Terrain
from nhc.dungeon.placing import covered
from nhc.dungeon.settle import settle
from nhc.hexcrawl.model import Biome
from nhc.sites._site import assemble_site

SEEDS = range(20)


@pytest.mark.parametrize("biome", [
    Biome.FOREST, Biome.MOUNTAIN, Biome.SANDLANDS])
def test_there_is_something_about_them_and_the_door_is_free(biome):
    seen = set()
    for seed in SEEDS:
        site = assemble_site("temple", f"t{seed}", random.Random(seed),
                             biome=biome)
        level = site.surface
        walls = site.buildings[0].base_shape.floor_tiles(
            site.buildings[0].base_rect)
        assert len(level.decor) >= 6, seed
        for d in level.decor:
            seen.add(d.thing)
            assert not covered(d) & set(walls), d
            assert not covered(d) & set(site.building_doors), d
        # From the door one can still walk off the map.
        settle(level)
        done, todo = set(), list(site.building_doors)
        while todo:
            x, y = at = todo.pop()
            if at in done:
                continue
            done.add(at)
            for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                tile = level.tile_at(*near)
                if tile is not None and tile.walkable and (
                        tile.terrain is not Terrain.WATER):
                    todo.append(near)
        assert any(x in (0, level.width - 1) or y in (0, level.height - 1)
                   for x, y in done), seed
    assert {"pillar", "altar", "gravestone"} <= seen
    assert ("beehive" in seen) == (biome is Biome.FOREST)
