"""Ruins have more than one house, though most have fallen."""

from __future__ import annotations

import random

from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.placing import covered
from nhc.dungeon.settle import settle
from nhc.hexcrawl.model import Biome
from nhc.rendering.things import THINGS
from nhc.sites._fallen import LEFT
from nhc.sites._moat import within
from nhc.sites._site import assemble_site


def test_every_thing_exists():
    assert {t for things in LEFT for t in things} <= set(THINGS)


def test_the_footings_are_inside_and_the_door_can_be_reached():
    for seed in range(20):
        site = assemble_site("ruin", f"f{seed}", random.Random(seed),
                             biome=Biome.FOREST)
        level = site.surface
        low = [d for d in level.decor if d.thing == "stone-wall"]
        assert len(low) >= 4, seed
        assert all(within(site.enclosure.polygon, d.x + .5, d.y + .5)
                   for d in low)
        house = site.buildings[0]
        inside = set(house.base_shape.floor_tiles(house.base_rect))
        assert not any(covered(d) & inside for d in low)
        settle(level)
        seen, todo = set(), [(1, 1)]
        while todo:
            x, y = at = todo.pop()
            if at in seen:
                continue
            seen.add(at)
            for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                tile = level.tile_at(*near)
                if tile is not None and tile.walkable and (
                        not edge_blocks_movement(level, at, near)):
                    todo.append(near)
        assert set(site.building_doors) <= seen, seed
