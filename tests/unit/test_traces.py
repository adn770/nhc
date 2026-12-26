"""Tracks to follow, graves to rob, and hands that come out blue."""

from __future__ import annotations

import pytest

from nhc.core.actions import _traces as traces
from nhc.core.actions._spot import Spot
from nhc.entities.components import AI, Description, Position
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
    monkeypatch.setattr(traces, "d20", lambda: value)


def work(room, thing):
    return traces.WORKS[THINGS[thing].use](
        Spot(room.world, room.level, room.hero, thing, 4, 3, None))


def others(room):
    return [e for e, _, _ in room.world.query("AI", "Position")]


def test_every_work_is_for_some_thing():
    assert set(traces.WORKS) <= {thing.use for thing in THINGS.values()}


@pytest.mark.parametrize("at, way", [
    ((3, 0), "n"), ((8, 3), "e"), ((0, 3), "w"), ((8, 8), "se")])
def test_tracks_lead_to_the_nearest_creature(monkeypatch, at, way):
    room = Room("paw-prints")
    room.world.create_entity({
        "AI": AI(), "Position": Position(*at, "t"),
        "Description": Description(name="wolf")})
    rolls(monkeypatch, 20)
    assert work(room, "paw-prints") == ([t(
        "traces.track", name="wolf", direction=t(f"direction.{way}"))], True)
    rolls(monkeypatch, 1)
    assert work(room, "paw-prints")[0] == [t("traces.track_lost")]


def test_old_tracks_lead_nowhere():
    assert work(Room("paw-prints"), "paw-prints")[0] == [
        t("traces.track_old")]


def test_a_grave_is_dug_with_a_shovel_and_may_be_lived_in(monkeypatch):
    rolls(monkeypatch, 1)
    bare = Room("grave-mound")
    assert work(bare, "grave-mound") == ([t("traces.grave_hands")], False)
    room = Room("grave-mound", items=("shovel",))
    said, spent = work(room, "grave-mound")
    assert spent and said[0] == t("traces.grave_wakes")
    assert len(others(room)) == 1
    rolls(monkeypatch, 15)
    quiet = Room("grave-mound", items=("shovel",))
    assert work(quiet, "grave-mound")[0][0] == t("traces.grave_dug")
    assert not others(quiet)


@pytest.mark.parametrize("thing", [
    "tent", "dragon-skeleton", "reeds"])
def test_somebody_may_be_in_there(monkeypatch, thing):
    rolls(monkeypatch, 1)
    room = Room(thing, items=("dagger",))
    _, spent = work(room, thing)
    assert spent and len(others(room)) == 1


@pytest.mark.parametrize("thing", ["reeds", "willow"])
def test_what_grows_is_cut_with_a_blade(monkeypatch, thing):
    rolls(monkeypatch, 15)
    assert not work(Room(thing), thing)[1]
    assert work(Room(thing, items=("dagger",)), thing)[1]


@pytest.mark.parametrize("roll, spent", [(1, False), (20, True)])
def test_stakes_come_out_for_the_strong(monkeypatch, roll, spent):
    rolls(monkeypatch, roll)
    assert work(Room("stakes"), "stakes")[1] is spent


def test_a_road_sign_tells_of_a_place():
    hw = _world()
    hw.cells[HexCoord(2, 0)].feature = HexFeatureType.CITY
    room = Room("sign")
    spot = Spot(room.world, room.level, room.hero, "sign", 4, 3, None, hw)
    said, _ = traces.WORKS[THINGS["sign"].use](spot)
    assert t("hex.feature.city").lower() in said[0]
    assert HexCoord(2, 0) in hw.revealed
    assert traces.read_sign(spot)[0] == [t("traces.sign_worn")]


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_each_has_its_words(lang, monkeypatch):
    init(lang)
    for roll in (1, 12, 20):
        rolls(monkeypatch, roll)
        for use in traces.WORKS:
            thing = next(k for k, v in THINGS.items() if v.use == use)
            for items in ((), ("shovel", "dagger")):
                said, _ = work(Room(thing, items=items), thing)
                assert said and not any("traces." in s for s in said)
    init("en")
