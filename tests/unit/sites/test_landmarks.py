"""The places of the flowers that are more than a stone or a well."""

from __future__ import annotations

import math
import random

import pytest

from nhc.dungeon.model import Terrain
from nhc.dungeon.settle import settle
from nhc.entities.registry import EntityRegistry
from nhc.hexcrawl.model import Biome, MinorFeatureType as Minor
from nhc.rendering.things import FEATURE_THINGS, THINGS
from nhc.sites._skeletons import _squares
from nhc.sites._types import SiteTier
from nhc.sites.landmarks import (
    LANDMARKS, assemble_landmark, landmark_folk,
)

LANDS = [b for b in Biome if b is not Biome.WATER]
every_kind = pytest.mark.parametrize(
    "feature", list(LANDMARKS), ids=[k.value for k in LANDMARKS])


def _site(feature, seed=1, biome=Biome.HILLS, **how):
    return assemble_landmark(
        f"l{seed}", random.Random(seed), feature=feature, biome=biome, **how)


def _reached(level) -> set:
    start = (level.width // 2, level.height - 2)
    assert level.tile_at(*start).walkable
    seen, todo = {start}, [start]
    while todo:
        x, y = todo.pop()
        for at in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            tile = level.tile_at(*at)
            if at not in seen and tile is not None and tile.walkable:
                seen.add(at)
                todo.append(at)
    return seen


@every_kind
@pytest.mark.parametrize("water", ["", "river", "lake"])
def test_one_can_get_to_the_heart_of_it(feature, water):
    for seed, biome in enumerate(LANDS):
        site = _site(feature, seed, biome, water=water, road=seed % 2 == 0)
        level = site.surface
        assert level.tile_at(*site.heart).feature == LANDMARKS[feature].tag
        assert level.tile_at(*site.heart).terrain is not Terrain.WATER
        settle(level)
        reached = _reached(level)
        near = {(site.heart[0] + i, site.heart[1] + j)
                for i in (-1, 0, 1) for j in (-1, 0, 1)}
        assert near & reached, (seed, water)
        for d in level.decor:
            assert d.thing in THINGS and level.in_bounds(d.x, d.y)


@every_kind
def test_no_two_are_alike(feature):
    looks = {tuple((d.thing, d.x, d.y) for d in _site(feature, n).surface.decor)
             for n in range(8)}
    assert len(looks) == 8


@every_kind
def test_there_is_something_to_do_at_the_heart(feature):
    thing, _ = FEATURE_THINGS[LANDMARKS[feature].tag]
    assert THINGS[thing].use


@every_kind
def test_whoever_is_there_stands_on_free_ground(feature):
    EntityRegistry.discover_all()
    mark = LANDMARKS[feature]
    for kind in mark.folk + mark.foes:
        assert EntityRegistry.get_creature(kind)
    met = 0
    for seed in range(25):
        site = _site(feature, seed)
        settle(site.surface)
        there = landmark_folk(site, random.Random(seed), feature)
        met += bool(there)
        entry = (site.surface.width // 2, site.surface.height - 2)
        assert len({at for _, at in there}) == len(there)
        for kind, (x, y) in there:
            assert kind in mark.folk + mark.foes
            tile = site.surface.tile_at(x, y)
            assert tile.walkable and tile.terrain is not Terrain.WATER
            assert max(abs(x - entry[0]), abs(y - entry[1])) > 3
    if mark.folk or mark.foes:
        assert met
    else:
        assert not met


def test_there_are_places_with_friends_and_places_with_foes():
    assert sum(bool(m.folk) for m in LANDMARKS.values()) >= 8
    assert sum(bool(m.foes) for m in LANDMARKS.values()) >= 8


@pytest.mark.parametrize("feature", [
    Minor.WATERMILL, Minor.BEAVER_DAM, Minor.FERRY, Minor.WATERFALL,
    Minor.GOLD_WASHERS, Minor.FISHING_CAMP, Minor.WASHING_PLACE])
def test_what_needs_a_river_stands_by_one(feature):
    for seed in range(12):
        site = _site(feature, seed, Biome.GREENLANDS)
        wet = [(x, y) for x, y, t in site.surface.iter_world()
               if t.terrain is Terrain.WATER]
        assert min(max(abs(x - site.heart[0]), abs(y - site.heart[1]))
                   for x, y in wet) <= 4, seed


def test_a_maze_keeps_one_walking():
    """Its hedges stop one, and the heart is not straight ahead."""
    for seed in range(12):
        site = _site(Minor.LABYRINTH, seed, Biome.GREENLANDS)
        level, (hx, hy) = site.surface, site.heart
        hedge = {(x, y) for x, y, t in level.iter_world() if t.blocked}
        assert len(hedge) > 60
        # Steps from the heart to open country.
        far, edge, seen = 0, {(hx, hy)}, {(hx, hy)}
        while edge and not any(
                max(abs(x - hx), abs(y - hy)) > 9 for x, y in edge):
            edge = {at for x, y in edge
                    for at in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))
                    if at not in seen and level.in_bounds(*at)
                    and level.tile_at(*at).walkable}
            seen |= edge
            far += 1
        assert edge and far >= 14, (seed, far)


def test_an_oasis_has_water_and_palms():
    from nhc.sites._ground import lay_biome_ground
    for seed in range(8):
        level = _site(Minor.OASIS, seed, Biome.SANDLANDS).surface
        lay_biome_ground(level, Biome.SANDLANDS)
        assert any(t.terrain is Terrain.WATER for t in level.iter_tiles())
        assert sum(d.thing == "palm" for d in level.decor) >= 3, seed


def test_a_figure_is_cut_into_the_turf():
    for seed in range(8):
        level = _site(Minor.HILL_FIGURE, seed).surface
        assert any(p.shape is not None for p in level.patches), seed


def test_a_waterfall_is_no_wider_than_its_river():
    """A pond in the same column is no part of it."""
    from nhc.dungeon.placing import covered
    for seed in range(30):
        level = _site(Minor.WATERFALL, seed, Biome.FOREST).surface
        falls = [d for d in level.decor if d.thing == "cascade"]
        assert len(falls) == 1
        for at in covered(falls[0]):
            assert level.tile_at(*at).terrain is Terrain.WATER, seed


def test_no_other_ground_lies_over_a_figure():
    for seed in range(12):
        patches = _site(Minor.HILL_FIGURE, seed).surface.patches
        n = next(i for i, p in enumerate(patches) if p.shape is not None)
        for later in patches[n + 1:]:
            assert not later.squares & patches[n].squares, seed


def _doors(level) -> list:
    from nhc.sites.landmarks import DOORS
    return [d for d in level.decor if d.thing in DOORS.values()]


def test_a_barrow_is_a_mound_with_a_door_in_its_rim():
    for seed in range(12):
        site = _site(Minor.BARROW, seed)
        (mound,) = [d for d in site.surface.decor
                    if d.thing == "barrow-mound"]
        assert (mound.x, mound.y) == site.heart
        assert 0.3 < -mound.dy / mound.size < 0.5


def test_a_field_of_barrows_has_many_of_every_kind():
    kinds = set()
    for seed in range(12):
        site = _site(Minor.BARROW_FIELD, seed, Biome.GREENLANDS,
                     tier=SiteTier.MEDIUM)
        mounds = [d for d in site.surface.decor
                  if d.thing in ("barrow-mound", "fallen-barrow")]
        assert len(mounds) >= 8, seed
        assert len(_doors(site.surface)) == len(mounds) - 1, "and the heart"
        kinds |= {d.thing for d in _doors(site.surface)}
        # None stands on another.
        for i, a in enumerate(mounds):
            for b in mounds[:i]:
                apart = ((a.x - b.x) ** 2
                         + (a.y + a.dy - b.y - b.dy) ** 2) ** 0.5
                assert apart > (a.size + b.size) / 2, seed
    assert len(kinds) == 4


def test_barrows_wear_what_lies_on_their_land():
    for biome, cover in ((Biome.ICELANDS, "snowy-"),
                         (Biome.DEADLANDS, "ashen-")):
        level = _site(Minor.BARROW_FIELD, 2, biome).surface
        mounds = [d.thing for d in level.decor if d.thing.endswith(
            ("barrow-mound", "fallen-barrow"))]
        assert mounds and all(m.startswith(cover) for m in mounds)
        assert not any(p.kind == "meadow" for p in level.patches)
        small = [d.thing for seed in range(8) for d in _site(
            Minor.BARROW_FIELD, seed, biome).surface.decor
            if d.thing.endswith(("turf-door", "grave-mound"))]
        assert set(small) == {cover + "turf-door", cover + "grave-mound"}


def test_barrows_stand_on_a_bare_moor():
    for seed in range(8):
        level = _site(Minor.BARROW_FIELD, seed, Biome.GREENLANDS).surface
        assert not any(t.feature == "tree" for t in level.iter_tiles())
        for m in level.decor:
            if m.thing not in ("barrow-mound", "fallen-barrow"):
                continue
            for x, y, tile in level.iter_world():
                if ((x - m.x) ** 2 + (y - m.y - m.dy) ** 2) ** 0.5 < m.size / 2:
                    assert tile.feature != "bush", seed


def test_the_altar_of_a_drowned_chapel_stands_in_water():
    for seed in range(12):
        site = _site(Minor.DROWNED_CHAPEL, seed, Biome.MARSH)
        x, y = site.heart
        about = [site.surface.tile_at(x + i, y + j)
                 for i in range(-4, 5) for j in range(-4, 5)]
        wet = sum(t is not None and t.terrain is Terrain.WATER
                  for t in about)
        assert wet >= 15, seed


def test_the_scarecrows_look_at_the_one_in_the_middle():
    for seed in range(8):
        site = _site(Minor.SCARECROW_FIELD, seed, Biome.GREENLANDS)
        watchers = [d for d in site.surface.decor
                    if d.thing == "scarecrow" and d.turn]
        assert len(watchers) >= 5, seed
        x, y = site.heart
        for d in watchers:
            away = math.degrees(math.atan2(y - d.y, x - d.x)) - 90
            assert abs(away - d.turn) < 1e-6


def test_a_ship_of_stones_has_a_stem_and_a_stern():
    for seed in range(8):
        site = _site(Minor.STONE_SHIP, seed, Biome.HILLS)
        x, y = site.heart
        tall = [d for d in site.surface.decor
                if d.thing == "monolith" and d.y == y and d.size > 1.6]
        assert {d.x < x for d in tall} == {True, False}, seed


def test_camels_only_go_with_caravans_of_dry_lands():
    for seed in range(8):
        for biome in (Biome.SANDLANDS, Biome.GREENLANDS):
            level = _site(Minor.CARAVAN, seed, biome).surface
            camels = any(d.thing == "camel" for d in level.decor)
            assert camels is (biome is Biome.SANDLANDS), seed


def test_lotus_grows_on_the_water_and_frogs_sit_about_it():
    seen = set()
    for seed in range(10):
        level = _site(Minor.LOTUS_POND, seed, Biome.MARSH).surface
        for d in level.decor:
            if d.thing.startswith("lotus"):
                assert level.tile_at(d.x, d.y).terrain is Terrain.WATER
            seen.add(d.thing)
    assert {"lotus-leaves", "lotus-flower", "frog", "toad",
            "stone-toad"} <= seen


def test_navetas_and_strange_blocks_have_company():
    seen = set()
    for seed in range(20):
        for kind in (Minor.NAVETA, Minor.STRANGE_BLOCKS):
            seen |= {d.thing for d in _site(kind, seed).surface.decor}
    assert {"talayotic-table", "naveta", "carved-block", "stacked-blocks",
            "stone-sphere", "stone-figure", "lizard"} <= seen


def test_no_frogs_in_the_snow():
    for seed in range(10):
        level = _site(Minor.BARROW, seed, Biome.ICELANDS, water="lake").surface
        assert not {d.thing for d in level.decor} & {"frog", "toad", "lizard"}


def test_the_giant_bones_are_one_whole_beast():
    kinds = set()
    for n in range(40):
        site = _site(Minor.GIANT_BONES, n, LANDS[n % len(LANDS)])
        level = site.surface
        great = [d for d in level.decor if d.thing.endswith("-skeleton")]
        assert len(great) == 1, n
        bones = great[0]
        kinds.add(bones.thing)
        assert bones.size >= 4
        # Its skull, to the west of its middle, is at the heart.
        a = math.radians(bones.turn)
        head = (bones.x + bones.dx - 0.4 * bones.size * math.cos(a),
                bones.y + bones.dy - 0.4 * bones.size * math.sin(a))
        assert math.dist(head, site.heart) < 0.01
        # It lies on dry land, and nothing stands on it.
        for x, y in _squares(site.heart, bones.size, bones.turn):
            assert level.tile_at(x, y).terrain is not Terrain.WATER
            assert level.tile_at(x, y).feature not in ("tree", "bush")
    assert kinds == {f"{k}-skeleton" for k in (
        "beast", "serpent", "dragon", "whale")}


def _webbed(n):
    return _site(Minor.WEB_THICKET, n, LANDS[n % len(LANDS)]).surface.decor


def test_the_trees_of_the_spiders_are_tied_to_one_another():
    seen, curtains = set(), 0
    for n in range(12):
        decor = _webbed(n)
        seen |= {d.thing for d in decor}
        trees = [(d.x, d.y) for d in decor if d.thing == "webbed-tree"]
        assert len(trees) >= 4, n
        for d in decor:
            if d.thing != "web-curtain":
                continue
            curtains += 1
            a = math.radians(d.turn)
            for way in (-0.5, 0.5):
                end = (d.x + d.dx + way * d.size * math.cos(a),
                       d.y + d.dy + way * d.size * math.sin(a))
                assert min(math.dist(end, t) for t in trees) < 0.01
    assert curtains >= 24
    assert {"orb-web", "torn-web", "funnel-web", "sheet-web", "cocoon",
            "spider"} <= seen


def test_one_goes_through_between_the_wrapped_trees():
    for n in range(12):
        trees = [(d.x, d.y) for d in _webbed(n) if d.thing == "webbed-tree"]
        for i, a in enumerate(trees):
            assert all(math.dist(a, b) >= 2.5 for b in trees[:i])


@pytest.mark.parametrize("feature, relief", [
    (Minor.QUARRY, {"crag", "hollow"})])
def test_a_quarry_is_cut_into_the_land(feature, relief):
    seen = set()
    for seed in range(12):
        site = _site(feature, seed, Biome.GREENLANDS)
        x, y = site.heart
        near = {p.relief for p in site.surface.patches if any(
            math.dist(s, (x, y)) < 9 for s in p.squares)}
        assert near & relief, seed
        seen |= near & relief
    assert seen == relief


def test_a_colossus_lies_between_its_feet_and_its_head():
    whole = 0
    for seed in range(20):
        site = _site(Minor.FALLEN_COLOSSUS, seed)
        parts = {k: [(d.x, d.y) for d in site.surface.decor if d.thing == k]
                 for k in ("stone-foot", "stone-torso")}
        if len(parts["stone-foot"]) < 2 or not parts["stone-torso"]:
            continue
        whole += 1
        feet = tuple(sum(v) / 2 for v in zip(*parts["stone-foot"]))
        chest, = parts["stone-torso"]
        assert (math.dist(site.heart, chest) + math.dist(chest, feet)
                < math.dist(site.heart, feet) + 1)
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                assert not site.surface.tile_at(
                    chest[0] + i, chest[1] + j).feature
    assert whole > 12


def test_a_battle_leaves_arms_on_the_ground():
    for seed in range(8):
        things = [d.thing for d in _site(Minor.BATTLEFIELD, seed).surface.decor]
        assert things.count("fallen-arms") >= 2


def test_a_star_leaves_a_hole():
    for seed in range(12):
        site = _site(Minor.FALLEN_STAR, seed)
        assert any(p.relief == "hollow" and site.heart in p.squares
                   for p in site.surface.patches), seed


def test_watchposts_are_not_all_whole():
    reliefs, grounds = set(), set()
    for seed in range(20):
        site = _site(Minor.WATCHPOST, seed, Biome.GREENLANDS)
        about = [p for p in site.surface.patches if site.heart in p.squares]
        reliefs |= {p.relief for p in about}
        grounds |= {p.kind for p in about}
    assert "knoll" in reliefs and {"ash", "dirt"} <= grounds


def test_outlaws_choose_their_place():
    """Walls, a rock, a barricade or a thicket about the same tents."""
    about = set()
    for seed in range(24):
        surface = _site(Minor.OUTLAW_CAMP, seed).surface
        things = {d.thing for d in surface.decor}
        assert {"tent", "chest"} <= things
        about |= {k for k in ("stone-wall", "barricade") if k in things}
        about |= {p.relief for p in surface.patches if p.relief == "crag"}
    assert about == {"stone-wall", "barricade", "crag"}


def test_places_stand_on_this_side_of_the_water():
    from nhc.sites.places import begin
    for seed in range(20):
        land = begin(f"b{seed}", random.Random(seed), Biome.HILLS,
                     SiteTier.SMALL, False, "river", "wilderness")
        assert land.room_for(4) in land.ashore()


def test_the_river_comes_to_the_wheel_of_a_mill():
    fed = 0
    for seed in range(12):
        site = assemble_landmark(
            f"mill{seed}", random.Random(seed), feature=Minor.WATERMILL)
        x, y = site.heart
        fed += site.surface.tile_at(x + 2, y).terrain is Terrain.WATER
    assert fed >= 11
