"""Doors to listen at, coals to tip over, and what lies in dungeons."""

from __future__ import annotations

import pytest

from nhc.core.actions import _fittings as fit
from nhc.core.actions._furniture import FINDS
from nhc.core.events import CreatureDied
from nhc.dungeon.model import Terrain
from nhc.entities.components import (
    AI, Description, Health, Position, Stats, Undead,
)
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init as i18n_init, t
from nhc.rendering.things import THINGS
from nhc.utils.rng import set_seed

from tests.unit.test_household import Room


@pytest.fixture(autouse=True)
def _ready():
    i18n_init("en")
    EntityRegistry.discover_all()
    set_seed(3)


@pytest.fixture
def lucky(monkeypatch):
    monkeypatch.setattr(fit, "d20", lambda: 20)


def _two_rooms(door="door_closed", side=""):
    """A wall at x=4 with a door in it, beside the hero."""
    room = Room()
    for y in range(9):
        if y != 3:
            room.level.tile_at(4, y).terrain = Terrain.WALL
    tile = room.level.tile_at(4, 3)
    tile.feature, tile.door_side = door, side
    return room


def _foe(room, x, y, hp=20, **parts):
    return room.world.create_entity({
        "AI": AI(behavior="aggressive_melee"), "Position": Position(x, y, "t"),
        "Stats": Stats(dexterity=-30), "Health": Health(hp, hp),
        "Description": Description(name="orc"), **parts})


@pytest.mark.parametrize("side", ["", "west", "east"])
@pytest.mark.parametrize("door", ["door_closed", "door_locked"])
def test_one_hears_who_is_behind_a_door(door, side, lucky):
    room = _two_rooms(door, side)
    if side == "east":      # the door is on the far edge of its square
        room.of("Position").x = 4
    assert room.search() == [t("door.silence")]
    _foe(room, 1, 6)            # on this side: that is no news
    assert room.search() == [t("door.silence")]
    dead = _foe(room, 6, 5, Undead=Undead())
    assert room.search() == [t("door.dead")]
    room.world.destroy_entity(dead)
    _foe(room, 6, 5)
    assert room.search() == [t("door.one")]
    _foe(room, 7, 5)
    _foe(room, 7, 6)
    assert room.search() == [t("door.many")]


def test_one_may_hear_nothing_for_sure(monkeypatch):
    monkeypatch.setattr(fit, "d20", lambda: 1)
    room = _two_rooms()
    _foe(room, 6, 5)
    assert room.search() == [t("door.unsure")]


def test_a_secret_door_is_not_given_away(monkeypatch):
    from nhc.core.actions import _interaction
    monkeypatch.setattr(_interaction, "d20", lambda: 1)
    room = _two_rooms("door_secret")
    assert not any(s.startswith(t("door.silence")) for s in room.search())


def test_coals_are_tipped_over_enemies():
    room = Room("brazier")
    assert room.bump() == [t("fit.coals_idle")]
    near, far = _foe(room, 5, 4), _foe(room, 7, 7)
    room.bump()
    hp = lambda e: room.world.get_component(e, "Health").current
    assert hp(near) < 20 and hp(far) == 20
    assert room.of("Health").current == 5
    assert room.level.decor[0].used


def test_coals_can_kill():
    import asyncio
    from nhc.core.actions._movement import BumpAction

    room = Room("brazier")
    orc = _foe(room, 5, 3, hp=1)
    events = asyncio.run(
        BumpAction(room.hero, 1, 0).execute(room.world, room.level))
    assert [e.killer for e in events if isinstance(e, CreatureDied)] == [
        room.hero]
    assert room.world.get_component(orc, "Health") is None


def test_peaceful_people_are_not_burnt():
    room = Room("brazier")
    monk = _foe(room, 5, 3)
    room.world.get_component(monk, "AI").behavior = "idle"
    assert room.bump() == [t("fit.coals_idle")]


@pytest.mark.parametrize("seat", ["bench", "stool", "chair", "armchair"])
def test_one_gets_ones_breath_back_once_a_day(seat):
    room = Room(seat)
    room.search()
    hp = room.of("Health").current
    assert hp > 5
    room.search()
    assert room.of("Health").current == hp


def test_ore_wants_a_pick(lucky):
    room = Room("ore")
    assert room.bump() == [t("fit.ore_no_pick")]
    room.give("pickaxe")
    room.bump()
    assert len(room.lying()) == 1 and room.level.decor[0].used


def test_a_circle_protects_or_calls(monkeypatch, lucky):
    room = Room("magic-circle")
    assert room.search() == [t("fit.circle_guards")]
    assert room.of("StatusEffect").protected > 0
    monkeypatch.setattr(fit, "d20", lambda: 1)
    room = Room("magic-circle")
    assert room.search() == [t("fit.circle_calls")]
    assert len(list(room.world.query("AI", "Position"))) == 1


def test_a_niche_may_not_be_quite_empty(monkeypatch):
    monkeypatch.setattr(fit, "d20", lambda: 1)
    room = Room("burial-niche")
    assert room.search() == [t("fit.niche_wakes")]


def test_animals_like_to_be_patted():
    for beast in ("sheep", "pig", "chicken", "horse"):
        assert THINGS[beast].use == "pat"
    assert len(Room("horse").search()) == 1


def test_there_is_something_on_tables_and_carts():
    for thing, use in (("table", "leavings"), ("cart", "cargo"),
                       ("torture-rack", "grim")):
        assert THINGS[thing].use == use and FINDS[use]


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_every_word_is_translated(lang):
    i18n_init(lang)
    for key in fit.WORDS:
        assert t(key) != key, key
