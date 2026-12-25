"""Bows shoot and thrown things hit."""

from __future__ import annotations

import asyncio

import pytest

from nhc.core.actions import ThrowAction
from nhc.core.actions import _ranged
from nhc.entities.components import (
    AI, BlocksMovement, Description, Health, Position, Stats, StatusEffect,
    Undead,
)
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init as i18n_init, t
from nhc.utils.rng import set_seed

from tests.unit.test_household import Room


@pytest.fixture(autouse=True)
def _ready(monkeypatch):
    i18n_init("en")
    EntityRegistry.discover_all()
    set_seed(3)
    monkeypatch.setattr(_ranged, "d20", lambda: 15)


def _foe(room, x=6, hp=30, **parts):
    return room.world.create_entity({
        "AI": AI(behavior="aggressive_melee"), "Position": Position(x, 3, "t"),
        "Stats": Stats(), "Health": Health(hp, hp),
        "BlocksMovement": BlocksMovement(),
        "Description": Description(name="orc"), **parts})


def _throw(room, item, foe):
    action = ThrowAction(room.hero, item, foe)
    assert asyncio.run(action.validate(room.world, room.level))
    return [getattr(e, "text", "") for e in asyncio.run(
        action.execute(room.world, room.level))]


def _hp(room, foe):
    return room.world.get_component(foe, "Health").current


@pytest.mark.parametrize("kind", ["dagger", "javelin", "hand_axe", "hammer"])
def test_a_thrown_weapon_hits_and_lies_there(kind):
    room, orc = Room(items=(kind,)), None
    orc = _foe(room)
    item = room.of("Inventory").slots[0]
    _throw(room, item, orc)
    assert _hp(room, orc) < 30 and room.carried() == []
    at = room.world.get_component(item, "Position")
    assert (at.x, at.y) == (6, 3)


def test_the_weapon_in_hand_leaves_it():
    room = Room(items=("dagger",))
    item = room.of("Inventory").slots[0]
    room.of("Equipment").weapon = item
    _throw(room, item, _foe(room))
    assert room.of("Equipment").weapon is None


def test_one_can_miss(monkeypatch):
    monkeypatch.setattr(_ranged, "d20", lambda: 2)
    room = Room(items=("dagger",))
    orc = _foe(room)
    _throw(room, room.of("Inventory").slots[0], orc)
    assert _hp(room, orc) == 30


def test_wards_turn_missiles_aside():
    room = Room(items=("dagger",))
    orc = _foe(room, StatusEffect=StatusEffect(prot_missiles=5))
    _throw(room, room.of("Inventory").slots[0], orc)
    assert _hp(room, orc) == 30


def test_holy_water_burns_the_dead_only():
    for parts, hurt in (({"Undead": Undead()}, True), ({}, False)):
        room = Room(items=("holy_water",))
        foe = _foe(room, **parts)
        _throw(room, room.of("Inventory").slots[0], foe)
        assert (_hp(room, foe) < 30) is hurt
        assert room.carried() == [] and room.lying() == []


@pytest.mark.parametrize("bow", ["bow", "crossbow", "bow_plus_1"])
def test_a_bow_wants_to_be_in_hand_and_have_arrows(bow):
    room = Room(items=(bow,))
    item, orc = room.of("Inventory").slots[0], _foe(room)
    assert _throw(room, item, orc) == [t("missile.not_in_hand")]
    room.of("Equipment").weapon = item
    assert _throw(room, item, orc) == [t("missile.no_arrows")]
    room.give("arrows")
    _throw(room, item, orc)
    assert _hp(room, orc) < 30 and item in room.of("Inventory").slots


def test_a_quiver_does_not_last_for_ever():
    room = Room(items=("bow", "arrows"))
    bow = room.of("Inventory").slots[0]
    room.of("Equipment").weapon = bow
    orc, shots = _foe(room, hp=9999), 0
    while "arrows" in room.carried() and shots < 500:
        _throw(room, bow, orc)
        shots += 1
    assert 3 <= shots < 200


def test_a_sling_needs_only_stones():
    room = Room(items=("sling",))
    sling = room.of("Inventory").slots[0]
    room.of("Equipment").weapon = sling
    orc = _foe(room)
    _throw(room, sling, orc)
    assert _hp(room, orc) < 30


def test_an_arrow_can_kill():
    room = Room(items=("bow", "arrows"))
    bow = room.of("Inventory").slots[0]
    room.of("Equipment").weapon = bow
    orc = _foe(room, hp=1)
    _throw(room, bow, orc)
    assert room.world.get_component(orc, "Health") is None


def test_archers_set_out_with_arrows():
    from nhc.rules.chargen import generate_character

    for seed in range(80):
        who = generate_character(seed=seed)
        armed = str(who)
        if "bow'" in armed:
            assert "arrows" in armed
            break
    else:
        pytest.skip("no archer among them")


def test_the_browser_offers_to_shoot_what_is_in_hand():
    from nhc.rendering.web_client import WebClient

    room = Room(items=("bow",))
    room.of("Equipment").weapon = room.of("Inventory").slots[0]
    stats = WebClient.__new__(WebClient)._gather_stats(
        room.world, room.hero, 1, room.level)
    dynamic = stats[1] if isinstance(stats, tuple) else stats
    assert "missile" in str(dynamic)


def test_one_is_told_when_there_is_nobody_to_aim_at():
    from nhc.rendering.web_client import WebClient

    room, client = Room(), WebClient()
    client.show_target_menu(room.world, room.level, room.hero, title="")
    assert client.messages == [t("ui.no_target")]


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_words(lang):
    i18n_init(lang)
    for key in _ranged.WORDS:
        assert t(key) != key
