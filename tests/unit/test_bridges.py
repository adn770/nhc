"""Bridges suit the place that they are in."""

from __future__ import annotations

import random

import pytest

from nhc.dungeon.bridges import (
    BRIDGES, OPEN_BRIDGES, STONE_BRIDGES, over_pool, over_river,
)
from nhc.dungeon.generators._special import _span
from nhc.dungeon.model import Level, Terrain, Tile
from nhc.dungeon.placing import covered
from nhc.hexcrawl.model import Biome
from nhc.rendering.emit.fixture import _stair_ops
from nhc.rendering.things import THINGS
from nhc.sites.wild import assemble_wild


def _pool(over: set[tuple[int, int]], name: str = "a") -> Level:
    level = Level.create_empty(name, name, 1, 14, 12)
    for x in range(14):
        for y in range(12):
            wet = 3 <= x <= 10 and 2 <= y <= 9 and (x, y) not in over
            level.set_tile(x, y, Tile(
                Terrain.WATER if wet else Terrain.FLOOR))
    _span(level, over, "water", "room")
    return level


def test_all_are_things_that_lie_flat_and_can_be_long():
    for name in BRIDGES:
        assert THINGS[name].flat and THINGS[name].grows, name


def test_every_kind_is_found_on_the_roads():
    seen = set()
    for seed in range(120):
        level = assemble_wild(
            f"w{seed}", random.Random(seed), biome=Biome.GREENLANDS,
            water="river", road=True).surface
        seen |= {d.thing for d in level.decor} & set(BRIDGES)
    assert seen == set(BRIDGES)


def test_no_wood_over_lava():
    kinds = {over_pool(f"r{n}", "lava", False) for n in range(60)}
    assert kinds <= set(STONE_BRIDGES) and len(kinds) > 2


def test_a_long_way_has_no_hump_at_each_part():
    assert "humpback-bridge" not in {
        over_river(f"r{n}", 12) for n in range(80)}


@pytest.mark.parametrize("over, long, deep, facing", [
    ({(x, y) for x in range(3, 11) for y in (5, 6)}, 8, 2, "south"),
    ({(6, y) for y in range(2, 10)}, 8, 1, "east"),
])
def test_a_bridge_lies_along_its_way(over, long, deep, facing):
    (bridge,) = _pool(over).decor
    assert (bridge.long, bridge.deep, bridge.facing) == (long, deep, facing)
    assert set(covered(bridge)) == over


def test_no_parapet_stands_where_two_ways_meet():
    over = {(x, 5) for x in range(3, 8)} | {(7, y) for y in range(5, 10)}
    for n in range(30):
        level = _pool(over, f"l{n}")
        assert len(level.decor) > 1
        assert {d.thing for d in level.decor} <= set(OPEN_BRIDGES)
        assert {s for d in level.decor for s in covered(d)} == over


def test_a_ladder_down_is_not_the_ladder_up():
    from nhc.dungeon.model import StairLook

    names = []
    for feature in ("stairs_up", "stairs_down"):
        level = _pool(set())
        level.decor = []
        level.tile_at(1, 1).feature = feature
        level.stair_looks[1, 1] = StairLook("ladder")
        names += [d.thing for d in _stair_ops(level)[1]]
    assert names == ["ladder", "ladder-down"]
