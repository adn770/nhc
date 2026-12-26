"""Crates, barrels and boulders can be pushed about."""

from __future__ import annotations

import asyncio

import pytest

from nhc.core.actions import _heavy
from nhc.core.actions._furniture import FurnitureAction
from nhc.core.events import FurnitureMoved, MessageEvent
from nhc.dungeon.model import Decor, Terrain
from nhc.entities.components import BlocksMovement, Position
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init, t
from nhc.rendering.things import THINGS, worn

from tests.unit.test_household import Room


@pytest.fixture(autouse=True)
def _ready(monkeypatch):
    init("en")
    EntityRegistry.discover_all()
    monkeypatch.setattr(_heavy, "d20", lambda: 20)


def _bump(room):
    decor = room.level.decor[0]
    events = asyncio.run(FurnitureAction(
        room.hero, decor.x, decor.y).execute(room.world, room.level))
    return events, [e.text for e in events if isinstance(e, MessageEvent)]


def _crate(thing="crate"):
    """A hero at 3,3 and something that was searched at 4,3."""
    room = Room(thing)
    room.level.decor[0].used = True
    return room, room.level.decor[0]


def _where(room):
    pos = room.of("Position")
    return pos.x, pos.y


def test_what_can_be_pushed_is_solid_and_has_a_use():
    for thing in _heavy.WEIGHTS:
        assert THINGS[thing].solid and THINGS[thing].use, thing


def test_it_is_searched_first_and_pushed_afterwards():
    room = Room("crate")
    _bump(room)
    assert (room.level.decor[0].x, room.level.decor[0].y) == (4, 3)
    events, said = _bump(room)
    crate = room.level.decor[0]
    assert (crate.x, crate.y) == (5, 3) and _where(room) == (3, 3)
    assert said == [t("heavy.pushed", thing="crate")]
    assert any(isinstance(e, FurnitureMoved) for e in events)


def test_it_is_in_the_way_where_it_ends():
    room, _ = _crate()
    before = worn(room.level)
    _bump(room)
    assert not room.level.tile_at(4, 3).blocked
    assert room.level.tile_at(5, 3).blocked
    assert not room.level.tile_at(5, 3).walkable
    # And the floor has to be drawn again.
    assert worn(room.level) != before


@pytest.mark.parametrize("what", ["wall", "water", "stairs", "beast"])
def test_what_can_go_no_further_is_dragged_past(what):
    room, crate = _crate()
    beyond = room.level.tile_at(5, 3)
    if what == "beast":
        room.world.create_entity({
            "BlocksMovement": BlocksMovement(),
            "Position": Position(5, 3, "t")})
    elif what == "stairs":
        beyond.feature = "stairs_down"
    else:
        beyond.terrain = Terrain[what.upper()]
    _, said = _bump(room)
    assert (crate.x, crate.y) == (3, 3) and _where(room) == (4, 3)
    assert said == [t("heavy.dragged", thing="crate")]
    assert room.level.tile_at(3, 3).blocked
    assert not room.level.tile_at(4, 3).blocked


def test_nothing_is_dragged_onto_the_stairs():
    room, crate = _crate()
    room.level.tile_at(5, 3).terrain = Terrain.WALL
    room.level.tile_at(3, 3).feature = "stairs_up"
    _, said = _bump(room)
    assert (crate.x, crate.y) == (4, 3) and _where(room) == (3, 3)
    assert said == [t("heavy.no_room", thing="crate")]


def test_some_are_too_heavy(monkeypatch):
    room, statue = _crate("statue")
    monkeypatch.setattr(_heavy, "d20", lambda: 8)
    assert _bump(room)[1] == [t("heavy.stuck", thing="statue")]
    assert statue.x == 4


def test_what_is_on_a_table_goes_with_it():
    room, table = _crate("table")
    room.level.decor.append(Decor("candle", 4, 3, used=True))
    _bump(room)
    assert {(d.x, d.y) for d in room.level.decor} == {(5, 3)}


def test_an_altar_stays_where_it_is():
    room, altar = _crate("altar")
    assert _bump(room)[1] == [t("explore.furniture_blocks", thing="altar")]
    assert altar.x == 4


def test_each_place_is_drawn_by_itself():
    """A site that is built again has all its crates where they were."""
    keys = set()
    for n in (0, 1):
        room = Room("crate", "crate")
        for decor in room.level.decor:
            decor.used = True
        crate = room.level.decor[n]
        _heavy._put(room.level, crate, (5, crate.y))
        keys.add(worn(room.level))
        _heavy._put(room.level, crate, (6, crate.y))
        keys.add(worn(room.level))
    assert len(keys) == 4
