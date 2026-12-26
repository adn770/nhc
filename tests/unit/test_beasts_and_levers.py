"""Beasts can be fed, levers pulled, and strange fountains drunk from."""

from __future__ import annotations

import asyncio
import random

import pytest

from nhc.ai.behavior import decide_action
from nhc.core.actions import ThrowAction, _fittings, _ranged
from nhc.dungeon.furnish import furnish_level
from nhc.dungeon.model import LevelMetadata
from nhc.entities.components import AI, Poison, Position
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init as i18n_init, t
from nhc.utils.rng import set_seed

from tests.unit.test_household import Room
from tests.unit.test_missiles import _foe, _throw


@pytest.fixture(autouse=True)
def _ready():
    i18n_init("en")
    EntityRegistry.discover_all()
    set_seed(3)


def _beast(room, kind="wolf", x=6):
    parts = EntityRegistry.get_creature(kind)
    parts["Position"] = Position(x, 3, "t")
    parts["AI"].state = "engaged"
    return room.world.create_entity(parts)


def _feed(room, beast, roll, monkeypatch, food="dried_meat"):
    monkeypatch.setattr(_ranged, "d20", lambda: roll)
    return _throw(room, room.give(food), beast)


def test_a_fed_beast_becomes_a_companion(monkeypatch):
    room = Room()
    wolf = _beast(room)
    _feed(room, wolf, 20, monkeypatch)
    friend = room.world.get_component(wolf, "Henchman")
    assert friend.hired and friend.owner == room.hero and friend.beast
    assert room.world.get_component(wolf, "AI").behavior == "henchman"
    assert not room.world.has_component(wolf, "BlocksMovement")
    orc = _foe(room, 7)
    assert decide_action(wolf, room.world, room.level, room.hero).target == orc


def test_a_middling_throw_only_calms_it(monkeypatch):
    room = Room()
    wolf = _beast(room)
    _feed(room, wolf, 13, monkeypatch)
    assert room.world.get_component(wolf, "Henchman") is None
    assert room.world.get_component(wolf, "AI").behavior == "idle"


def test_a_bad_one_wins_a_moment(monkeypatch):
    room = Room()
    wolf = _beast(room)
    _feed(room, wolf, 2, monkeypatch)
    assert room.world.get_component(wolf, "AI").behavior == "aggressive_melee"
    assert room.world.get_component(wolf, "StatusEffect").paralyzed > 0


@pytest.mark.parametrize("kind", ["goblin", "werewolf", "skeleton"])
def test_not_everything_can_be_tamed(kind, monkeypatch):
    room = Room()
    other = _beast(room, kind)
    said = _feed(room, other, 20, monkeypatch)
    assert room.world.get_component(other, "Henchman") is None
    assert t("beast.not_hungry") in said


def test_there_is_room_for_two_companions(monkeypatch):
    room = Room()
    wolves = [_beast(room, x=x) for x in (5, 6, 7)]
    for wolf in wolves:
        _feed(room, wolf, 20, monkeypatch)
    assert [room.world.has_component(w, "Henchman") for w in wolves] == [
        True, True, False]


def test_a_beast_asks_for_no_pay():
    from types import SimpleNamespace

    from nhc.core.game import Game
    from nhc.entities.components import Henchman

    room = Room()
    wolf = _beast(room)
    friend = Henchman(hired=True, owner=room.hero, beast=True, xp=1000)
    room.world.add_component(wolf, "Henchman", friend)
    said = []
    Game._check_henchman_level_up(SimpleNamespace(
        world=room.world, player_id=room.hero,
        renderer=SimpleNamespace(add_message=said.append)), wolf, friend)
    assert friend.hired and friend.level == 2 and len(said) == 1


# ── levers ───────────────────────────────────────────────────

def test_a_lever_opens_the_nearest_secret_door_then_a_locked_one():
    room = Room("lever", "lever", "lever")
    room.level.tile_at(8, 8).feature = "door_secret"
    room.level.tile_at(0, 0).feature = "door_locked"
    assert room.bump() == [t("fit.lever_secret")]
    assert room.level.tile_at(8, 8).feature == "door_closed"
    room.of("Position").y = 4
    assert room.bump() == [t("fit.lever_lock")]
    assert room.level.tile_at(0, 0).feature == "door_closed"
    room.of("Position").y = 5
    assert room.bump()[0] in (t("fit.lever_nothing"), t("fit.lever_cage"))


def test_a_lever_stays_down():
    room = Room("lever")
    room.level.tile_at(8, 8).feature = "door_secret"
    room.bump()
    room.level.tile_at(8, 8).feature = "door_secret"
    room.bump()
    assert room.level.tile_at(8, 8).feature == "door_secret"


# ── strange fountains ────────────────────────────────────────

def _dungeon(*things):
    room = Room(*things)
    room.level.metadata = LevelMetadata(theme="dungeon")
    return room


def test_dungeon_fountains_do_all_sorts_of_things():
    said = set()
    for seed in range(60):
        set_seed(seed)
        said.add(_dungeon("fountain").bump()[0].split("(")[0].split(":")[0])
    assert len(said) == len(_fittings.WATERS)


@pytest.mark.parametrize("what", sorted(_fittings.WATERS))
def test_what_the_water_does(what, monkeypatch):
    monkeypatch.setattr(_fittings, "_water", lambda: what)
    room = _dungeon("fountain")
    room.bump()
    status = room.world.get_component(room.hero, "StatusEffect")
    assert {
        "heals": lambda: room.of("Health").current == 30,
        "sick": lambda: isinstance(room.of("Poison"), Poison),
        "coins": lambda: "gold" in str(room.world.query(
            "Gold", "Position")) or room.of("Player").gold > 0
        or bool(room.lying()),
        "bless": lambda: status.blessed > 0,
        "eyes": lambda: status.infravision > 0,
        "dizzy": lambda: status.confused > 0,
        "skin": lambda: status.protected > 0,
    }[what]()


def test_town_fountains_are_only_water():
    room = Room("fountain")
    room.level.metadata = LevelMetadata(theme="town")
    assert room.bump() == [t("action.well_drink.healed")]


# ── what is in the rooms ─────────────────────────────────────

def test_common_rooms_are_furnished_too_and_differ():
    from nhc.dungeon.generator import GenerationParams
    from nhc.dungeon.pipeline import generate_level

    common, bare, things = 0, 0, set()
    for seed in range(8):
        level = generate_level(GenerationParams(
            width=90, height=45, depth=2, seed=seed, theme="dungeon"))
        for room in level.rooms:
            if "standard" not in room.tags:
                continue
            inside = {d.thing for d in level.decor
                      if (d.x, d.y) in room.floor_tiles()}
            common += bool(inside)
            bare += not inside
            things |= inside
    assert common > 10 and bare > 10 and len(things) > 25


def test_where_there_is_a_secret_door_there_may_be_a_lever():
    from tests.unit.test_placing import _room

    levers = [0, 0]
    for secret in (0, 1):
        for seed in range(30):
            level = _room(tag="corridor")
            if secret:
                level.tile_at(11, 4).feature = "door_secret"
            furnish_level(level, seed)
            levers[secret] += any(d.thing == "lever" for d in level.decor)
    assert levers[0] == 0 and 5 < levers[1] < 30


def test_a_room_under_water_has_no_lever():
    from nhc.dungeon.model import Terrain
    from tests.unit.test_placing import _room

    level = _room(tag="corridor")
    for x, y in level.rooms[0].floor_tiles():
        level.tile_at(x, y).terrain = Terrain.WATER
    level.tile_at(11, 4).feature = "door_secret"
    for seed in range(9):
        furnish_level(level, seed)
    assert level.decor == []


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_words(lang):
    i18n_init(lang)
    for key in _ranged.BEAST_WORDS + _fittings.WORDS:
        assert t(key) != key


def test_a_secret_door_may_have_a_plate_and_not_a_lever():
    from nhc.dungeon.furnish import _put_lever
    from nhc.dungeon.model import Rect, RectShape, Room as Hall

    put = set()
    for n in range(40):
        level = Room().level
        level.id = f"floor{n}"
        level.rooms = [Hall("hall", Rect(1, 1, 7, 7), RectShape())]
        level.tile_at(0, 4).feature = "door_secret"
        _put_lever(level, random.Random(n))
        assert len(level.decor) <= 1
        put |= {d.thing for d in level.decor}
    assert put == {"lever", "pressure-plate"}
