"""The small things one comes across in open country."""

from __future__ import annotations

import random

import pytest

from nhc.hexcrawl.model import Biome
from nhc.sites import _finds
from nhc.sites._types import SiteTier
from nhc.sites.places import FINDS
from nhc.sites.wild import FINDS_OF, Country

ALL = sorted(
    name for name, f in vars(_finds).items()
    if callable(f) and getattr(f, "__module__", "") == _finds.__name__
    and not name.startswith("_"))


def _country(name: str, seed: int = 5) -> Country:
    return Country(f"{name}{seed}", random.Random(seed), Biome.GREENLANDS,
                   SiteTier.SMALL)


@pytest.mark.parametrize("name", ALL)
def test_a_find_leaves_things_on_free_ground(name):
    for seed in range(8):
        land = _country(name, seed)
        getattr(_finds, name)(land)
        things = land.surface.decor
        assert len(things) >= 2, seed
        spots = [(d.x, d.y) for d in things]
        assert len(set(spots)) == len(spots)
        assert all(land.inside(s) for s in spots)


@pytest.mark.parametrize("name", ALL)
def test_a_find_wants_room(name):
    land = _country(name)
    land.taken = {(x, y) for x in range(land.w) for y in range(land.h)}
    getattr(_finds, name)(land)
    assert not land.surface.decor


def test_every_find_is_found_somewhere():
    named = {f.__name__ for finds in FINDS_OF.values() for f in finds}
    assert set(ALL) <= named
    for finds in FINDS_OF.values():
        assert len(set(finds)) == len(finds) >= max(FINDS)
