"""Beasts in the pastures and about the farms."""

from __future__ import annotations

import random

from nhc.dungeon.model import Level, Rect, SurfaceType, Terrain, Tile
from nhc.rendering.things import THINGS
from nhc.sites import _livestock as stock
from nhc.sites._types import SiteTier
from nhc.sites.farm import assemble_farm

BEASTS = {t for grown, odd, young in stock.HERDS
          for t in (*grown, odd, young) if t}


def _pasture(name: str, w: int = 9, h: int = 7) -> tuple[Level, Rect]:
    level = Level.create_empty(name, name, 0, w + 2, h + 2)
    for x in range(w + 2):
        for y in range(h + 2):
            level.set_tile(x, y, Tile(
                Terrain.GRASS, surface_type=SurfaceType.FIELD))
    return level, Rect(1, 1, w, h)


def test_every_beast_is_a_thing_to_be_met():
    for thing in BEASTS | {row[0] for row in stock.YARD}:
        assert thing in THINGS, thing
    for thing in BEASTS:
        assert THINGS[thing].use in ("pat", "milk"), thing
        assert not THINGS[thing].solid, thing


def test_a_herd_keeps_within_its_fence():
    kinds = set()
    for n in range(40):
        level, field = _pasture(f"p{n}")
        stock.graze(level, field, taken={(5, 4)})
        spots = [(d.x, d.y) for d in level.decor]
        assert 2 <= len(spots) == len(set(spots)) <= stock.LARGEST_HERD
        assert (5, 4) not in spots
        for x, y in spots:
            assert field.x < x < field.x2 - 1 and field.y < y < field.y2 - 1
        large = [(d.x, d.y) for d in level.decor if d.thing in stock.LARGE]
        assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) > 1
                   for a in large for b in large if a != b)
        kinds |= {d.thing for d in level.decor}
    assert len(kinds) >= 12


def test_the_same_pasture_has_the_same_herd():
    (one, field), (two, _) = _pasture("same"), _pasture("same")
    stock.graze(one, field)
    stock.graze(two, field)
    assert one.decor == two.decor


def test_a_pasture_too_small_for_a_beast_has_none():
    level, field = _pasture("small", 2, 2)
    stock.graze(level, field)
    assert level.decor == []


def test_a_farm_has_a_pasture_with_a_herd():
    for seed in range(12):
        surface = assemble_farm(f"f{seed}", random.Random(seed)).surface
        meadow = next(p for p in surface.patches if p.kind == "meadow")
        assert any(d.thing == "fence" for d in surface.decor)
        assert sum((d.x, d.y) in meadow.squares and d.thing in BEASTS
                   for d in surface.decor) >= 2


def test_a_coop_opens_on_the_yard():
    from nhc.dungeon.placing import SIDES

    coops = 0
    for seed in range(20):
        site = assemble_farm(f"f{seed}", random.Random(seed))
        walls = {s for b in site.buildings
                 for s in b.base_shape.floor_tiles(b.base_rect)}
        for d in site.surface.decor:
            if d.thing == "chicken-coop":
                coops += 1
                i, j = SIDES[d.facing]
                assert (d.x + i, d.y + j) not in walls
    assert coops >= 8


def test_farms_have_beasts_about_them():
    seen, stocked = set(), 0
    for seed in range(24):
        for tier in (SiteTier.TINY, SiteTier.SMALL):
            site = assemble_farm(f"f{seed}", random.Random(seed), tier=tier)
            walls = {s for b in site.buildings
                     for s in b.base_shape.floor_tiles(b.base_rect)}
            yard = [d for d in site.surface.decor
                    if d.thing in BEASTS | {r[0] for r in stock.YARD}]
            stocked += bool(yard)
            for d in yard:
                assert (d.x, d.y) not in walls
                assert (d.x, d.y) not in site.building_doors
            seen |= {d.thing for d in yard}
    assert stocked >= 40
    assert {"chicken", "rooster", "chicken-coop", "dog", "cat"} <= seen
