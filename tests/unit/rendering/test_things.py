"""The registry of things, and the decor a level places from it."""

from __future__ import annotations

import io
import random

import nhc_render
import pytest
from PIL import Image, ImageChops

from nhc.dungeon.model import (
    Decor, Level, Rect, Room, SurfaceType, Terrain, Tile,
)
from nhc.hexcrawl.model import Biome, HexFeatureType, MinorFeatureType
from nhc.rendering._ir_helpers import CELL, PADDING
from nhc.rendering.ir._fb.FixtureKind import FixtureKind
from nhc.rendering.ir._fb.FloorIR import FloorIR, FloorIRT
from nhc.rendering.ir._fb.Op import Op
from nhc.rendering.ir_emitter import build_floor_ir
from nhc.rendering.things import (
    FEATURE_THINGS, GROUPS, THINGS, quarter_turns,
)
from nhc.sites.campsite import assemble_campsite
from nhc.sites.clearing import assemble_clearing
from nhc.sites.den import assemble_den
from nhc.sites.graveyard import assemble_graveyard
from nhc.sites.sacred import assemble_sacred
from nhc.sites.wayside import assemble_wayside


def _room() -> Level:
    level = Level.create_empty("t", "t", 1, 11, 11)
    for x in range(1, 10):
        for y in range(1, 10):
            level.set_tile(x, y, Tile(Terrain.FLOOR))
    level.rooms = [Room(id="r", rect=Rect(1, 1, 9, 9))]
    return level


def _image(level: Level, **kw) -> Image.Image:
    png = nhc_render.ir_to_png(bytes(build_floor_ir(level, seed=5, **kw)))
    return Image.open(io.BytesIO(png)).convert("RGB")


def _tiles_changed(level: Level) -> set[tuple[int, int]]:
    """Tiles whose pixels differ from the same level undecorated."""
    with_decor = _image(level)
    decor, level.decor = level.decor, []
    without = _image(level)
    level.decor = decor
    a, b = with_decor.load(), without.load()
    return {((x - PADDING) // CELL, (y - PADDING) // CELL)
            for x in range(with_decor.width)
            for y in range(with_decor.height) if a[x, y] != b[x, y]}


@pytest.mark.parametrize("thing", sorted(THINGS))
def test_everything_in_the_registry_is_drawn(thing):
    level = _room()
    level.decor = [Decor(thing, 5, 5)]
    assert (5, 5) in _tiles_changed(level)


@pytest.mark.parametrize("thing", sorted(set(THINGS) - {
    "daylight", "stained-light", "roof-moss"}))
def test_everything_shows_in_black_and_white(thing):
    """Pale paint without an outline is lost on paper, as light and
    moss are meant to be."""
    def printed(decor):
        level = _room()
        level.rooms[0].wear = ()
        level.metadata.litter = "none"
        level.decor = decor
        return Image.open(io.BytesIO(nhc_render.ir_to_png(
            bytes(build_floor_ir(level, seed=5)), ink=True))).convert("L")
    marks = ImageChops.difference(
        printed([]), printed([Decor(thing, 5, 5)])).histogram()
    assert sum(marks[90:]) >= 40


def test_bones_and_stones_keep_off_placed_things():
    level = _room()
    level.decor = [Decor("rug", x, y)
                   for x in range(1, 10) for y in range(1, 10)]
    for seed in range(4):
        fir = FloorIR.GetRootAs(bytes(build_floor_ir(level, seed=seed)), 0)
        kinds = {o.op.kind for o in FloorIRT.InitFromObj(fir).ops
                 if o.opType == Op.FixtureOp}
        assert kinds == {THINGS["rug"].kind}


def test_names_come_in_the_three_languages():
    for thing in THINGS.values():
        assert set(thing.names) == {"en", "ca", "es"}, thing.id


def test_a_thing_turns():
    looks = set()
    for facing in ("south", "west", "north", "east"):
        level = _room()
        level.decor = [Decor("throne", 5, 5, facing=facing)]
        looks.add(_image(level).tobytes())
    assert len(looks) == 4
    assert quarter_turns(THINGS["statue"], "north") == 0


def test_a_thing_grows_and_shifts():
    level = _room()
    level.decor = [Decor("altar", 5, 5, size=3)]
    assert {(4, 5), (6, 5)} <= _tiles_changed(level)
    level.decor = [Decor("barrel", 5, 5, dx=1.0)]
    assert _tiles_changed(level) == {(6, 5)}


def _ink_box(level: Level) -> tuple[float, float, float, float]:
    """What the decor covers, in squares from the level's corner."""
    with_decor = _image(level)
    decor, level.decor = level.decor, []
    box = ImageChops.difference(with_decor, _image(level)).getbbox()
    level.decor = decor
    return tuple((v - PADDING) / CELL for v in box)


def test_a_big_thing_between_two_squares_stays_between_them():
    for size in (1.0, 2.0, 3.0):
        level = _room()
        level.decor = [Decor("statue", 5, 5, size=size, dx=0.5)]
        x0, _, x1, _ = _ink_box(level)
        assert (x0 + x1) / 2 == pytest.approx(6.0, abs=0.06)


@pytest.mark.parametrize("thing, span", [
    ("fountain", 2), ("square-fountain", 2), ("large-fountain", 3),
    ("large-square-fountain", 3), ("cross-fountain", 3)])
def test_a_fountain_stands_about_its_middle(thing, span):
    assert THINGS[thing].span == span
    for size in (1.0, 1.5):
        level = _room()
        level.decor = [Decor(thing, 5, 5, size=size)]
        x0, y0, x1, y1 = _ink_box(level)
        assert (x0 + x1) / 2 == pytest.approx(5.5, abs=0.06)
        assert (y0 + y1) / 2 == pytest.approx(5.5, abs=0.06)


def test_a_thing_can_be_long_and_deep():
    level = _room()
    level.decor = [Decor("table", 5, 5, long=3)]
    x0, y0, x1, y1 = _ink_box(level)
    assert x1 - x0 == pytest.approx(2.9, abs=0.15)
    assert y1 - y0 < 1
    level.decor = [Decor("table", 5, 5, long=3, facing="west")]
    x0, y0, x1, y1 = _ink_box(level)
    assert x1 - x0 < 1 and y1 - y0 > 2.7
    level.decor = [Decor("rug", 5, 5, long=3, deep=5)]
    x0, y0, x1, y1 = _ink_box(level)
    assert x1 - x0 > 2.7 and y1 - y0 > 4.5


@pytest.mark.parametrize(
    "thing", sorted(t.id for t in THINGS.values() if t.grows))
def test_what_can_be_long_is_drawn_long(thing):
    level = _room()
    level.decor = [Decor(thing, 5, 5, long=3)]
    assert {(4, 5), (5, 5), (6, 5)} <= _tiles_changed(level)


def test_flat_things_lie_under_the_rest():
    tables = [Decor("table", 5, 5, size=1.5)]
    rug = [Decor("rug", 5, 5, long=3, deep=3)]
    a, b = _room(), _room()
    a.decor, b.decor = tables + rug, rug + tables
    assert _image(a).tobytes() == _image(b).tobytes()


def test_the_painter_and_the_registry_agree_on_the_props():
    """Props are known by their place in the painter's table."""
    from nhc.rendering.things import PROPS
    assert list(PROPS) == nhc_render.prop_names()
    assert set(PROPS) <= set(THINGS)


def test_everything_has_a_group_and_names_of_its_own():
    grouped = [t for things in GROUPS.values() for t in things]
    assert sorted(grouped) == sorted(THINGS)
    for lang in ("en", "ca", "es"):
        names = [t.names[lang] for t in THINGS.values()]
        twice = {n for n in names if names.count(n) > 1}
        assert not twice, lang


def test_unknown_things_are_refused():
    level = _room()
    level.decor = [Decor("spaceship", 5, 5)]
    with pytest.raises(KeyError, match="spaceship"):
        build_floor_ir(level, seed=5)


def _green_share(image: Image.Image) -> float:
    green = sum(1 for r, g, b in image.getdata() if g > r and g > b)
    return green / (image.width * image.height)


def _sites():
    r = random.Random
    yield "graveyard", assemble_graveyard("g", r(5))
    yield "campsite", assemble_campsite("c", r(5))
    for f in (MinorFeatureType.SHRINE, MinorFeatureType.CAIRN,
              HexFeatureType.PORTAL, HexFeatureType.CRYSTALS,
              HexFeatureType.WONDER, HexFeatureType.STONES):
        yield f.value, assemble_sacred("s", r(5), feature=f)
    for f in (MinorFeatureType.MUSHROOM_RING, MinorFeatureType.HERB_PATCH,
              MinorFeatureType.HOLLOW_LOG, MinorFeatureType.BONE_PILE):
        yield f.value, assemble_clearing("l", r(5), feature=f)
    for f in (MinorFeatureType.WELL, MinorFeatureType.SIGNPOST):
        yield f.value, assemble_wayside("w", r(5), feature=f)
    yield "den", assemble_den(
        "d", r(5), feature=MinorFeatureType.LAIR, biome=Biome.FOREST)


@pytest.mark.parametrize(
    "site", [pytest.param(s, id=n) for n, s in _sites()])
def test_small_sites_show_their_ground_and_centrepiece(site):
    surface = site.surface
    image = _image(surface, site=site)
    paper = image.getpixel((1, 1))
    painted = sum(p != paper for p in image.getdata())
    assert painted > 0.5 * image.width * image.height, (
        "the ground is not painted")
    assert _green_share(image) > 0.25

    spot = site.heart
    feature = surface.tile_at(*spot).feature
    assert feature in FEATURE_THINGS or feature == "well"
    surface.tile_at(*spot).feature = None
    bare = _image(surface, site=site)
    surface.tile_at(*spot).feature = feature
    assert bare.tobytes() != image.tobytes()


def test_a_graveyard_has_graves_and_a_way_in():
    for seed in range(6):
        site = assemble_graveyard(f"g{seed}", random.Random(seed))
        surface = site.surface
        graves = {(d.x, d.y) for d in surface.decor
                  if d.thing in ("gravestone", "grave-cross", "grave-mound")}
        assert len(graves) >= 6
        entry = (surface.width // 2, surface.height - 2)
        tomb = next((x, y) for x, y, t in surface.iter_world()
                    if t.feature == "tomb_entrance")
        assert entry not in graves and tomb not in graves
        for x, y in graves:
            assert surface.tile_at(x, y).surface_type is SurfaceType.FIELD


def test_decorating_a_site_does_not_move_anything_else():
    """The decor has its own rng: the caller's goes on unchanged."""
    a, b = random.Random(9), random.Random(9)
    assemble_graveyard("one", a)
    assemble_graveyard("two", b)
    assert a.random() == b.random()


def test_stones_keep_off_skulls_and_bones():
    remains = 0
    for seed in range(12):
        level = Level.create_empty("t", "t", 1, 30, 30)
        level.rooms = [Room(id="r", rect=Rect(1, 1, 28, 28))]
        for x, y in level.rooms[0].floor_tiles():
            level.set_tile(x, y, Tile(Terrain.FLOOR))
        level.metadata.theme = "crypt"
        fir = FloorIR.GetRootAs(bytes(build_floor_ir(level, seed=seed)), 0)
        lying = {FixtureKind.LooseStone: set(), FixtureKind.Skull: set(),
                 FixtureKind.Bone: set()}
        for o in FloorIRT.InitFromObj(fir).ops:
            if o.opType == Op.FixtureOp and o.op.kind in lying:
                lying[o.op.kind] |= {(a.x, a.y) for a in o.op.anchors}
        dead = lying[FixtureKind.Skull] | lying[FixtureKind.Bone]
        remains += len(dead)
        assert not dead & lying[FixtureKind.LooseStone]
    assert remains > 100
