"""Fields, paths and the ground of each land, and what stands on it."""

from __future__ import annotations

import io
import random
from types import SimpleNamespace

import nhc_render
import pytest
from PIL import Image

from nhc.dungeon.model import (
    GroundPatch, Level, Rect, Room, SurfaceType, Terrain, Tile,
)
from nhc.hexcrawl.model import Biome, MinorFeatureType
from nhc.rendering._ir_helpers import CELL, PADDING
from nhc.rendering.emit.fixture import emit_fixtures
from nhc.rendering.ir._fb.FixtureKind import FixtureKind
from nhc.rendering.ir_emitter import build_floor_ir
from nhc.rendering.surfaces import FLOORS, GROUNDS, find_ground
from nhc.rendering.things import THINGS
from nhc.sites._ground import BIOME_GROUND, cultivate, fence_round
from nhc.sites._interiors import INTERIORS
from nhc.sites._site import SITE_KINDS, assemble_site
from nhc.sites.farm import assemble_farm
from nhc.sites.graveyard import assemble_graveyard
from nhc.sites.orchard import assemble_orchard


def _field(w: int = 30, h: int = 24) -> Level:
    level = Level.create_empty("f", "f", 0, w, h)
    for x in range(w):
        for y in range(h):
            level.set_tile(x, y, Tile(
                Terrain.GRASS, surface_type=SurfaceType.FIELD))
    level.metadata.prerevealed = True
    return level


def _image(level: Level, site=None, **kw) -> Image.Image:
    return Image.open(io.BytesIO(nhc_render.ir_to_png(bytes(
        build_floor_ir(level, seed=3, site=site)), **kw))).convert("RGB")


def _square(image: Image.Image, x: int, y: int) -> bytes:
    at = (x * CELL + PADDING, y * CELL + PADDING)
    return image.crop((*at, at[0] + CELL, at[1] + CELL)).tobytes()


def test_every_ground_looks_its_own():
    seen = set()
    for kind in GROUNDS:
        level = _field(12, 10)
        level.patches = [GroundPatch(
            kind, {(x, y) for x in range(3, 9) for y in range(2, 8)})]
        seen.add(_square(_image(level), 5, 4))
    assert len(seen) == len(GROUNDS)


def test_grounds_are_floors_with_names_of_their_own():
    assert set(GROUNDS) <= set(FLOORS)
    words = [w for names in GROUNDS.values() for w in names]
    for kind, names in GROUNDS.items():
        for word in (kind, *names):
            assert find_ground(word) == kind
    assert not set(words) & set(THINGS)
    assert find_ground("altar") == ""


def test_rows_run_either_way():
    def drawn(upright):
        level = _field(12, 10)
        level.patches = [GroundPatch(
            "ploughed", {(x, y) for x in range(3, 9) for y in range(2, 8)},
            upright)]
        return _square(_image(level), 5, 4)
    assert drawn(False) != drawn(True)


def test_a_patch_keeps_to_its_squares():
    level = _field(12, 10)
    plain = _image(level)
    level.patches = [GroundPatch(
        "wheat", {(x, y) for x in range(3, 9) for y in range(2, 8)})]
    tilled = _image(level)
    changed = {(x, y) for x in range(12) for y in range(10)
               if _square(plain, x, y) != _square(tilled, x, y)}
    assert changed == {(x, y) for x in range(3, 9) for y in range(2, 8)}


def test_fields_keep_off_everything():
    for seed in range(12):
        site = assemble_farm(f"farm{seed}", random.Random(seed))
        surface = site.surface
        fields = [p for p in surface.patches if p.kind != "dirt"]
        assert fields, f"seed {seed}: a farm has fields"
        tilled = [s for p in fields for s in p.squares]
        assert len(tilled) == len(set(tilled)), "fields overlap"
        doors = set(site.building_doors)
        for x, y in tilled:
            tile = surface.tile_at(x, y)
            assert tile.terrain is Terrain.GRASS
            assert tile.surface_type is SurfaceType.FIELD
            assert tile.feature is None
            assert all(abs(x - dx) > 1 or abs(y - dy) > 1
                       for dx, dy in doors)


def test_tilling_is_the_same_each_time_and_moves_nothing_else():
    one, two = _field(), _field()
    a = cultivate(one, "x", share=0.5, at_most=4)
    b = cultivate(two, "x", share=0.5, at_most=4)
    assert a == b and one.patches == two.patches and one.decor == two.decor
    assert 2 <= len(a) <= 4


def test_small_settlements_till_the_land_where_anything_grows():
    for size in ("hamlet", "village"):
        site = assemble_site("town", "t", random.Random(2), size_class=size,
                             biome=Biome.GREENLANDS)
        assert len(site.surface.patches) >= 2, size
    icy = assemble_site("town", "t", random.Random(2), size_class="hamlet",
                        biome=Biome.ICELANDS)
    assert not icy.surface.patches


def test_the_ground_is_that_of_the_land():
    seen = set()
    for biome in (Biome.GREENLANDS, Biome.SANDLANDS, Biome.ICELANDS,
                  Biome.DEADLANDS, Biome.MARSH, Biome.DRYLANDS):
        site = assemble_site("cottage", "c", random.Random(1), biome=biome)
        assert site.surface.metadata.ground == BIOME_GROUND.get(biome, "")
        seen.add(_square(_image(site.surface, site), 1, 1))
    assert len(seen) == 6


def test_a_fence_goes_round_and_opens_once():
    level = _field()
    fence_round(level, Rect(4, 4, 11, 7), gap="south", gap_at=9)
    sides = {"flat": 0, "upright": 0}
    for piece in level.decor:
        assert piece.thing == "fence" and 1 <= piece.long <= 8
        sides["upright" if piece.facing else "flat"] += piece.long
    assert sides == {"flat": 11 + 11 - 1, "upright": 7 + 7}


def test_an_orchard_is_planted_in_rows():
    site = assemble_orchard("o", random.Random(4))
    (meadow,) = [p for p in site.surface.patches if site.heart in p.squares]
    trees = {(x, y) for x, y, t in site.surface.iter_world()
             if t.feature == "tree" and (x, y) in meadow.squares}
    assert len(trees) >= 12
    assert len({x % 3 for x, _ in trees}) == 1
    assert len({y % 3 for _, y in trees}) == 1
    assert not trees & {(d.x, d.y) for d in site.surface.decor}


def test_a_graveyard_is_walled_with_a_path_to_the_tomb():
    surface = assemble_graveyard("g", random.Random(4)).surface
    (path,) = [p for p in surface.patches
               if p.kind == "gravel" and not p.soft]
    gate = max(path.squares, key=lambda s: s[1])
    walls = [d for d in surface.decor
             if d.thing in ("stone-wall", "fence", "hedge")]
    assert walls and not any(
        d.y == gate[1] and abs(d.x + d.dx - gate[0]) < d.long / 2
        for d in walls if not d.facing)


def test_a_ruin_is_open_to_the_sky():
    site = assemble_site("ruin", "r", random.Random(1), biome=Biome.FOREST)
    (building,) = site.buildings
    assert building.roofless
    open_ = _image(site.surface, site)
    building.roofless = False
    assert _image(site.surface, site).tobytes() != open_.tobytes()


@pytest.mark.parametrize("kind", SITE_KINDS)
def test_buildings_are_furnished(kind):
    site = assemble_site(kind, "s", random.Random(3))
    furnished = 0
    for building in site.buildings:
        for floor in building.floors:
            inside = building.base_shape.floor_tiles(building.base_rect)
            taken = {(e.x, e.y) for e in floor.entities}
            for d in floor.decor:
                assert (d.x, d.y) in inside and (d.x, d.y) not in taken
                assert not floor.tile_at(d.x, d.y).feature
            furnished += bool(floor.decor)
    assert furnished >= len(site.buildings) * 0.7


def test_every_interior_is_furniture_that_exists():
    from nhc.dungeon.furnish import FURNISHINGS
    for floors in INTERIORS.values():
        assert {k for floor in floors for k in floor} <= set(FURNISHINGS)


def test_a_round_building_is_drawn_round():
    """Its rooms know only their bounding boxes, which stick out."""
    for seed in range(30):
        site = assemble_site("tower", f"t{seed}", random.Random(seed))
        (tower,) = site.buildings
        if tower.base_shape.type_name in ("circle", "octagon"):
            break
    image = _image(tower.ground, site)
    r = tower.base_rect
    paper = image.getpixel((2, 2))
    corner = ((r.x * CELL) + PADDING + 3, (r.y * CELL) + PADDING + 3)
    assert image.getpixel(corner) == paper
    middle = image.getpixel((
        int((r.x + r.width / 2) * CELL) + PADDING + 9,
        int((r.y + r.height / 2) * CELL) + PADDING + 9))
    assert middle != paper


def test_sizes_of_rooms_do_not_matter_to_tiny_ones():
    from nhc.dungeon.furnish import furnish_room
    level = Level.create_empty("t", "t", 1, 5, 5)
    level.rooms = [Room(id="1", rect=Rect(1, 1, 3, 3))]
    assert furnish_room(
        level, level.rooms[0], "kitchen", random.Random(1)) == []


def test_furniture_does_not_reach_over_doors_or_stairs():
    from nhc.dungeon.placing import spread
    for seed in range(25):
        kind = ("farm", "tower", "mansion", "cottage")[seed % 4]
        site = assemble_site(kind, f"s{seed}", random.Random(seed))
        for building in site.buildings:
            for floor in building.floors:
                ways = {(x, y) for x, y, t in floor.iter_world()
                        if t.feature}
                for d in floor.decor:
                    if d.size > 1:
                        assert not spread(d) & ways, (kind, seed, d)


def test_the_wall_of_a_ruin_has_fallen_in_places():
    site = assemble_site("ruin", "r", random.Random(1))
    wall = site.enclosure
    assert len(wall.gaps) >= 3
    whole = _image(site.surface, site)
    wall.gaps, gaps = [], wall.gaps
    assert _image(site.surface, site).tobytes() != whole.tobytes()
    assert all(0 < t < 1 for _, t, _ in gaps)


def test_a_path_leads_from_the_door_to_the_edge():
    for kind in ("farm", "cottage", "tower"):
        found = 0
        for seed in range(6):
            site = assemble_site(kind, f"p{seed}", random.Random(seed))
            surface, door = site.surface, next(iter(site.building_doors))
            paths = [p for p in surface.patches if p.kind == "dirt"]
            if not paths:
                continue        # hemmed in by trees
            found += 1
            assert door in paths[0].squares
            assert any(x in (0, surface.width - 1)
                       or y in (0, surface.height - 1)
                       for x, y in paths[0].squares)
            assert not any(surface.tile_at(*s).feature in ("tree", "bush")
                           for s in paths[0].squares)
        assert found >= 5, kind


def test_a_path_keeps_its_width():
    level = _field(16, 10)
    plain = _image(level)
    path = {(x, 5) for x in range(1, 15)}
    level.patches = [GroundPatch("dirt", path, soft=True)]
    trodden = _image(level)
    for x, y in path:
        at = (x * CELL + PADDING + 16, y * CELL + PADDING + 3)
        assert plain.getpixel(at) != trodden.getpixel(at), (x, y)


def test_a_road_goes_by_the_wayside():
    from nhc.sites.wayside import assemble_wayside
    for seed in range(8):
        surface = assemble_wayside(
            "w", random.Random(seed),
            feature=MinorFeatureType.SIGNPOST).surface
        road = next(p for p in surface.patches if p.kind == "dirt")
        assert (surface.width // 2, surface.height - 1) in road.squares
        assert any(x in (0, surface.width - 1) or y == 0
                   for x, y in road.squares)
        assert not road.squares & {(d.x, d.y) for d in surface.decor}
        assert not any(surface.tile_at(*s).feature for s in road.squares)


def test_camps_and_dens_have_trampled_earth():
    from nhc.sites.campsite import assemble_campsite
    from nhc.sites.den import assemble_den
    for site in (
        assemble_campsite("c", random.Random(2)),
        assemble_den("d", random.Random(2), biome=Biome.FOREST,
                     feature=MinorFeatureType.LAIR)):
        assert any(p.kind in ("mud", "dirt", "sand")
                   and site.heart in p.squares
                   for p in site.surface.patches)


def test_a_walk_does_not_lie_on_the_paving():
    for seed in range(6):
        surface = assemble_site("temple", f"w{seed}",
                                random.Random(seed)).surface
        for walk in surface.patches:
            assert walk.kind == "gravel"
            assert all(surface.tile_at(*s).terrain is Terrain.GRASS
                       for s in walk.squares)


def test_the_smallest_farm_has_a_field_too():
    from nhc.sites._types import SiteTier
    tilled = 0
    for seed in range(20):
        surface = assemble_farm(
            "s", random.Random(seed), tier=SiteTier.TINY).surface
        tilled += any(p.kind != "dirt" for p in surface.patches)
        for x, y in (q for p in surface.patches for q in p.squares):
            assert surface.tile_at(x, y).terrain is Terrain.GRASS
        assert sum(d.thing == "scarecrow" for d in surface.decor) <= 1
    assert tilled >= 17


def test_trees_are_those_of_the_land():
    looks = set()
    for biome in (Biome.GREENLANDS, Biome.SANDLANDS, Biome.ICELANDS,
                  Biome.DEADLANDS):
        surface = assemble_site(
            "cottage", "t", random.Random(6), biome=biome).surface
        assert any(t.feature == "tree" for t in surface.iter_tiles())
        assert surface.metadata.trees in ("", *THINGS)
        looks.add(surface.metadata.trees)
    assert len(looks) == 4


def test_no_green_bush_grows_in_snow_or_ash() -> None:

    for biome, green in ((Biome.GREENLANDS, True), (Biome.ICELANDS, False),
                         (Biome.DEADLANDS, False)):
        site = assemble_site("cottage", "t", random.Random(6), biome=biome)
        level = site.surface
        level.tile_at(2, 2).feature = "bush"
        kinds = {op.op.kind for op in emit_fixtures(
            SimpleNamespace(ctx=SimpleNamespace(level=level, seed=3)))}
        assert (FixtureKind.Bush in kinds) is green, biome


def test_deserts_have_fewer_trees():
    def trees(biome):
        surface = assemble_site("town", "t", random.Random(3),
                                size_class="hamlet", biome=biome).surface
        return sum(t.feature == "tree" for t in surface.iter_tiles())
    assert trees(Biome.SANDLANDS) < trees(Biome.FOREST) / 3


def test_bones_and_herbs_lie_about():
    from nhc.sites.clearing import assemble_clearing
    for feature, thing in ((MinorFeatureType.BONE_PILE, "bones"),
                           (MinorFeatureType.HERB_PATCH, "flowers")):
        surface = assemble_clearing(
            "c", random.Random(2), feature=feature).surface
        assert sum(d.thing == thing for d in surface.decor) >= 4
        places = [(d.x, d.y) for d in surface.decor]
        assert len(places) == len(set(places))


def test_a_nest_is_not_a_burrow():
    from nhc.sites.den import assemble_den
    for feature, has in ((MinorFeatureType.NEST, True),
                         (MinorFeatureType.BURROW, False)):
        surface = assemble_den("d", random.Random(2), biome=Biome.FOREST,
                               feature=feature).surface
        assert any(d.thing == "nest" for d in surface.decor) is has


def test_town_furniture_leaves_the_doors_between_houses_free():
    """Those doors are the last thing a town gets."""
    from nhc.dungeon.placing import covered
    for seed in (100, 101, 102):
        site = assemble_site("town", f"y{seed}", random.Random(seed),
                             size_class="town")
        assert any(b.ground.decor for b in site.buildings)
        for building in site.buildings:
            for floor in building.floors:
                ways = {(x, y) for x, y, t in floor.iter_world()
                        if t.feature}
                for d in floor.decor:
                    assert not covered(d) & ways, (seed, building.id, d)


def test_houses_have_trades_of_many_kinds():
    from nhc.sites._interiors import TRADES
    made_by = {"bakery": "dough-table", "butchery": "chopping-block",
               "pottery": "potters-wheel", "tannery": "tanning-frame",
               "weaving": "loom"}
    assert set(made_by) < set(TRADES)
    seen = set()
    for seed in range(30):
        site = assemble_site("town", f"trade{seed}", random.Random(seed))
        for building in site.buildings:
            things = {d.thing for f in building.floors for d in f.decor}
            seen |= {k for k, thing in made_by.items() if thing in things}
    assert seen == set(made_by)


def test_a_house_of_one_room_has_a_bed_and_a_fire():
    from nhc.sites._interiors import furnish_building
    seen = 0
    for seed in range(12):
        site = assemble_site("town", f"one{seed}", random.Random(seed))
        for building in site.buildings:
            if len(building.floors) > 1 or len(building.ground.rooms) > 1:
                continue
            building.ground.decor = []
            furnish_building(building, "residential")
            things = {d.thing for d in building.ground.decor}
            assert {"bed", "hearth"} <= things, building.id
            seen += 1
    assert seen
