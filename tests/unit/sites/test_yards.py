"""Houses have their yards, that shut nobody in or out."""

from __future__ import annotations

import random

import pytest

from nhc.dungeon.model import LShape, Rect
from nhc.dungeon.placing import SIDES, covered
from nhc.dungeon.settle import settle
from nhc.hexcrawl.model import Biome
from nhc.rendering.things import THINGS
from nhc.sites import _yards as yards
from nhc.sites._ground import beside_doors
from nhc.sites.town import assemble_town


def test_every_thing_exists():
    assert {t for t, *_ in yards.STANDING} <= set(THINGS)
    assert {t for home, beast, _ in yards.KEPT
            for t in (home, beast)} <= set(THINGS)


@pytest.mark.parametrize("size", ["village", "town"])
def test_yards_lie_against_houses_and_off_the_ways(size, monkeypatch):
    made = []
    real = yards.fence_yards
    monkeypatch.setattr("nhc.sites.town.fence_yards", lambda *a, **k:
                        made.append(real(*a, **k)) or made[-1])
    for n in range(8):
        site = assemble_town(f"y{n}", random.Random(n), size_class=size)
        level = site.surface
        walls = set().union(*(b.base_shape.floor_tiles(b.base_rect)
                              for b in site.buildings))
        doors = beside_doors(site)
        for yard in made[-1]:
            own = yards._squares(yard)
            assert not own & (walls | doors)
            assert {(x + i, y + j) for x, y in own for i, j in
                    ((0, 1), (1, 0), (0, -1), (-1, 0))} & walls
        # One can still walk into each.
        settle(level)
        for yard in made[-1]:
            assert any(level.tile_at(*s).walkable
                       for s in yards._squares(yard))
        fences = [d for d in level.decor if d.thing == "fence"]
        assert not any(covered(d) & doors for d in fences)
    assert sum(map(len, made)) >= 5


@pytest.mark.parametrize("corner", ["nw", "ne", "sw", "se"])
def test_a_yard_does_not_stand_in_the_nook_of_a_house(corner):
    house, shape = Rect(10, 10, 8, 8), LShape(corner=corner)
    floor = shape.floor_tiles(house)
    notch = yards._squares(house) - floor
    for x, y in notch:
        for side, (dx, dy) in SIDES.items():
            if (x + dx, y + dy) in yards._squares(house):
                continue
            beyond = Rect(x + dx, y + dy, 1, 1)
            assert not yards._against(beyond, side, floor)


def test_no_greens_grow_in_a_poor_land():
    for n in range(6):
        site = assemble_town(f"p{n}", random.Random(n), size_class="town",
                             biome=Biome.SANDLANDS)
        assert not any(p.kind in ("grass", "vegetables")
                       for p in site.surface.patches)
