"""Creatures and henchmen that shoot."""

from __future__ import annotations

import asyncio

import pytest

from nhc.ai import behavior, henchman_ai
from nhc.ai.behavior import decide_action
from nhc.core.actions import MeleeAttackAction, ShootAction, ThrowAction, _ranged
from nhc.entities.components import (
    AI, Equipment, Henchman, Inventory, Position, Shoots, StatusEffect,
)
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init as i18n_init, t
from nhc.utils.rng import set_seed

from tests.unit.test_household import Room
from tests.unit.test_missiles import _foe


@pytest.fixture(autouse=True)
def _ready(monkeypatch):
    i18n_init("en")
    EntityRegistry.discover_all()
    set_seed(3)
    monkeypatch.setattr(_ranged, "d20", lambda: 15)
    monkeypatch.setattr(behavior, "SHOOTS_AT", 1.0)


def _archer(room, x=7, **shoots):
    return _foe(room, x, AI=AI(behavior="aggressive_melee", state="engaged"),
                Shoots=Shoots(**shoots))


def _decide(room, who):
    return decide_action(who, room.world, room.level, room.hero)


def test_an_archer_shoots_until_the_quiver_is_empty():
    room = Room(hp=30)
    archer = _archer(room, shots=1)
    action = _decide(room, archer)
    assert isinstance(action, ShootAction) and action.target == room.hero
    asyncio.run(action.execute(room.world, room.level))
    assert room.of("Health").current < 30
    assert not isinstance(_decide(room, archer), ShootAction)


def test_up_close_it_fights_and_unseen_it_comes_nearer():
    room = Room()
    assert isinstance(_decide(room, _archer(room, 4)), MeleeAttackAction)
    room = Room()
    archer = _archer(room)
    room.level.tile_at(7, 3).visible = False
    assert not isinstance(_decide(room, archer), ShootAction)
    room.level.tile_at(7, 3).visible = True
    room.world.get_component(archer, "Shoots").reach = 3
    assert not isinstance(_decide(room, archer), ShootAction)


def test_wards_and_invisibility_help_against_arrows():
    room = Room(hp=30)
    archer = _archer(room)
    room.world.add_component(
        room.hero, "StatusEffect", StatusEffect(prot_missiles=9))
    asyncio.run(_decide(room, archer).execute(room.world, room.level))
    assert room.of("Health").current == 30


def test_some_creatures_are_archers():
    for kind in ("bandit", "kobold", "hobgoblin", "centaur", "ogre"):
        assert EntityRegistry.get_creature(kind)["Shoots"].shots > 0


def _companion(room, *items, weapon=""):
    who = _foe(room, 3, AI=AI(behavior="henchman"),
               Henchman=Henchman(hired=True, owner=room.hero),
               Inventory=Inventory(), Equipment=Equipment())
    room.world.get_component(who, "Position").y = 4
    for kind in items:
        eid = room.world.create_entity(EntityRegistry.get_item(kind))
        room.world.get_component(who, "Inventory").slots.append(eid)
        if kind == weapon:
            room.world.get_component(who, "Equipment").weapon = eid
    return who


def test_a_companion_with_a_bow_shoots_at_enemies_in_sight():
    room = Room()
    who = _companion(room, "bow", "arrows", weapon="bow")
    orc = _foe(room, 7)
    action = _decide(room, who)
    assert isinstance(action, ThrowAction) and action.target == orc
    said = [e.text for e in asyncio.run(
        action.execute(room.world, room.level)) if hasattr(e, "text")]
    assert not said[0].startswith("You")
    assert room.world.get_component(orc, "Health").current < 30


@pytest.mark.parametrize("items", [("bow",), ("sword", "arrows")])
def test_a_companion_without_bow_or_arrows_does_not(items):
    room = Room()
    who = _companion(room, *items, weapon=items[0])
    _foe(room, 7)
    assert not isinstance(_decide(room, who), ThrowAction)


@pytest.mark.parametrize("manner", ["errand", "patrol", "idle"])
@pytest.mark.parametrize("x", [4, 7])
def test_companions_leave_the_people_of_the_town_alone(manner, x):
    room = Room()
    who = _companion(room, "bow", "arrows", weapon="bow")
    _foe(room, x, AI=AI(behavior=manner))
    assert not isinstance(
        _decide(room, who), (ThrowAction, MeleeAttackAction))


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_words(lang):
    i18n_init(lang)
    for what in ("arrow", "stone", "rock"):
        for key in (f"missile.shoots_{what}", f"missile.shoots_{what}_you"):
            assert t(key) != key
