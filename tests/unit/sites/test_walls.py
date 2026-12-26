"""One goes in and out of a walled place by its gates."""

from __future__ import annotations

import random

import pytest

from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.model import Level, Terrain, Tile
from nhc.sites._site import Enclosure, Site, assemble_site
from nhc.sites._walls import close_walls


def _site(**wall):
    level = Level.create_empty("s", "s", 0, 12, 12)
    for x, y, _ in list(level.iter_world()):
        level.set_tile(x, y, Tile(terrain=Terrain.GRASS))
    site = Site(id="s", kind="keep", buildings=[], surface=level,
                enclosure=Enclosure(
                    kind="palisade",
                    polygon=[(2, 2), (10, 2), (10, 10), (2, 10)], **wall))
    close_walls(site)
    return site


def _crossings(level):
    """The rows and columns by which one can cross the wall."""
    def free(a, b):
        return not edge_blocks_movement(level, a, b)
    return {
        "west": [y for y in range(2, 10) if free((1, y), (2, y))],
        "east": [y for y in range(2, 10) if free((9, y), (10, y))],
        "north": [x for x in range(2, 10) if free((x, 1), (x, 2))],
        "south": [x for x in range(2, 10) if free((x, 9), (x, 10))]}


def test_only_the_gate_is_open():
    level = _site(gates=[(10, 5, 2)]).surface
    assert _crossings(level) == {
        "west": [], "east": [5, 6], "north": [], "south": []}
    # Inside and outside of it nothing is in the way.
    assert not edge_blocks_movement(level, (4, 4), (5, 5))
    assert edge_blocks_movement(level, (1, 1), (2, 2))


def test_a_breach_is_a_way_in_as_well():
    level = _site(gates=[(10, 5, 2)], gaps=[(0, 0.5, 1.0)]).surface
    assert _crossings(level)["north"] == [5, 6]


def test_a_wall_without_a_gate_shuts_nobody_in():
    assert not _site().surface.walls


@pytest.mark.parametrize("kind, size", [
    ("keep", None), ("ruin", None), ("town", "village"), ("town", "city")])
def test_every_door_can_be_reached_from_outside(kind, size):
    for seed in range(6):
        site = assemble_site(kind, f"w{seed}", random.Random(seed),
                             size_class=size)
        level = site.surface
        assert level.walls
        start = next((x, y) for x, y, t in level.iter_world() if t.walkable)
        seen, todo = {start}, [start]
        while todo:
            x, y = at = todo.pop()
            for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                tile = level.tile_at(*near)
                if near not in seen and tile is not None and (
                        tile.walkable or tile.feature in (
                            "tree", "bush") or "door" in (tile.feature or "")
                        ) and not edge_blocks_movement(level, at, near):
                    seen.add(near)
                    todo.append(near)
        for door in site.building_doors:
            assert door in seen, (seed, door)
