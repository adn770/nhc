"""Nobody can explore a house that has no way in."""

from __future__ import annotations

import random

import pytest

from nhc.hexcrawl.model import Biome
from nhc.sites._site import assemble_site


@pytest.mark.parametrize("kind, seeds", [
    ("tower", range(40)), ("mage_residence", range(30)),
    ("mansion", range(15)), ("keep", range(15)), ("cottage", range(10)),
    ("farm", range(15)), ("ruin", range(10)), ("temple", range(10)),
    ("town", [95, *range(6)]),
])
def test_there_is_a_door_to_every_building(kind, seeds):
    for seed in seeds:
        site = assemble_site(kind, f"q{seed}", random.Random(seed),
                             biome=Biome.GREENLANDS)
        assert {b.id for b in site.buildings} == {
            to for to, _, _ in site.building_doors.values()}, seed
