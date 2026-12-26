"""Castles have a moat, and a bridge to every gate."""

from __future__ import annotations

import random

from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.model import Terrain
from nhc.dungeon.placing import covered
from nhc.hexcrawl.model import Biome
from nhc.sites._moat import within
from nhc.sites._site import assemble_site

SEEDS = range(24)


def _castles(biome=Biome.GREENLANDS):
    return [assemble_site("keep", f"c{n}", random.Random(n), biome=biome)
            for n in SEEDS]


def _water(site):
    return {(x, y) for x, y, t in site.surface.iter_world()
            if t.terrain is Terrain.WATER}


def test_one_comes_in_dry_by_every_gate():
    moats = 0
    for site in _castles():
        level, water = site.surface, _water(site)
        dry = set().union(*(covered(d) for d in level.decor
                            if "bridge" in d.thing), set())
        moats += bool(water)
        assert bool(water) == bool(dry)
        bridges = sum("bridge" in d.thing for d in level.decor)
        assert not water or bridges == len(site.enclosure.gates)
        inside = {(x, y) for x, y, t in level.iter_world() if t.walkable
                  and within(site.enclosure.polygon, x + .5, y + .5)}
        # From the yard to the rim of the map.
        seen, todo = set(), [min(inside)]
        while todo:
            x, y = at = todo.pop()
            if at in seen:
                continue
            seen.add(at)
            for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                tile = level.tile_at(*near)
                if tile is not None and tile.walkable and (
                        near not in water or near in dry
                        ) and not edge_blocks_movement(level, at, near):
                    todo.append(near)
        assert any(x == 1 or y == 1 or x == level.width - 2
                   or y == level.height - 2 for x, y in seen), site.id
    assert len(SEEDS) / 3 < moats < len(SEEDS)


def test_there_are_no_moats_where_there_is_no_water():
    assert not any(_water(s) for s in _castles(Biome.SANDLANDS))


def test_castles_are_not_all_of_one_shape():
    castles = _castles()
    assert len({len(s.enclosure.polygon) for s in castles}) >= 2
    assert len({s.enclosure.corners for s in castles}) == 4
    for site in castles:
        for b in site.buildings:
            assert all(within(site.enclosure.polygon, x + .5, y + .5)
                       for x, y in b.base_shape.floor_tiles(b.base_rect))
