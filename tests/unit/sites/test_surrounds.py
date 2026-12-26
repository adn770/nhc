"""Whoever lives in a lonely house has put the land to some use."""

from __future__ import annotations

import random

import pytest

from nhc.dungeon.placing import covered
from nhc.hexcrawl.model import Biome
from nhc.rendering.things import THINGS
from nhc.sites._site import assemble_site

MARKS = {
    "tower": {"tent", "target", "trough", "woodpile"},
    "cottage": {"woodpile", "clothesline", "chicken-coop", "beehive",
                "scarecrow", "grave-mound"},
    "mage_residence": {"giant-mushroom", "telescope", "pitcher-plant"},
}


@pytest.mark.parametrize("kind", sorted(MARKS))
def test_the_land_is_used_and_the_house_left_free(kind):
    seen = set()
    for seed in range(30):
        site = assemble_site(kind, f"s{seed}", random.Random(seed),
                             biome=Biome.GREENLANDS)
        decor = site.surface.decor
        assert decor, seed
        house = site.buildings[0]
        closed = set(house.base_shape.floor_tiles(house.base_rect)) | set(
            site.building_doors)
        for d in decor:
            assert d.thing in THINGS, d.thing
            seen.add(d.thing)
            assert not covered(d) & closed, (seed, d)
    assert MARKS[kind] <= seen


def test_nothing_is_grown_in_the_snow():
    for seed in range(15):
        site = assemble_site("cottage", f"i{seed}", random.Random(seed),
                             biome=Biome.ICELANDS)
        assert not {"beehive", "scarecrow", "chicken-coop"} & {
            d.thing for d in site.surface.decor}
