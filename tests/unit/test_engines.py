"""Engines of war fire once, at the foes in sight."""

from __future__ import annotations

import pytest

from nhc.core.actions import _engines as engines
from nhc.core.actions import _household as house
from nhc.core.actions._spot import Spot
from nhc.core.events import CreatureDied
from nhc.entities.components import (
    AI, BlocksMovement, Description, Health, Position,
)
from nhc.rendering.things import THINGS
from tests.unit.test_household import Room


def _foe(room, x, y, hp=100, behavior="aggressive_melee"):
    return room.world.create_entity({
        "AI": AI(behavior=behavior), "Position": Position(x, y, "t"),
        "Health": Health(current=hp, maximum=hp),
        "Description": Description(name="rat"),
        "BlocksMovement": BlocksMovement()})


def _hp(room, eid):
    return room.world.get_component(eid, "Health").current


def _fire(room, thing):
    use = THINGS[thing].use
    spot = Spot(room.world, room.level, room.hero, thing, 4, 3)
    return house.READY[use](spot), *house.WORKS[use](spot), spot.events


@pytest.fixture
def aimed(monkeypatch):
    monkeypatch.setattr(engines, "d20", lambda: 20)


@pytest.mark.parametrize("thing", ["ballista", "turret"])
def test_the_nearest_foe_is_hit(thing, aimed):
    room = Room(thing)
    far, near = _foe(room, 8, 8), _foe(room, 6, 3)
    ready, said, spent, _ = _fire(room, thing)
    assert ready and said and spent
    assert _hp(room, near) < 100 and _hp(room, far) == 100


def test_a_stone_falls_on_all_about_but_not_nearby(aimed):
    room = Room("catapult")
    near = _foe(room, 6, 3)
    ready, _, spent, _ = _fire(room, "catapult")
    assert not ready and not spent and _hp(room, near) == 100
    two = _foe(room, 8, 7), _foe(room, 8, 8)
    assert _fire(room, "catapult")[2]
    assert all(_hp(room, e) < 100 for e in two) and _hp(room, near) == 100


def test_who_is_struck_down_dies_and_friends_are_spared(aimed):
    room = Room("ballista")
    friend = _foe(room, 5, 3, behavior="henchman")
    assert not _fire(room, "ballista")[0]
    foe = _foe(room, 7, 3, hp=1)
    events = _fire(room, "ballista")[3]
    assert any(isinstance(e, CreatureDied) and e.entity == foe
               for e in events)
    assert _hp(room, friend) == 100


def test_a_poor_shot_is_spent_too(monkeypatch):
    monkeypatch.setattr(engines, "d20", lambda: 1)
    room = Room("ballista")
    foe = _foe(room, 7, 3)
    assert _fire(room, "ballista")[2] and _hp(room, foe) == 100


def test_a_garrison_has_its_engines_with_room_about_them():
    import random

    from nhc.sites.keep import assemble_keep
    for seed in range(5):
        decor = assemble_keep(f"k{seed}", random.Random(seed)).surface.decor
        for thing in ("ballista", "catapult"):
            one, = [d for d in decor if d.thing == thing]
            assert not [d for d in decor if d is not one and max(
                abs(d.x - one.x), abs(d.y - one.y)) <= 1]
