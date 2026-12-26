"""Ploughs, kennels, curtains and other things that seem to do nothing."""

from __future__ import annotations

import pytest

from nhc.core.actions import _oddments as odd
from nhc.core.actions._spot import Spot
from nhc.entities.components import Health
from nhc.entities.registry import EntityRegistry
from nhc.hexcrawl.coords import HexCoord
from nhc.hexcrawl.model import HexFeatureType
from nhc.i18n import init, t
from nhc.rendering.things import THINGS
from nhc.utils.rng import set_seed

from tests.unit.test_household import Room
from tests.unit.test_outdoors import _world


@pytest.fixture(autouse=True)
def _ready():
    init("en")
    EntityRegistry.discover_all()
    set_seed(3)


def rolls(monkeypatch, value):
    monkeypatch.setattr(odd, "d20", lambda: value)


def work(room, thing, hex_world=None):
    return odd.WORKS[THINGS[thing].use](Spot(
        room.world, room.level, room.hero, thing, 4, 3, None, hex_world))


def others(room):
    return [e for e, _, _ in room.world.query("AI", "Position")]


def test_every_work_is_for_some_thing():
    assert set(odd.WORKS) <= {thing.use for thing in THINGS.values()}


@pytest.mark.parametrize("thing", [
    "cradle", "kennel", "curtain", "screen", "dead-tree", "vent"])
def test_somebody_may_be_in_there(monkeypatch, thing):
    rolls(monkeypatch, 1)
    room = Room(thing)
    assert work(room, thing)[1] and len(others(room)) == 1
    rolls(monkeypatch, 15)
    quiet = Room(thing)
    assert work(quiet, thing)[1] and not others(quiet)


@pytest.mark.parametrize("thing", ["plough", "millstone"])
def test_what_is_heavy_may_be_tried_again(monkeypatch, thing):
    rolls(monkeypatch, 1)
    assert not work(Room(thing), thing)[1]
    rolls(monkeypatch, 20)
    assert work(Room(thing), thing)[1]


def test_a_crowbar_lifts_a_millstone(monkeypatch):
    rolls(monkeypatch, 1)
    assert work(Room("millstone", items=("crowbar",)), "millstone")[1]


@pytest.mark.parametrize("thing", ["raft", "cactus"])
def test_some_need_a_blade(thing):
    assert not work(Room(thing), thing)[1]
    assert work(Room(thing, items=("dagger",)), thing)[1]


@pytest.mark.parametrize("thing", [
    "pedestal", "cactus", "crack", "drone", "robot-arm", "tank"])
def test_what_hurts_never_kills(monkeypatch, thing):
    rolls(monkeypatch, 1)
    room = Room(thing, hp=2)
    work(room, thing)
    assert room.world.get_component(room.hero, "Health").current == 1
    work(room, thing)
    assert room.world.get_component(room.hero, "Health").current == 1


def test_a_tank_may_heal(monkeypatch):
    rolls(monkeypatch, 20)
    room = Room("tank", hp=2)
    health: Health = room.world.get_component(room.hero, "Health")
    work(room, "tank")
    assert health.current > 2


def test_a_dish_hears_of_a_far_place():
    hw = _world()
    hw.cells[HexCoord(2, 0)].feature = HexFeatureType.CITY
    said, _ = work(Room("dish"), "dish", hw)
    assert t("hex.feature.city").lower() in said[0]
    assert HexCoord(2, 0) in hw.revealed


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_each_has_its_words(lang, monkeypatch):
    init(lang)
    for roll in (1, 9, 20):
        rolls(monkeypatch, roll)
        for use in odd.WORKS:
            thing = next(k for k, v in THINGS.items() if v.use == use)
            for items in ((), ("dagger",)):
                said, _ = work(Room(thing, items=items), thing)
                assert said and not any("oddments." in s for s in said)
    init("en")
