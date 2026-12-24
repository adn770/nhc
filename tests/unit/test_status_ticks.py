"""What lasts for a number of turns ends after them."""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import pytest

from nhc.core import game_ticks
from nhc.core.ecs import World
from nhc.entities.components import Equipment, Ring, StatusEffect
from nhc.i18n import init as i18n_init, t


def _game(**status):
    i18n_init("en")
    world, said = World(), []
    hero = world.create_entity({"StatusEffect": StatusEffect(**status),
                                "Equipment": Equipment()})
    return SimpleNamespace(
        world=world, player_id=hero, said=said,
        renderer=SimpleNamespace(add_message=said.append))


@pytest.mark.parametrize("name", game_ticks._LASTING + ("webbed",))
def test_it_wears_off_and_the_hero_is_told_once(name):
    game = _game(**{name: 3})
    status = game.world.get_component(game.player_id, "StatusEffect")
    game_ticks.tick_statuses(game)
    assert getattr(status, name) == 2 and not game.said
    for _ in range(4):
        game_ticks.tick_statuses(game)
    assert getattr(status, name) == 0
    assert game.said == [t(f"status_ends.{name}")]


def test_what_is_counted_elsewhere_is_left_alone():
    game = _game(paralyzed=2, sleeping=2, mirror_images=3, charmed=2)
    game_ticks.tick_statuses(game)
    assert game.world.get_component(
        game.player_id, "StatusEffect") == StatusEffect(
            paralyzed=2, sleeping=2, mirror_images=3, charmed=2)


def test_every_status_is_counted_somewhere():
    known = set(game_ticks._LASTING) | {
        "paralyzed", "sleeping", "webbed", "charmed", "mirror_images"}
    assert {f.name for f in dataclasses.fields(StatusEffect)} == known


def test_creatures_get_over_it_too_and_nobody_is_told():
    game = _game()
    orc = game.world.create_entity(
        {"StatusEffect": StatusEffect(confused=1, webbed=4)})
    game_ticks.tick_statuses(game)
    status = game.world.get_component(orc, "StatusEffect")
    assert (status.confused, status.webbed) == (0, 4)
    assert not game.said


def test_a_ring_of_haste_says_nothing_every_turn():
    game = _game(hasted=1)
    ring = game.world.create_entity({"Ring": Ring(effect="haste")})
    game.world.get_component(game.player_id, "Equipment").ring_left = ring
    game_ticks.tick_statuses(game)
    assert not game.said


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_every_end_is_told_in_every_language(lang):
    i18n_init(lang)
    for name in game_ticks._LASTING + ("webbed",):
        assert t(f"status_ends.{name}") != f"status_ends.{name}"
