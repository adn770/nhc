"""Horses, giants and rings drawn on the ground."""

from __future__ import annotations

import random

import pytest

from nhc.core.actions import _wonders as wonders
from nhc.dungeon.model import Decor
from nhc.entities.registry import EntityRegistry
from nhc.hexcrawl.model import Biome
from nhc.i18n import init, t
from nhc.sites.figures import CUT, PRESSED, draw
from nhc.sites.wild import Country, assemble_wild
from nhc.utils.rng import set_seed

from tests.unit.test_household import Room


@pytest.fixture(autouse=True)
def _ready():
    init("en")
    EntityRegistry.discover_all()
    set_seed(2)


@pytest.mark.parametrize("name", [*CUT, *PRESSED])
def test_each_is_drawn_with_its_own_outline_and_can_be_walked(name):
    from nhc.rendering.ir._fb.FloorIR import FloorIR, FloorIRT
    from nhc.rendering.ir_emitter import build_floor_ir

    for seed in range(5):
        c = Country("t", random.Random(seed), Biome.HILLS)
        assert draw(c, {**CUT, **PRESSED}[name], "snow")
        (patch,) = c.surface.patches
        assert all(c.surface.tile_at(*s).walkable for s in patch.squares)
        assert 0 <= patch.shape.bounds[0] and patch.shape.bounds[2] <= c.w
        (heart,) = [d for d in c.surface.decor if d.thing == "glyph"]
        assert c.surface.tile_at(heart.x, heart.y).walkable
    ir = FloorIRT.InitFromObj(
        FloorIR.GetRootAs(bytes(build_floor_ir(c.surface, seed=1)), 0))
    drawn = [r for r in ir.regions if r.id.decode().startswith("ground.0")]
    assert drawn and any(len(r.outline.vertices) > 20 for r in drawn)


def test_neither_water_nor_road_goes_under_one():
    for seed in range(12):
        c = Country("t", random.Random(seed), Biome.HILLS)
        c.river()
        c.road()
        wet, way = set(c.water), set(c.way)
        if draw(c, CUT["serpent"], "snow"):
            assert not c.surface.patches[-1].squares & (wet | way)
        assert c.water == wet and c.way == way


def test_some_of_the_hills_have_one():
    n = sum(any(p.shape is not None for p in assemble_wild(
        "t", random.Random(s), biome=Biome.HILLS).surface.patches)
        for s in range(60))
    assert 3 <= n <= 25


@pytest.mark.parametrize("luck, said", [
    (20, "wish_gift"), (12, "wish_luck"), (2, "wish_wind")])
def test_one_can_make_a_wish_at_its_heart(luck, said, monkeypatch):
    monkeypatch.setattr(wonders, "d20", lambda: luck)
    room = Room()
    room.level.decor = [Decor("glyph", 3, 3)]
    assert any(t(f"wonder.{said}").split("{")[0] in line
               for line in room.search())
    assert room.level.decor[0].used
    if said == "wish_luck":
        assert room.of("StatusEffect").blessed >= wonders.LUCK


def test_a_figure_on_a_green_hill_is_cut_down_to_chalk() -> None:
    from nhc.hexcrawl.model import Biome, MinorFeatureType
    from nhc.sites.landmarks import assemble_landmark

    for biome, ground in ((Biome.HILLS, "chalk"), (Biome.DRYLANDS, "sand"),
                          (Biome.ICELANDS, "gravel")):
        site = assemble_landmark(
            "f", random.Random(3), feature=MinorFeatureType.HILL_FIGURE,
            biome=biome)
        assert ground in {p.kind for p in site.surface.patches}
        assert "snow" not in {p.kind for p in site.surface.patches
                              if not p.relief}
