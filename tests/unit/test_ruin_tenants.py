"""Who holds a ruin is met in its yard, among their things."""

from __future__ import annotations

import inspect
import random

import pytest

from nhc.core.game import Game
from nhc.dungeon.populator import FACTION_POOLS
from nhc.hexcrawl._features import RUIN_BIOME_FACTIONS
from nhc.rendering.things import THINGS
from nhc.sites._moat import within
from nhc.sites._site import assemble_site
from nhc.sites._tenants import SIGNS

HELD = sorted({(biome.value, biome, faction)
               for biome, pool in RUIN_BIOME_FACTIONS.items()
               for faction, _ in pool})


def test_every_tenant_leaves_signs_of_things_that_exist():
    assert {f for _, _, f in HELD} == set(SIGNS)
    for _, middle, _, about in SIGNS.values():
        assert {middle, *about} <= set(THINGS)


@pytest.mark.parametrize("name, biome, faction", HELD)
def test_they_are_met_in_the_yard_among_their_things(name, biome, faction):
    camps = 0
    pool = {c for c, _ in FACTION_POOLS[faction]}
    for seed in range(12):
        site = assemble_site("ruin", f"r{seed}", random.Random(seed),
                             biome=biome, faction=faction)
        assert site.surface.metadata.faction == faction
        met = {e.entity_id for e in site.surface.entities
               if e.entity_type == "creature"}
        assert met and met <= pool
        middle = [d for d in site.surface.decor
                  if d.thing == SIGNS[faction][1]]
        camps += bool(middle)
        for d in middle:
            assert within(site.enclosure.polygon, d.x + .5, d.y + .5)
    assert camps >= 9


def test_nobody_in_particular_leaves_none():
    site = assemble_site("ruin", "r", random.Random(1))
    assert site.surface.metadata.faction is None


def test_the_game_says_who_holds_it():
    assert "faction=cell.dungeon.faction," in inspect.getsource(
        Game._enter_walled_site)
