"""Torches, bars, puddles, props: what is taken for part of the place."""

from __future__ import annotations

import pytest

from nhc.core.actions import _leavings as lv
from nhc.core.actions._spot import Spot
from nhc.core.events import CreatureDied
from nhc.dungeon.settle import open_ways
from nhc.entities.components import AI, Health, Position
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
    monkeypatch.setattr(lv, "d20", lambda: value)


def spot_of(room, thing):
    return Spot(room.world, room.level, room.hero, thing, 4, 3,
                room.level.decor[0])


def work(room, thing):
    return lv.WORKS[THINGS[thing].use](spot_of(room, thing))


def on_ground(room):
    return {c.item_id for _, c, _ in room.world.query(
        "RegistryId", "Position")}


def test_every_work_is_for_some_thing():
    assert set(lv.WORKS) <= {thing.use for thing in THINGS.values()}


def test_a_torch_and_a_rope_can_be_taken():
    for thing in ("torch", "rope"):
        room = Room(thing)
        assert work(room, thing)[1]
        assert thing in on_ground(room)


def test_bent_bars_let_one_through_now_and_for_ever(monkeypatch):
    room = Room("bars")
    way = room.level.tile_at(4, 3)
    way.blocked = True
    rolls(monkeypatch, 10)
    assert not work(room, "bars")[1] and way.blocked
    room.give("crowbar")
    rolls(monkeypatch, 12)
    assert work(room, "bars")[1] and not way.blocked
    # When the place is built again they are still bent.
    way.blocked = True
    open_ways(room.level)
    assert not way.blocked


def test_salt_keeps_a_fish_and_there_is_always_more(monkeypatch):
    room = Room("salt-pan", items=("fish",))
    said, spent = work(room, "salt-pan")
    assert not spent and room.carried() == []
    assert "dried_meat" in on_ground(room)
    assert work(room, "salt-pan") == ([t("leavings.salt")], False)


def test_a_puddle_shows_the_door_that_is_hidden():
    room = Room("puddle")
    room.level.tile_at(1, 1).feature = "door_secret"
    assert work(room, "puddle") == ([t("leavings.puddle_door")], True)
    assert room.level.tile_at(1, 1).feature == "door_closed"


def test_the_roof_falls_on_friend_and_foe(monkeypatch):
    room = Room("timber-prop", hp=30)
    near, far = (
        room.world.create_entity({
            "AI": AI(behavior="aggressive"), "Health": Health(2, 2),
            "Position": Position(x, y, "t")}) for x, y in ((5, 4), (8, 8)))
    rolls(monkeypatch, 9)
    spot = spot_of(room, "timber-prop")
    monkeypatch.setattr(lv, "roll_dice", lambda dice: 6)
    said, spent = lv.knock_prop(spot)
    assert spent and said[0] == t("leavings.prop_falls")
    assert [e.entity for e in spot.events
            if isinstance(e, CreatureDied)] == [near]
    assert room.world.get_component(far, "Health").current == 2
    assert room.of("Health").current < 30


def test_ferns_and_leaves_may_hide_somebody(monkeypatch):
    rolls(monkeypatch, 1)
    for thing, who in (("fern", "fern_hisses"), ("lily-pads", "pads_leap")):
        assert work(Room(thing), thing) == ([t(f"leavings.{who}")], True)


def test_a_window_shows_the_land_from_upstairs(monkeypatch):
    room = Room("window")
    rolls(monkeypatch, 3)
    assert work(room, "window") == ([t("leavings.window_stared")], True)
    rolls(monkeypatch, 20)
    assert work(room, "window") == ([t("leavings.window_still")], True)
    room.level.floor_index = 1
    spot = spot_of(room, "window")
    seen = []
    monkeypatch.setattr(
        lv, "look_out", lambda s: seen.append(s) or (["far"], True))
    spot.hex_world = object()
    assert lv.look_through(spot) == (["far"], True) and seen


def test_the_light_of_stained_glass_heals():
    room = Room("stained-window", hp=5)
    said, spent = work(room, "stained-window")
    assert spent and room.of("Health").current > 5
