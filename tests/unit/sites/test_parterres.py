"""Mansions have gardens laid out, and mazes that have a way in."""

from __future__ import annotations

import random

from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.model import Level, Rect, Terrain, Tile
from nhc.dungeon.placing import covered
from nhc.sites._parterres import HEDGE, maze
from nhc.sites._site import assemble_site

SEEDS = range(24)


def _reach(level, start):
    seen, todo = set(), [start]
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
    return seen


def test_one_gets_to_the_heart_of_a_maze_by_its_only_door():
    for seed in range(10):
        level = Level.create_empty("m", "m", 0, 13, 13)
        for x, y, _ in list(level.iter_world()):
            level.set_tile(x, y, Tile(terrain=Terrain.GRASS))
        bed = Rect(1, 1, 11, 11)
        maze(level, bed, "west", random.Random(seed))
        assert len(_reach(level, (0, 0))) == 13 * 13
        doors = [s for s in ((x, y) for x in range(1, 12)
                             for y in range(1, 12))
                 for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))
                 if not (1 <= s[0] + i < 12 and 1 <= s[1] + j < 12)
                 and not edge_blocks_movement(
                     level, s, (s[0] + i, s[1] + j))]
        assert doors == [(1, 6)]


def test_the_grounds_are_hedged_and_laid_out():
    mazes = 0
    for seed in SEEDS:
        site = assemble_site("mansion", f"g{seed}", random.Random(seed))
        level = site.surface
        hedges = [r for r in level.runs if r.kind == HEDGE]
        assert len(hedges) >= 3, seed
        mazes += bool(level.walls)
        walls = set().union(*(b.base_shape.floor_tiles(b.base_rect)
                              for b in site.buildings))
        for d in level.decor:
            assert not covered(d) & walls, d
        # Nobody is shut out of any house.
        door = next(iter(site.building_doors))
        assert set(site.building_doors) <= _reach(level, door)
    assert 3 <= mazes <= len(SEEDS) - 3


def test_the_ring_is_open_where_the_path_goes_out():
    site = assemble_site("mage_residence", "r", random.Random(3))
    level = site.surface
    path = {s for p in level.patches for s in p.squares}
    for run in level.runs:
        assert not {(int(x), int(y)) for x, y in run.points} & path
