"""The registry of things, and the decor a level places from it."""

from __future__ import annotations

import io
import random

import nhc_render
import pytest
from PIL import Image

from nhc.dungeon.model import (
    Decor, Level, Rect, Room, SurfaceType, Terrain, Tile,
)
from nhc.hexcrawl.model import Biome, HexFeatureType, MinorFeatureType
from nhc.rendering._ir_helpers import CELL, PADDING
from nhc.rendering.ir._fb.FloorIR import FloorIR, FloorIRT
from nhc.rendering.ir._fb.Op import Op
from nhc.rendering.ir_emitter import build_floor_ir
from nhc.rendering.things import FEATURE_THINGS, THINGS, quarter_turns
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


def test_unknown_things_are_refused():
    level = _room()
    level.decor = [Decor("sofa", 5, 5)]
    with pytest.raises(KeyError, match="sofa"):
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
    assert _green_share(image) > 0.4, "the ground is not painted"

    spot = next((x, y) for x, y, t in surface.iter_world() if t.feature)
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
                  if d.thing in ("gravestone", "grave-cross")}
        assert len(graves) >= 8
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
