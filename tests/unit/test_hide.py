"""One can hide in a wardrobe, and be looked for."""

from __future__ import annotations

import asyncio

import pytest

from nhc.ai.behavior import decide_action
from nhc.core.actions import _hide
from nhc.core.actions._base import HoldAction, WaitAction
from nhc.core.actions._furniture import FurnitureAction
from nhc.core.actions._movement import MoveAction
from nhc.core.events import MessageEvent
from nhc.entities.components import AI, BlocksMovement, Position
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init, t
from nhc.rendering.things import THINGS

from tests.unit.test_household import Room


@pytest.fixture(autouse=True)
def _ready():
    init("en")
    EntityRegistry.discover_all()


def _goblin(room, x, y):
    parts = EntityRegistry.get_creature("goblin")
    parts["BlocksMovement"] = BlocksMovement()
    parts["Position"] = Position(x, y, "t")
    parts["AI"] = AI(behavior="aggressive_melee", morale=12)
    return room.world.create_entity(parts)


def _room(thing="wardrobe"):
    room = Room(thing)
    room.level.decor[0].used = True
    return room


def _bump(room):
    events = asyncio.run(FurnitureAction(
        room.hero, 4, 3).execute(room.world, room.level))
    return [e.text for e in events if isinstance(e, MessageEvent)]


def _act(room, foe):
    return decide_action(foe, room.world, room.level, room.hero)


def test_the_places_are_large_and_can_be_searched():
    for thing in _hide.HIDEOUTS:
        assert THINGS[thing].solid and THINGS[thing].use, thing


def test_nobody_hides_from_nobody():
    room = _room()
    assert _bump(room) == [t("explore.furniture_blocks", thing="wardrobe")]
    assert not _hide.is_hidden(room.world, room.hero)


def test_whoever_is_hidden_is_not_attacked(monkeypatch):
    room = _room()
    foe = _goblin(room, 3, 7)
    assert _bump(room) == [t("hide.hidden", thing="wardrobe")]
    monkeypatch.setattr(_hide, "d20", lambda: 2)
    at = room.world.get_component(foe, "Position")
    at.x, at.y = 3, 4
    for _ in range(20):
        action = _act(room, foe)
        assert isinstance(action, MoveAction)
        assert (at.x + action.dx, at.y + action.dy) != (3, 3)


def test_there_is_no_hiding_with_a_foe_at_ones_heels():
    room = _room()
    _goblin(room, 3, 4)
    assert _bump(room) == [t("hide.seen", thing="wardrobe")]
    assert not _hide.is_hidden(room.world, room.hero)


def test_a_good_nose_finds_the_hero(monkeypatch):
    room = _room()
    foe = _goblin(room, 3, 5)
    _bump(room)
    monkeypatch.setattr(_hide, "d20", lambda: 20)
    action = _act(room, foe)
    assert isinstance(action, HoldAction) and "finds you" in (
        action.message_text)
    assert not _hide.is_hidden(room.world, room.hero)


def test_a_foe_far_away_finds_nobody(monkeypatch):
    room = _room()
    foe = _goblin(room, 3, 7)
    _bump(room)
    monkeypatch.setattr(_hide, "d20", lambda: 20)
    _act(room, foe)
    assert _hide.is_hidden(room.world, room.hero)


def test_waiting_keeps_one_hidden_and_moving_does_not():
    room = _room()
    foe = _goblin(room, 3, 7)
    _bump(room)
    world, hero = room.world, room.hero
    assert not _hide.come_out(world, WaitAction(hero), hero)
    # What others do gives nobody away.
    assert not _hide.come_out(world, MoveAction(foe, 1, 0), hero)
    assert _hide.is_hidden(world, hero)
    out = _hide.come_out(world, MoveAction(hero, 0, 1), hero)
    assert [e.text for e in out] == [t("hide.out")]
    assert not _hide.is_hidden(world, hero)
