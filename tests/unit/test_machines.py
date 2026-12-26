"""Engines, gates, screens, boulders: what waits to be set going."""

from __future__ import annotations

import pytest

from nhc.core.actions import _machines as eng
from nhc.core.actions._spot import Spot
from nhc.entities.components import StatusEffect
from nhc.entities.registry import EntityRegistry
from nhc.hexcrawl.coords import HexCoord
from nhc.hexcrawl.model import HexFeatureType
from nhc.i18n import init, t
from nhc.rendering.things import THINGS
from nhc.utils.rng import set_seed
from nhc.utils.spatial import chebyshev

from tests.unit.test_household import Room
from tests.unit.test_outdoors import _world


@pytest.fixture(autouse=True)
def _ready():
    init("en")
    EntityRegistry.discover_all()
    set_seed(3)


def rolls(monkeypatch, value):
    monkeypatch.setattr(eng, "d20", lambda: value)


def work(room, thing, hex_world=None):
    return eng.WORKS[THINGS[thing].use](Spot(
        room.world, room.level, room.hero, thing, 4, 3, None, hex_world))


def test_every_work_is_for_some_thing():
    assert set(eng.WORKS) <= {thing.use for thing in THINGS.values()}


def test_no_table_of_works_hides_part_of_another():
    from nhc.core.actions import (
        _countryside, _devices, _fittings, _greenery, _household, _leavings,
        _oddments, _outdoors, _tableware, _traces, _wonders,
    )
    from nhc.core.actions._furniture import FINDS
    seen: set[str] = set(FINDS)
    for module in (_countryside, _devices, _fittings, _greenery, _household,
                   _leavings, _oddments, _outdoors, _tableware, _traces,
                   _wonders, eng):
        assert not seen & set(module.WORKS), module.__name__
        seen |= set(module.WORKS)


def test_a_gate_takes_one_far_off():
    room = Room("teleporter")
    said, spent = work(room, "teleporter")
    pos = room.world.get_component(room.hero, "Position")
    far = [(x, y) for x, y, tile in room.level.iter_world()
           if tile.walkable and chebyshev(4, 3, x, y) >= eng.GATE_FROM]
    assert not spent
    if far:
        assert (pos.x, pos.y) in far
    else:
        assert said == [t("machines.gate_dark")]


def test_an_engine_opens_the_doors(monkeypatch):
    room = Room("great-engine")
    room.level.tile_at(1, 1).feature = "door_secret"
    room.level.tile_at(2, 1).feature = "door_locked"
    rolls(monkeypatch, 1)
    assert not work(room, "great-engine")[1]
    rolls(monkeypatch, 20)
    assert work(room, "great-engine") == ([t("machines.engine_doors")], True)
    assert room.level.tile_at(1, 1).feature == "door_closed"
    assert room.level.tile_at(2, 1).feature == "door_closed"


def test_a_screen_shows_all_the_rooms(monkeypatch):
    rolls(monkeypatch, 15)
    room = Room("wall-screen")
    work(room, "wall-screen")
    assert all(tile.explored for tile in room.level.iter_tiles())


def test_a_boulder_wants_strength_or_a_lever(monkeypatch):
    rolls(monkeypatch, 1)
    assert not work(Room("boulder"), "boulder")[1]
    assert work(Room("boulder", items=("crowbar",)), "boulder")[1]


@pytest.mark.parametrize("thing", ["helm", "billboard"])
def test_some_tell_of_a_far_place(thing):
    hw = _world()
    hw.cells[HexCoord(2, 0)].feature = HexFeatureType.CITY
    said, _ = work(Room(thing), thing, hw)
    assert t("hex.feature.city").lower() in said[0]
    assert HexCoord(2, 0) in hw.revealed


@pytest.mark.parametrize("thing", ["great-engine", "bellows"])
def test_what_hurts_never_kills(monkeypatch, thing):
    rolls(monkeypatch, 1)
    room = Room(thing, hp=1)
    work(room, thing)
    assert room.world.get_component(room.hero, "Health").current == 1


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_each_has_its_words(lang, monkeypatch):
    init(lang)
    for roll in (1, 5, 9, 20):
        rolls(monkeypatch, roll)
        for use in eng.WORKS:
            thing = next(k for k, v in THINGS.items() if v.use == use)
            for items in ((), ("dagger",)):
                said, _ = work(Room(thing, items=items), thing)
                assert said and not any("machines." in s for s in said)
    init("en")


def test_a_plate_opens_what_was_hidden(monkeypatch):
    room = Room("pressure-plate")
    monkeypatch.setattr(eng, "d20", lambda: 20)
    tile = room.level.tile_at(0, 0)
    tile.feature = "door_secret"
    assert room.search() == [t("machines.tread_door")]
    assert tile.feature == "door_closed"


def test_a_fan_clears_the_head(monkeypatch):
    room = Room("fan")
    monkeypatch.setattr(eng, "d20", lambda: 20)
    status = StatusEffect(confused=5)
    room.world.add_component(room.hero, "StatusEffect", status)
    assert room.search() == [t("machines.fan_clears")]
    assert status.confused == 0
