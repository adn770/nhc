"""Settlements show that people live in them."""

from __future__ import annotations

import random

import pytest

from nhc.dungeon.model import SurfaceType
from nhc.dungeon.placing import covered
from nhc.rendering.things import THINGS
from nhc.sites import _street_life as life
from nhc.sites._ground import beside_doors
from nhc.sites.town import assemble_town

SIZES = ("hamlet", "village", "town", "city")


def _towns(size):
    return [assemble_town(f"t{n}", random.Random(n), size_class=size)
            for n in range(5)]


def test_every_thing_exists():
    for things in (*life.BY_THE_WALL.values(), life.IN_THE_YARD):
        assert set(things) <= set(THINGS)


@pytest.mark.parametrize("size", SIZES)
def test_there_is_life_in_the_streets_and_doors_stay_clear(size):
    found = 0
    for site in _towns(size):
        level = site.surface
        inside = {s for b in site.buildings
                  for s in b.base_shape.floor_tiles(b.base_rect)}
        doors = beside_doors(site)
        for item in level.decor:
            assert not covered(item) & inside, item
            if item.thing in {*life.IN_THE_YARD, *life.BY_THE_WALL[
                    "residential"]}:
                found += 1
                if item.thing not in ("goat", "chicken", "goose"):
                    assert not covered(item) & doors, item
    assert found >= 3


def test_the_market_is_on_the_square():
    stalls = 0
    for site in _towns("city"):
        for item in site.surface.decor:
            if item.thing == "market-stall":
                stalls += 1
                tile = site.surface.tile_at(item.x, item.y)
                assert tile.surface_type is SurfaceType.STREET
    assert stalls >= 5


def test_squares_are_for_more_than_markets():
    seen: set[str] = set()
    for n in range(40):
        site = assemble_town(f"q{n}", random.Random(n), size_class="town")
        seen |= {d.thing for d in site.surface.decor
                 if site.surface.tile_at(d.x, d.y).surface_type
                 is SurfaceType.STREET}
    assert {"market-stall", "stocks", "carved-block", "harp", "fir"} <= seen


def test_the_same_town_each_time():
    a, b = (assemble_town("x", random.Random(4), size_class="town")
            for _ in range(2))
    assert a.surface.decor == b.surface.decor
