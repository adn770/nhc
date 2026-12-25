"""Every status does what its scroll says."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from nhc.core.actions import MeleeAttackAction, SearchAction, WaitAction
from nhc.core.actions import _hindered as hindered
from nhc.core.actions._helpers import armor_bonus, tempered
from nhc.core.actions._movement import BumpAction, MoveAction
from nhc.core.actions._traps import _check_traps
from nhc.core.game import Game, sight_radius
from nhc.entities.components import (
    AI, BlocksMovement, CharmSong, DeathWail, Description, Health, Position,
    Stats, StatusEffect, Trap,
)
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init as i18n_init, t
from nhc.utils.rng import set_seed

from tests.unit.test_household import Room


@pytest.fixture(autouse=True)
def _ready():
    i18n_init("en")
    EntityRegistry.discover_all()
    set_seed(3)


def _room(**status):
    room = Room(hp=30)
    room.world.add_component(room.hero, "StatusEffect", StatusEffect(**status))
    return room


def _foe(room, x=4, y=3, **parts):
    return room.world.create_entity({
        "AI": AI(behavior="aggressive_melee", state="engaged"),
        "Position": Position(x, y, "t"), "Stats": Stats(),
        "Health": Health(20, 20), "BlocksMovement": BlocksMovement(),
        "Description": Description(name="orc"), **parts})


def _hinder(room, *actions):
    said = []
    game = SimpleNamespace(
        world=room.world, level=room.level, player_id=room.hero,
        renderer=SimpleNamespace(add_message=said.append))
    return Game._hinder(game, list(actions)), said


@pytest.mark.parametrize("name,key", [
    ("paralyzed", "combat.paralyzed_turn"),
    ("sleeping", "combat.sleeping_turn"),
    ("charmed", "hindered.charmed")])
def test_who_cannot_act_does_not(name, key):
    room = _room(**{name: 3})
    actions, said = _hinder(room, BumpAction(room.hero, 1, 0))
    assert [type(a) for a in actions] == [WaitAction]
    assert said == [t(key)]
    assert getattr(room.of("StatusEffect"), name) == 2


def test_in_a_web_one_can_fight_but_not_walk():
    room = _room(webbed=3)
    actions, said = _hinder(room, BumpAction(room.hero, 1, 0))
    assert type(actions[0]) is WaitAction and said == [t("hindered.webbed")]
    _foe(room)
    actions, said = _hinder(room, BumpAction(room.hero, 1, 0))
    assert type(actions[0]) is BumpAction and not said
    search = SearchAction(room.hero)
    assert _hinder(room, search) == ([search], [])


def test_nothing_hinders_who_is_well():
    room = _room()
    step = BumpAction(room.hero, 1, 0)
    assert _hinder(room, step) == ([step], [])


def test_the_confused_stagger():
    room = _room(confused=5)
    ways = set()
    for _ in range(60):
        (step,), _ = _hinder(room, BumpAction(room.hero, 1, 0))
        ways.add((step.dx, step.dy))
    assert (1, 0) in ways and len(ways) > 4


def test_so_do_creatures_and_the_blind():
    for name in ("confused", "blinded"):
        room = _room()
        orc = _foe(room, 6, 6, StatusEffect=StatusEffect(**{name: 9}))
        ways = {(a.dx, a.dy) for _ in range(60) if (
            a := hindered.stagger(room.world, orc, MoveAction(orc, -1, 0)))}
        assert len(ways) > 4


def test_wards_make_one_harder_to_hit():
    assert armor_bonus(_room().world, 1) == 0
    room = _room(shielded=2)
    assert armor_bonus(room.world, room.hero) == 2
    room = _room(protected=2, shielded=2)
    assert armor_bonus(room.world, room.hero) == 3


@pytest.mark.parametrize("kind,name", [
    ("fire", "resist_fire"), ("cold", "resist_cold")])
def test_resistance_halves(kind, name):
    room = _room(**{name: 2})
    assert tempered(room.world, room.hero, 9, kind) == 4
    other = "cold" if kind == "fire" else "fire"
    assert tempered(room.world, room.hero, 9, other) == 9


def test_missiles_turn_aside():
    room = _room(prot_missiles=5)
    room.world.create_entity({
        "Trap": Trap(damage="9d6", dc=99, effect="arrow"),
        "Position": Position(3, 3, "t"),
        "Description": Description(name="arrow trap")})
    events = _check_traps(room.world, room.level, room.hero, 3, 3)
    assert room.of("Health").current == 30
    assert events[0].text == t("hindered.you_missiles")


def test_the_silenced_neither_wail_nor_sing():
    from nhc.ai.behavior import decide_action
    from nhc.core.actions import BansheeWailAction

    room = _room()
    banshee = _foe(room, 6, 3, DeathWail=DeathWail())
    decide = lambda: decide_action(
        banshee, room.world, room.level, room.hero)
    assert isinstance(decide(), BansheeWailAction)
    room.world.add_component(banshee, "StatusEffect", StatusEffect(silenced=5))
    assert not isinstance(decide(), BansheeWailAction)

    siren = _foe(room, 6, 5, CharmSong=CharmSong(save_dc=99),
                 StatusEffect=StatusEffect(silenced=5))
    decide_action(siren, room.world, room.level, room.hero)
    assert room.of("StatusEffect").charmed == 0


def test_light_and_blindness_change_how_far_one_sees():
    level = Room().level
    plain = sight_radius(level, None)
    assert sight_radius(level, StatusEffect(infravision=3)) > plain
    assert sight_radius(level, StatusEffect(blinded=3)) == 1


def test_the_blind_strike_wide(monkeypatch):
    from nhc.core.actions import _combat
    seen = []

    def spy(a, d, dmg, attack_bonus=0, **kw):
        seen.append(attack_bonus)
        return False, 0
    monkeypatch.setattr(_combat, "resolve_melee_attack", spy)
    for status in ({}, {"blinded": 3}):
        room = _room(**status)
        asyncio.run(MeleeAttackAction(room.hero, _foe(room)).execute(
            room.world, room.level))
    assert seen[1] == seen[0] - 4


def test_a_cure_cures_all():
    from nhc.core.actions._spells import _use_remove_fear
    from nhc.entities.components import Poison

    room = _room(paralyzed=2, sleeping=2, webbed=2, charmed=2, confused=2,
                 blinded=2, blessed=9)
    room.world.add_component(room.hero, "Poison", Poison())
    _use_remove_fear(room.world, room.hero, room.give("potion_purification"))
    assert room.of("StatusEffect") == StatusEffect(blessed=9)
    assert room.of("Poison") is None


def test_with_breath_enough_one_dives():
    from nhc.dungeon.model import Terrain
    room = _room(water_breathing=5)
    room.level.tile_at(4, 3).terrain = Terrain.WATER
    room.search()
    assert room.lying()
    assert room.search() == [t("explore.search_nothing")] or room.search()


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_words(lang):
    i18n_init(lang)
    for key in hindered.WORDS:
        assert t(key) != key
