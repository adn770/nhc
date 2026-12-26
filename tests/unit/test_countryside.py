"""Stones, hedges, walls, fish, mounds and what is under bridges."""

from __future__ import annotations

import pytest

from nhc.core.actions import _countryside as co
from nhc.core.actions._nature import WORKS
from nhc.dungeon.model import Decor
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init, t
from nhc.rendering.things import THINGS
from nhc.utils.rng import set_seed

from tests.unit.test_household import Room


@pytest.fixture(autouse=True)
def _ready():
    init("en")
    EntityRegistry.discover_all()
    set_seed(5)


def rolls(monkeypatch, value):
    monkeypatch.setattr(co, "d20", lambda: value)


def test_every_work_is_for_some_thing_and_is_known():
    assert set(co.WORKS) == co.BESIDES
    assert set(co.WORKS) <= {thing.use for thing in THINGS.values()}
    assert co.WORKS.items() <= WORKS.items()


@pytest.mark.parametrize("thing", sorted(
    k for k, v in THINGS.items() if v.use in co.BESIDES))
def test_each_is_searched_and_says_something(thing):
    for roll in (1, 5, 12, 20):
        for _ in range(3):
            assert Room(thing).search() not in ([], [
                t("explore.search_nothing")])


def test_a_stone_is_turned_once(monkeypatch):
    room = Room("small-boulder")
    rolls(monkeypatch, 3)
    assert room.search() == [t("countryside.stone_crawls")]
    assert room.level.decor[0].used
    assert t("countryside.stone_crawls") not in room.search()


def test_what_is_better_goes_first(monkeypatch):
    room = Room("small-boulder", "crate")
    rolls(monkeypatch, 3)
    room.search()
    crate = next(d for d in room.level.decor if d.thing == "crate")
    assert crate.used and not room.level.decor[0].used


def test_a_loose_stone_hides_something(monkeypatch):
    room = Room("stone-wall")
    rolls(monkeypatch, 20)
    monkeypatch.setattr(co, "IN_WALL", [("dagger", 1.0)])
    assert room.search()[0] == t("countryside.wall_loose")
    assert room.lying() == ["dagger"]


def test_a_fish_may_be_tried_again(monkeypatch):
    room = Room("fish-shoal")
    rolls(monkeypatch, 10)
    assert room.search() == [t("countryside.fish_slips")]
    rolls(monkeypatch, 20)
    assert room.search() == [t("countryside.fish_caught")]
    assert room.lying() == ["fish"]


def test_somebody_may_come_out(monkeypatch):
    for thing in ("barrow-mound", "stone-bridge"):
        room = Room(thing)
        rolls(monkeypatch, 1)
        before = len(list(room.world.query("AI")))
        room.search()
        assert len(list(room.world.query("AI"))) == before + 1


def test_a_bridge_is_one_thing(monkeypatch):
    """However many squares of it are at hand."""
    room = Room()
    room.level.decor = [Decor("bridge", 4, 3, long=3, facing="east")]
    rolls(monkeypatch, 10)
    monkeypatch.setattr(co, "UNDER_BRIDGE", [])
    assert room.search() == [t("countryside.bridge")]
    assert t("countryside.bridge") not in room.search()


def test_one_may_slip_and_hop_again(monkeypatch):
    room = Room("stepping-stones")
    monkeypatch.setattr(co, "d20", lambda: -9)
    assert "slippery" in room.search()[0]
    assert not room.level.decor[0].used
    monkeypatch.setattr(co, "d20", lambda: 9)
    room.search()
    assert room.level.decor[0].used


def test_whoever_leans_on_a_fence_hears_of_places(monkeypatch):
    rolls(monkeypatch, 20)
    monkeypatch.setattr(co, "point_out", lambda hw, reach: {
        "place": "a mill", "direction": "north"})
    assert "a mill" in Room("fence").search()[0]
    monkeypatch.setattr(co, "point_out", lambda hw, reach: None)
    assert Room("fence").search() == [t("countryside.fence")]
