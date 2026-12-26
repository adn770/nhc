"""Pits, trapdoors and holes in the ceiling."""

from __future__ import annotations

import pytest

from nhc.core.actions import _holes as holes
from nhc.core.actions._spot import Spot
from nhc.core.events import LevelEntered
from nhc.entities.components import Health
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
    monkeypatch.setattr(holes, "d20", lambda: value)


def place(thing, *stairs, depth=2, items=()):
    room = Room(thing, items=items)
    room.level.depth, room.level.building_id = depth, None
    for x, feature in enumerate(stairs, 1):
        room.level.tile_at(x, 1).feature = feature
    return room


def work(room, thing):
    """What it says, whether that was all, and which floor it leads to."""
    spot = Spot(room.world, room.level, room.hero, thing, 4, 3,
                room.level.decor[0])
    said, spent = holes.WORKS[THINGS[thing].use](spot)
    floors = [e.depth for e in spot.events if isinstance(e, LevelEntered)]
    return said, spent, floors


def test_every_work_is_for_some_thing():
    assert set(holes.WORKS) <= {thing.use for thing in THINGS.values()}


@pytest.mark.parametrize("thing", ["trapdoor", "floor-hatch"])
def test_a_trapdoor_is_opened_first_and_then_gone_through(
        monkeypatch, thing):
    room = place(thing, "stairs_down")
    rolls(monkeypatch, 1)
    assert work(room, thing) == ([t("holes.stuck")], False, [])
    rolls(monkeypatch, 20)
    assert work(room, thing) == ([t("holes.dark_below")], False, [])
    rolls(monkeypatch, 1)
    assert work(room, thing) == ([t("holes.down")], False, [3])


def test_a_crowbar_opens_any_trapdoor(monkeypatch):
    rolls(monkeypatch, 1)
    room = place("trapdoor", "stairs_down", items=("crowbar",))
    assert work(room, "trapdoor")[0] == [t("holes.dark_below")]


@pytest.mark.parametrize("house", [True, False])
def test_with_no_floor_below_it_is_a_store(monkeypatch, house):
    rolls(monkeypatch, 20)
    room = place("trapdoor", *(["stairs_down"] if house else []))
    room.level.building_id = "b" if house else None
    said, spent, floors = work(room, "trapdoor")
    assert said and spent and not floors


def test_one_needs_something_to_climb_with():
    room = place("ceiling-hole", "stairs_up")
    for _ in range(3):
        assert work(room, "ceiling-hole") == (
            [t("holes.too_high")], False, [])
    room.give("ladder")
    assert work(room, "ceiling-hole") == ([t("holes.up")], False, [1])


def test_nobody_climbs_by_accident_or_out_of_the_first_floor():
    room = place("ceiling-hole", "stairs_up", items=("ladder",))
    assert work(room, "ceiling-hole")[0] == [t("holes.room_above")]
    room = place("ceiling-hole", "stairs_up", depth=1, items=("ladder",))
    assert work(room, "ceiling-hole") == ([t("holes.sky")], True, [])


@pytest.mark.parametrize("thing", ["pit", "spiked-pit"])
@pytest.mark.parametrize("die, line, hurt", [
    (1, False, True), (8, False, True), (8, True, False), (20, False, False)])
def test_a_rope_helps_in_a_pit(monkeypatch, thing, die, line, hurt):
    rolls(monkeypatch, die)
    room = place(thing, items=("rope",) if line else ())
    health = room.world.get_component(room.hero, "Health")
    health.current = health.maximum = 20
    assert work(room, thing)[1]
    assert (health.current < 20) is hurt
