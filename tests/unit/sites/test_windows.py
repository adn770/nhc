"""Windows, the light through them, and temples that are a cross."""

from __future__ import annotations

import random

import pytest

from nhc.dungeon.model import CircleShape, CrossShape
from nhc.dungeon.placing import covered
from nhc.rendering.things import THINGS
from nhc.sites._site import assemble_site

WINDOWS = ("window", "stained-window")
OUT = {"south": (0, -1), "north": (0, 1), "west": (1, 0), "east": (-1, 0)}


def _sites(kind, seeds=range(8)):
    return [assemble_site(kind, f"w{s}", random.Random(s)) for s in seeds]


@pytest.mark.parametrize("kind", ["cottage", "farm", "mansion", "keep",
                                  "temple", "town"])
def test_windows_look_out(kind):
    seen = 0
    for site in _sites(kind, range(4)):
        built = {s for b in site.buildings
                 for s in b.base_shape.floor_tiles(b.base_rect)}
        for building in site.buildings:
            for floor in building.floors:
                for d in floor.decor:
                    if d.thing not in WINDOWS:
                        continue
                    seen += 1
                    dx, dy = OUT[d.facing]
                    assert (d.x, d.y) in built
                    assert (d.x + dx, d.y + dy) not in built
                    tile = floor.tile_at(d.x, d.y)
                    assert "door" not in (tile.feature or "")
    assert seen


def test_no_window_behind_the_furniture():
    for site in _sites("mansion"):
        for floor in (f for b in site.buildings for f in b.floors):
            things = {s for d in floor.decor if d.thing not in WINDOWS
                      and not THINGS[d.thing].flat for s in covered(d)}
            assert not things & {(d.x, d.y) for d in floor.decor
                                 if d.thing in WINDOWS}


def test_no_windows_in_a_ruin_or_a_round_tower():
    for site in [*_sites("ruin"), *_sites("tower")]:
        for b in site.buildings:
            if site.kind == "ruin" or isinstance(b.base_shape, CircleShape):
                assert not any(d.thing in WINDOWS
                               for f in b.floors for d in f.decor)


def test_temples_have_stained_glass():
    things = {d.thing for site in _sites("temple") for b in site.buildings
              for f in b.floors for d in f.decor}
    assert {"stained-window", "stained-light"} <= things
    assert "window" not in things


def test_a_temple_that_is_a_cross_is_furnished_as_one():
    found = 0
    for site in _sites("temple", range(40)):
        b = site.buildings[0]
        room = b.floors[0].rooms[0]
        if not isinstance(room.shape, CrossShape):
            continue
        found += 1
        own, decor = room.floor_tiles(), b.floors[0].decor
        assert all(s in own for d in decor for s in covered(d))
        pews = [d for d in decor if d.thing == "bench"]
        assert len(pews) >= 2
        assert all(d.facing == "north" for d in pews)
        assert any(d.thing == "round-rug" for d in decor)
    assert found
