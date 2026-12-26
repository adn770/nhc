"""No two farms are the same."""

from __future__ import annotations

import random

from nhc.dungeon.model import Terrain
from nhc.dungeon.placing import covered
from nhc.rendering.things import THINGS
from nhc.sites.farm import assemble_farm


def _farms():
    return [assemble_farm(f"h{n}", random.Random(n)) for n in range(24)]


def test_the_house_is_not_always_in_the_same_corner():
    corners = set()
    for f in _farms():
        x, y = f.buildings[0].base_rect.center
        corners.add((x < f.surface.width / 2, y < f.surface.height / 2))
    assert len(corners) == 4


def test_each_has_something_of_its_own_clear_of_the_houses():
    seen = set()
    for farm in _farms():
        level = farm.surface
        houses = set().union(*(b.base_shape.floor_tiles(b.base_rect)
                               for b in farm.buildings))
        for d in level.decor:
            assert d.thing in THINGS
            if d.thing in ("windmill", "beehive"):
                seen.add(d.thing)
                assert not covered(d) & (houses | set(farm.building_doors))
        seen |= {p.kind for p in level.patches} & {"vineyard"}
        if any(t.terrain is Terrain.WATER for _, _, t in level.iter_world()):
            seen.add("pond")
    assert seen == {"windmill", "vineyard", "beehive", "pond"}
