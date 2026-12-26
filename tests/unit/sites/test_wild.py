"""The open country: what a hex with nothing on it looks like."""

from __future__ import annotations

import random

import pytest

from nhc.dungeon.bridges import BRIDGES
from nhc.dungeon.placing import covered
from nhc.dungeon.settle import settle
from nhc.dungeon.model import Terrain
from nhc.dungeon.placing import covered
from nhc.dungeon.settle import settle
from nhc.hexcrawl.model import Biome
from nhc.rendering.things import THINGS
from nhc.sites.wild import FINDS_OF, LANDFORMS_OF, assemble_wild, wild_beasts

LANDS = [b for b in Biome if b is not Biome.WATER]


def _wild(seed: int, biome: Biome, **kw):
    return assemble_wild(f"w{seed}_{biome.value}", random.Random(seed),
                         biome=biome, **kw)


def _look(site) -> tuple:
    s = site.surface
    return (s.width, s.height,
            tuple((x, y, t.terrain, t.feature) for x, y, t in s.iter_world()),
            tuple((d.thing, d.x, d.y) for d in s.decor))


def _reached(level, start) -> set:
    seen, todo = {start}, [start]
    while todo:
        x, y = todo.pop()
        for at in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            tile = level.tile_at(*at)
            if at not in seen and tile is not None and tile.walkable:
                seen.add(at)
                todo.append(at)
    return seen


@pytest.mark.parametrize("biome", LANDS)
def test_every_land_has_forms_and_finds(biome):
    assert len(LANDFORMS_OF[biome]) >= 3
    assert len(FINDS_OF[biome]) >= 4


@pytest.mark.parametrize("biome", LANDS)
def test_the_same_seed_gives_the_same_place(biome):
    assert _look(_wild(3, biome)) == _look(_wild(3, biome))


@pytest.mark.parametrize("biome", LANDS)
def test_no_two_places_are_alike(biome):
    assert len({_look(_wild(s, biome)) for s in range(12)}) == 12
    things = {frozenset(d.thing for d in _wild(s, biome).surface.decor)
              for s in range(12)}
    assert len(things) >= 6


@pytest.mark.parametrize("biome", LANDS)
@pytest.mark.parametrize("water", ["", "river", "lake"])
def test_one_can_walk_all_over_it(biome, water):
    for seed in range(6):
        site = _wild(seed, biome, water=water, road=seed % 2 == 0)
        level = site.surface
        settle(level)
        entry = (level.width // 2, level.height - 2)
        tile = level.tile_at(*entry)
        assert tile.walkable and tile.terrain is not Terrain.WATER
        walkable = {(x, y) for x, y, t in level.iter_world() if t.walkable}
        assert len(_reached(level, entry)) > 0.97 * len(walkable)
        # Nothing walls it in: one leaves by walking off.
        assert any(y == level.height - 1 for _, y in walkable)


@pytest.mark.parametrize("biome", LANDS)
def test_things_are_known_and_on_the_map(biome):
    for seed in range(12):
        level = _wild(seed, biome).surface
        for d in level.decor:
            assert d.thing in THINGS
            assert level.in_bounds(d.x, d.y)


def _wet(level):
    return {(x, y) for x, y, t in level.iter_world()
            if t.terrain is Terrain.WATER}


def _pieces(squares):
    left, out = set(squares), []
    while left:
        piece, todo = set(), [min(left)]
        while todo:
            x, y = at = todo.pop()
            if at in left:
                left.remove(at)
                piece.add(at)
                todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        out.append(piece)
    return sorted(out, key=len)


def test_a_river_goes_all_the_way_across_or_down():
    across = 0
    for seed in range(40):
        level = _wild(seed, Biome.GREENLANDS, water="river").surface
        river = _pieces(_wet(level))[-1]
        flat = {x for x, _ in river} == set(range(level.width))
        across += flat
        assert flat or {y for _, y in river} == set(range(level.height)), seed
    assert 10 < across < 38


def test_under_a_road_there_is_always_a_river_to_cross():
    for seed in range(20):
        level = _wild(seed, Biome.HILLS, water="river", road=True).surface
        assert {x for x, _ in _pieces(_wet(level))[-1]} == set(
            range(level.width))


def test_some_rivers_have_an_island():
    with_one = 0
    for seed in range(40):
        level = _wild(seed, Biome.GREENLANDS, water="river").surface
        dry = {(x, y) for x, y, _ in level.iter_world()} - _wet(level)
        with_one += any(
            4 <= len(piece) < 60 and not any(
                x in (0, level.width - 1) or y in (0, level.height - 1)
                for x, y in piece) for piece in _pieces(dry))
    assert 6 < with_one < 34


def test_lakes_are_large_and_unlike():
    shares, many = [], set()
    for seed in range(40):
        level = _wild(seed, Biome.GREENLANDS, water="lake").surface
        wet = _wet(level)
        shares.append(len(wet) / (level.width * level.height))
        many.add(len(_pieces(wet)))
    assert all(0.04 < s < 0.6 for s in shares), shares
    assert sum(shares) / len(shares) > 0.15
    assert len(many) > 2


def test_what_is_on_an_island_can_be_reached():
    found = 0
    for seed in range(60):
        level = _wild(seed, Biome.GREENLANDS, water="lake").surface
        boards = [d for d in level.decor if d.thing == "duckboard"]
        if not boards:
            continue
        found += 1
        settle(level)
        deck = {s for d in boards for s in covered(d)}
        walked, todo = set(), [min(deck, key=lambda s: s[1])]
        while todo:
            x, y = at = todo.pop()
            tile = level.tile_at(*at)
            if at in walked or tile is None or not (
                    at in deck or tile.walkable
                    and tile.terrain is not Terrain.WATER):
                continue
            walked.add(at)
            todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        assert any(y == level.height - 1 for _, y in walked), seed
    assert found > 6


def test_a_road_comes_from_below_and_goes_off_the_map():
    ends = set()
    for seed in range(40):
        level = _wild(seed, Biome.HILLS, road=True).surface
        road = max((p for p in level.patches if p.kind == "dirt"),
                   key=lambda p: len(p.squares)).squares
        assert (level.width // 2, level.height - 1) in road, seed
        assert len(_pieces(road)) == 1, seed
        ends |= {side for side, at in (
            ("north", {y for _, y in road} & {0}),
            ("west", {x for x, _ in road} & {0}),
            ("east", {x for x, _ in road} & {level.width - 1})) if at}
        assert ends
    assert ends == {"north", "west", "east"}


def test_a_road_over_a_river_has_a_crossing():
    for seed in range(8):
        level = _wild(seed, Biome.HILLS, water="river", road=True).surface
        assert any(p.kind == "dirt" for p in level.patches)
        assert any(d.thing in (*BRIDGES, "stepping-stones")
                   for d in level.decor)


def test_a_bridge_joins_the_two_ends_of_its_road() -> None:
    found = 0
    for seed in range(60):
        level = _wild(seed, Biome.GREENLANDS, water="river", road=True).surface
        road = {s for p in level.patches if p.kind == "dirt"
                for s in p.squares}
        wet = {(x, y) for x, y, t in level.iter_world()
               if t.terrain is Terrain.WATER}
        spans = [d for d in level.decor if d.thing in BRIDGES]
        if not spans:
            continue
        found += 1
        # Their rails run along the way, and they reach dry road.
        assert all((d.facing, d.deep) == ("east", 2) and d.long <= 8
                   for d in spans)
        ends = [(t, t + d.long) for d in spans
                for t in [round(d.y + d.dy - (d.long - 1) / 2)]]
        top, bottom = min(ends)[0], max(ends)[1]
        assert sum(d.long for d in spans) == bottom - top
        deck = {(spans[0].x + i, y) for i in (0, 1)
                for y in range(top, bottom)}
        for x in (spans[0].x, spans[0].x + 1):
            assert (x, top) not in wet and (x, bottom - 1) not in wet
            for y in (top - 1, bottom):
                if 0 <= y < level.height:
                    assert (x, y) in road, (seed, x, y)
        others = {(o.x, o.y) for o in level.decor if o.thing not in BRIDGES}
        assert not others & deck, seed
    assert found > 15


def test_beasts_keep_away_from_the_way_in():
    some = 0
    for seed in range(40):
        rng = random.Random(seed)
        site = _wild(seed, Biome.FOREST)
        w, h = site.surface.width, site.surface.height
        beasts = wild_beasts(site.surface, rng, Biome.FOREST)
        some += bool(beasts)
        for _, (x, y) in beasts:
            assert max(abs(x - w // 2), abs(y - (h - 2))) >= 9
            assert site.surface.tile_at(x, y).walkable
    assert 5 < some < 35


def test_stepping_stones_do_not_go_far_over_dry_land():
    seen = 0
    for seed in range(60):
        surface = assemble_wild(
            f"st{seed}", random.Random(seed), biome=Biome.GREENLANDS,
            water="river").surface
        for d in surface.decor:
            if d.thing != "stepping-stones":
                continue
            seen += 1
            dry = [s for s in covered(d) if surface.tile_at(*s) is not None
                   and surface.tile_at(*s).terrain is not Terrain.WATER]
            assert len(dry) <= 2, seed
    assert seen


def test_hills_and_mountains_have_high_ground():
    for biome, relief in ((Biome.HILLS, "knoll"), (Biome.MOUNTAIN, "crag"),
                          (Biome.SANDLANDS, "knoll")):
        seen = 0
        for seed in range(20):
            surface = _wild(seed, biome).surface
            high = [p for p in surface.patches if p.relief == relief]
            seen += bool(high)
            for patch in high:
                assert len(patch.squares) >= 12
                assert not any(
                    surface.tile_at(*s).terrain is Terrain.WATER
                    for s in patch.squares)
        assert seen >= 6, biome


def test_high_ground_is_drawn_with_a_pattern_of_its_own():
    from nhc.rendering.emit.paint import RELIEFS
    from nhc.sites.wild import Country
    land = Country("r", random.Random(1), Biome.HILLS)
    for i, relief in enumerate(RELIEFS):
        land.raise_ground(relief, (5 + i * (land.w - 10) // 3, 6), 4)
    assert {p.relief for p in land.surface.patches} == set(RELIEFS)
    assert len(set(RELIEFS.values())) == 4


def test_high_ground_stands_apart_or_on_other_high_ground():
    for seed in range(30):
        surface = _wild(seed, Biome.MOUNTAIN).surface
        high = [p.squares for p in surface.patches if p.relief]
        for i, one in enumerate(high):
            for other in high[i + 1:]:
                assert other < one or not other & one, seed


def test_boards_lead_from_the_way_in_to_a_hut_in_the_marsh():
    from nhc.sites.wild import Country, creeks, stilt_hut
    for seed in range(20):
        land = Country(f"h{seed}", random.Random(seed), Biome.MARSH)
        creeks(land)
        assert land.water
        stilt_hut(land)
        hut, = [d for d in land.surface.decor if d.thing == "stilt-hut"]
        boards = {s for d in land.surface.decor if d.thing == "duckboard"
                  for s in covered(d)}
        assert (hut.x, hut.y + 2) in boards
        seen, todo = set(), [(hut.x, hut.y + 2)]
        while todo:
            x, y = at = todo.pop()
            if at in boards and at not in seen:
                seen.add(at)
                todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        assert seen == boards, seed
        assert max(y for _, y in boards) >= land.h - 5


def test_islets_have_the_trees_of_their_land():
    from nhc.sites.wild import Country, hummocks
    for biome, tree in ((Biome.MARSH, "willow"), (Biome.SWAMP, "mangrove")):
        land = Country("i", random.Random(2), biome)
        hummocks(land)
        assert any(d.thing == tree for d in land.surface.decor)
        assert any(p.kind == "grass" and p.relief == "knoll"
                   for p in land.surface.patches)
