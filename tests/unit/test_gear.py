"""Adventuring gear: what the pack is good for."""

from __future__ import annotations

import asyncio

import pytest

from nhc.core.actions import MoveAction, UseItemAction
from nhc.core.actions import _gear as gear
from nhc.core.events import CreatureDied, MessageEvent
from nhc.entities.components import (
    AI, BlocksMovement, Description, Health, Henchman, Position, Stats, Trap,
    Undead,
)
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init as i18n_init, t
from nhc.utils.rng import set_seed

from tests.unit.test_household import Room, _map


@pytest.fixture(autouse=True)
def _ready():
    i18n_init("en")
    EntityRegistry.discover_all()
    set_seed(3)


@pytest.fixture
def lucky(monkeypatch):
    monkeypatch.setattr(gear, "d20", lambda: 20)


def _foe(room, x=6, y=3, hp=30, dex=-30, **parts):
    return room.world.create_entity({
        "AI": AI(behavior="aggressive_melee", state="engaged"),
        "Position": Position(x, y, "t"), "Stats": Stats(dexterity=dex),
        "Health": Health(current=hp, maximum=hp),
        "BlocksMovement": BlocksMovement(),
        "Description": Description(name="orc"), **parts})


def _use(room, item):
    action = UseItemAction(room.hero, item, hex_world=room.hex_world)
    assert asyncio.run(action.validate(room.world, room.level))
    events = asyncio.run(action.execute(room.world, room.level))
    return [e.text for e in events if isinstance(e, MessageEvent)]


def _walk(room, who, dx, dy):
    return asyncio.run(
        MoveAction(who, dx, dy).execute(room.world, room.level))


def test_a_trap_kills_a_creature_for_good():
    room = Room()
    orc = _foe(room, 6, 6, hp=1)
    room.world.create_entity({
        "Trap": Trap(damage="3d6", dc=12, effect="pit"),
        "Position": Position(6, 5, "t"),
        "Description": Description(name="pit")})
    events = _walk(room, orc, 0, -1)
    assert any(isinstance(e, CreatureDied) for e in events)
    assert room.world.get_component(orc, "Health") is None


@pytest.mark.parametrize("kind", sorted(gear.SNARES))
def test_what_is_laid_catches_who_follows(kind):
    room = Room(items=(kind, "tinderbox"))
    _use(room, room.of("Inventory").slots[0])
    assert kind not in room.carried()
    _walk(room, room.hero, -1, 0)
    orc = _foe(room, 4, 3)
    _walk(room, orc, -1, 0)
    status = room.world.get_component(orc, "StatusEffect")
    hurt = room.world.get_component(orc, "Health").current < 30
    snare = gear.SNARES[kind]
    assert hurt == bool(snare.damage)
    assert (status is not None and status.webbed > 0) == bool(snare.held)
    assert not [p for _, _, p in room.world.query("Trap", "Position")
                if (p.x, p.y) == (3, 3)]
    assert ("bear_trap" in room.lying()) == (kind == "bear_trap")


def test_who_laid_it_and_their_friends_step_over_it():
    room = Room(items=("bear_trap",))
    _use(room, room.of("Inventory").slots[0])
    friend = _foe(room, 4, 3, Henchman=Henchman(hired=True, owner=room.hero))
    _walk(room, room.hero, -1, 0)
    _walk(room, friend, -1, 0)
    _walk(room, friend, 0, 1)
    _walk(room, room.hero, 1, 0)
    assert room.of("Health").current == 5
    assert room.world.get_component(friend, "Health").current == 30


def test_a_kill_by_a_snare_is_the_heros():
    room = Room(items=("bear_trap",))
    _use(room, room.of("Inventory").slots[0])
    _walk(room, room.hero, -1, 0)
    events = _walk(room, _foe(room, 4, 3, hp=1), -1, 0)
    died = [e for e in events if isinstance(e, CreatureDied)]
    assert [e.killer for e in died] == [room.hero]


def test_two_snares_do_not_fit_in_one_square():
    room = Room(items=("nails", "grease"))
    nails, grease = room.of("Inventory").slots
    _use(room, nails)
    assert _use(room, grease) == [t("gear.no_room")]
    assert room.carried() == ["grease"]


@pytest.mark.parametrize("kind", ["nails", "glass_marbles"])
def test_what_is_scattered_covers_the_squares_around(kind):
    from nhc.dungeon.model import Terrain

    room = Room(items=(kind,))
    room.level.tile_at(3, 2).terrain = Terrain.WALL
    _use(room, room.of("Inventory").slots[0])
    assert {(p.x, p.y) for _, _, p in room.world.query(
        "Trap", "Position")} == {(3, 3), (2, 3), (4, 3), (3, 4)}


def test_oil_needs_a_flame():
    room = Room(items=("lamp_oil",))
    assert _use(room, room.of("Inventory").slots[0]) == [t("gear.no_flame")]
    assert room.carried() == ["lamp_oil"]


def test_a_net_falls_over_the_nearest():
    room = Room(items=("net",))
    net = room.of("Inventory").slots[0]
    assert _use(room, net) == [t("gear.nobody")]
    near, far = _foe(room, 5, 3), _foe(room, 7, 3)
    _use(room, net)
    assert room.world.get_component(near, "StatusEffect").webbed > 0
    assert room.world.get_component(far, "StatusEffect") is None
    at = room.world.get_component(net, "Position")
    assert (at.x, at.y) == (5, 3) and room.carried() == []


@pytest.mark.parametrize("kind", ["iron_stakes", "wooden_stakes"])
def test_stakes_hold_a_door_shut(kind):
    room = Room(items=(kind,))
    stakes = room.of("Inventory").slots[0]
    assert _use(room, stakes) == [t("gear.no_door")]
    room.level.tile_at(4, 3).feature = "door_closed"
    assert _use(room, stakes) == [t("gear.spiked")]
    assert room.level.tile_at(4, 3).feature == "door_locked"
    assert room.carried() == []


def test_a_holy_symbol_turns_the_dead_once(lucky):
    room = Room(items=("holy_symbol",))
    dead, orc = _foe(room, 6, 3, Undead=Undead()), _foe(room, 6, 5)
    symbol = room.of("Inventory").slots[0]
    _use(room, symbol)
    state = lambda e: room.world.get_component(e, "AI").state
    assert (state(dead), state(orc)) == ("fleeing", "engaged")
    assert _use(room, symbol) == [t("gear.nothing_to_turn")]
    assert room.carried() == ["holy_symbol"]


def test_a_horn_frightens_the_faint_of_heart(monkeypatch):
    monkeypatch.setattr(gear, "morale_check", lambda m: m > 7)
    room = Room(items=("horn",))
    coward, brave = _foe(room, 6, 3), _foe(room, 6, 5)
    room.world.get_component(brave, "AI").morale = 10
    peasant = _foe(room, 2, 5)
    room.world.get_component(peasant, "AI").behavior = "idle"
    _use(room, room.of("Inventory").slots[0])
    states = [room.world.get_component(e, "AI").state
              for e in (coward, brave, peasant)]
    assert states == ["fleeing", "engaged", "engaged"]


def test_a_pole_finds_traps_two_squares_away():
    room = Room(items=("pole",))
    pole = room.of("Inventory").slots[0]
    assert _use(room, pole) == [t("gear.pole_nothing")]
    traps = [room.world.create_entity({
        "Trap": Trap(damage="1d6", dc=30), "Position": Position(x, 3, "t"),
        "Description": Description(name="pit")}) for x in (5, 6)]
    said = _use(room, pole)
    hidden = [room.world.get_component(e, "Trap").hidden for e in traps]
    assert hidden == [False, True] and "pit" in said[0]


@pytest.mark.parametrize("kind", ["tent", "sleeping_bag"])
def test_one_can_camp_once_a_day(kind, lucky):
    room = Room(items=(kind,))
    bag = room.of("Inventory").slots[0]
    _use(room, bag)
    assert room.of("Health").current > 5
    assert _use(room, bag) == [t("house.sleep_not_tired")]


def test_a_bad_night(monkeypatch):
    monkeypatch.setattr(gear, "d20", lambda: 1)
    room = Room(items=("tent",))
    assert t("gear.bad_night") in _use(room, room.of("Inventory").slots[0])
    assert len(list(room.world.query("AI", "Position"))) == 1


def test_incense_brings_a_blessing():
    room = Room(items=("incense", "torch"))
    _use(room, room.of("Inventory").slots[0])
    assert room.of("StatusEffect").blessed > 0
    assert room.carried() == ["torch"]


def test_a_spyglass_shows_the_land_once_a_day():
    room = Room(items=("spyglass",))
    glass = room.of("Inventory").slots[0]
    assert _use(room, glass) == [t("gear.nothing_far")]
    room.hex_world = _map()
    _use(room, glass)
    assert len(room.hex_world.revealed) >= 6


def test_every_piece_of_gear_exists_and_what_is_no_gear_is_not_used():
    for kind in gear.GEAR:
        assert EntityRegistry.get_item(kind)
    room = Room(items=("chalk",))
    action = UseItemAction(room.hero, room.of("Inventory").slots[0])
    assert not asyncio.run(action.validate(room.world, room.level))


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_every_word_is_translated(lang):
    i18n_init(lang)
    for key in gear.WORDS:
        assert t(key) != key, key


def test_the_web_client_offers_to_use_it():
    from nhc.rendering.web_client import item_types

    room = Room(items=("net", "chalk", "bread"))
    types = [item_types(room.world, i) for i in room.of("Inventory").slots]
    assert types == [["tool"], [], ["consumable", "throwable"]]


@pytest.mark.parametrize("kind", ["bell", "whistle"])
def test_a_noise_brings_who_hears_it_into_the_snare(kind):
    from nhc.ai.behavior import decide_action

    room = Room(items=(kind,))
    room = _hall(room)      # they are too far to see one
    orc = _foe(room, 20, 3)
    room.world.get_component(orc, "AI").state = "unaware"
    decide = lambda: decide_action(orc, room.world, room.level, room.hero)
    assert decide() is None
    _use(room, room.of("Inventory").slots[0])
    room.of("Position").x = 1       # and one slips away
    for _ in range(30):
        action = decide()
        if action is None:
            break
        asyncio.run(action.execute(room.world, room.level))
    ai = room.world.get_component(orc, "AI")
    assert room.world.get_component(orc, "Position").x <= 10
    assert ai.heard is None


def _hall(room):
    from nhc.dungeon.model import Level, Terrain, Tile
    level = Level.create_empty("t", "t", 1, 24, 7)
    for x, y, _ in list(level.iter_world()):
        level.set_tile(x, y, Tile(Terrain.FLOOR))
    room.level = level
    return room


def test_townsfolk_do_not_come_to_a_bell():
    room = Room(items=("bell",))
    monk = _foe(room, 6, 6)
    room.world.get_component(monk, "AI").behavior = "idle"
    _use(room, room.of("Inventory").slots[0])
    assert room.world.get_component(monk, "AI").heard is None


@pytest.mark.parametrize("luck", [1, 20])
def test_who_is_missed_or_caught_has_an_article(luck, monkeypatch):
    from nhc.entities.registry import EntityRegistry
    monkeypatch.setattr(gear, "d20", lambda: luck)
    i18n_init("ca")
    room = Room(items=("net",))
    parts = EntityRegistry.get_creature("goblin")
    parts["Position"] = Position(5, 3, "t")
    room.world.create_entity(parts)
    said = _use(room, room.of("Inventory").slots[0])[0].lower()
    assert "el goblin" in said


def test_one_gives_up_on_a_noise_out_of_reach():
    from nhc.ai.behavior import decide_action
    from nhc.dungeon.model import Terrain

    room = _hall(Room(items=("bell",)))
    for y in range(7):
        room.level.tile_at(14, y).terrain = Terrain.WALL
    orc = _foe(room, 20, 3)
    _use(room, room.of("Inventory").slots[0])
    assert decide_action(orc, room.world, room.level, room.hero) is None
    assert room.world.get_component(orc, "AI").heard is None


def test_who_is_out_of_sight_comes_to_the_bell_in_the_game_itself():
    from types import SimpleNamespace
    from nhc.core.game import Game

    room = _hall(Room(items=("bell",)))
    orc = _foe(room, 20, 3)
    game = SimpleNamespace(world=room.world, level=room.level,
                           player_id=room.hero, turn=1)
    turns = lambda: asyncio.run(Game._collect_creature_actions(game))
    assert not turns()
    _use(room, room.of("Inventory").slots[0])
    assert [a.actor for a, _ in turns()] == [orc]


def test_a_noise_is_followed_round_many_corners():
    from nhc.ai.behavior import decide_action
    from nhc.dungeon.model import Terrain

    room = _hall(Room(items=("bell",)))
    for x in range(5, 23, 2):       # a maze that winds up and down
        for y in range(7):
            if y != (0 if x % 4 == 1 else 6):
                room.level.tile_at(x, y).terrain = Terrain.WALL
    orc = _foe(room, 23, 3)
    _use(room, room.of("Inventory").slots[0])
    for _ in range(120):
        action = decide_action(orc, room.world, room.level, room.hero)
        if action is None:
            break
        asyncio.run(action.execute(room.world, room.level))
    assert room.world.get_component(orc, "Position").x <= 11


def _behind_a_door(room):
    """A wall across the hall at x=8, with a closed door in it."""
    from nhc.dungeon.model import Terrain

    room = _hall(room)
    for y in range(7):
        if y != 3:
            room.level.tile_at(8, y).terrain = Terrain.WALL
    room.level.tile_at(8, 3).feature = "door_closed"
    return room


def test_all_of_them_come_through_the_door():
    """Though it is close enough to give chase, and there is a queue."""
    from types import SimpleNamespace
    from nhc.core.game import Game

    room = _behind_a_door(Room(items=("bell",)))
    orcs = [_foe(room, x, y) for x, y in ((14, 2), (15, 3), (16, 4))]
    for orc in orcs:
        room.world.get_component(orc, "AI").faction = "goblinoid"
    game = SimpleNamespace(world=room.world, level=room.level,
                           player_id=room.hero, turn=1)
    _use(room, room.of("Inventory").slots[0])
    room.of("Health").current = room.of("Health").maximum = 999
    for _ in range(40):
        for action, _ in asyncio.run(Game._collect_creature_actions(game)):
            if asyncio.run(action.validate(room.world, room.level)):
                asyncio.run(action.execute(room.world, room.level))
    xs = [room.world.get_component(o, "Position").x for o in orcs]
    assert max(xs) < 8, xs


# ── the rest of the pack ─────────────────────────────────────

def _helpless(room, x=4, y=3):
    from nhc.entities.components import StatusEffect
    return _foe(room, x, y, StatusEffect=StatusEffect(webbed=5))


@pytest.mark.parametrize("kind", ["drill", "mirror"])
def test_one_can_see_who_is_behind_a_door(kind):
    room = _behind_a_door(Room(items=(kind,)))
    item = room.of("Inventory").slots[0]
    assert _use(room, item) == [t("gear.no_door")]
    room.of("Position").x = 7
    assert _use(room, item) == [t("gear.peek_nobody")]
    _foe(room, 12, 3), _foe(room, 13, 3)
    assert "orc (2)" in _use(room, item)[0]


@pytest.mark.parametrize("kind", ["metal_file", "saw"])
def test_a_lock_can_be_cut(kind, lucky):
    room = Room(items=(kind,))
    item = room.of("Inventory").slots[0]
    assert _use(room, item) == [t("gear.no_lock")]
    room.level.tile_at(4, 3).feature = "door_locked"
    _use(room, item)
    assert room.level.tile_at(4, 3).feature == "door_closed"


@pytest.mark.parametrize("kind", ["padlock", "chain"])
def test_a_door_can_be_locked(kind):
    room = Room(items=(kind,))
    room.level.tile_at(4, 3).feature = "door_closed"
    _use(room, room.of("Inventory").slots[0])
    assert room.level.tile_at(4, 3).feature == "door_locked"


@pytest.mark.parametrize("kind", ["manacles", "rope"])
def test_the_helpless_are_taken_prisoner_for_one_reward(kind, lucky):
    from nhc.core.actions._death import strike_dead

    room = Room(items=(kind,))
    item = room.of("Inventory").slots[0]
    free = _foe(room, 4, 4)
    assert _use(room, item) == [t("gear.nobody_helpless")]
    held = _helpless(room)
    _use(room, item)
    ai = room.world.get_component(held, "AI")
    assert ai.behavior == "idle" and room.of("Player").xp > 0
    assert room.world.get_component(free, "AI").behavior != "idle"
    events = []
    strike_dead(room.world, held, room.hero, events)
    assert events[0].max_hp == 0


def test_a_hook_fetches_what_is_out_of_reach():
    room = Room(items=("grappling_hook",))
    hook = room.of("Inventory").slots[0]
    assert _use(room, hook) == [t("gear.nothing_to_fetch")]
    rope = EntityRegistry.get_item("rope")
    rope["Position"] = Position(7, 3, "t")
    room.world.create_entity(rope)
    _use(room, hook)
    assert room.lying() == ["rope"]


def test_garlic_and_wolfsbane_keep_their_own_enemies_off(lucky):
    for herb, parts, kind in (("garlic", {"Undead": Undead()}, None),
                              ("wolfsbane", {}, "wolf")):
        room = Room(items=(herb,))
        if kind:
            made = EntityRegistry.get_creature(kind)
            made["Position"] = Position(6, 3, "t")
            foe = room.world.create_entity(made)
        else:
            foe = _foe(room, **parts)
        orc = _foe(room, 6, 6)
        _use(room, room.of("Inventory").slots[0])
        assert room.world.get_component(foe, "AI").state == "fleeing"
        assert room.world.get_component(orc, "AI").state == "engaged"
        assert room.carried() == []


def test_paint_hides_one_and_a_bladder_lets_one_dive():
    room = Room(items=("face_paint", "air_bladder"))
    paint, bladder = list(room.of("Inventory").slots)
    _use(room, paint)
    _use(room, bladder)
    status = room.of("StatusEffect")
    assert status.invisible > 0 and status.water_breathing > 0


def test_false_jewels_distract_the_greedy():
    room = Room(items=("fake_jewels",))
    greedy, beast = _foe(room, 5, 3), _foe(room, 5, 5)
    room.world.get_component(greedy, "AI").faction = "goblinoid"
    room.world.get_component(beast, "AI").faction = "beast"
    _use(room, room.of("Inventory").slots[0])
    held = [getattr(room.world.get_component(e, "StatusEffect"),
                    "paralyzed", 0) for e in (greedy, beast)]
    assert held[0] > 0 and held[1] == 0


def test_light_burns_something():
    room = Room(items=("candles", "tinderbox", "lantern", "lamp_oil"))
    candles, _, lantern, _ = list(room.of("Inventory").slots)
    _use(room, candles)
    short = room.of("StatusEffect").infravision
    _use(room, lantern)
    assert 0 < short < room.of("StatusEffect").infravision
    assert room.carried() == ["tinderbox", "lantern"]
    assert _use(room, lantern) == [t("gear.no_oil")]


def test_a_drink_of_water_once_a_day():
    room = Room(items=("waterskin",))
    skin = room.of("Inventory").slots[0]
    _use(room, skin)
    assert room.of("Health").current > 5
    assert _use(room, skin) == [t("gear.skin_empty")]


def test_pans_and_a_flame_make_a_kitchen():
    room = Room(items=("pots_and_pans", "fish"))
    pans = room.of("Inventory").slots[0]
    assert _use(room, pans) == [t("gear.no_flame")]
    room.give("tinderbox")
    _use(room, pans)
    assert "fish" not in room.carried() and room.of("Hunger").current > 300


def test_a_diary_teaches_and_wants_ink():
    room = Room(items=("blank_book",))
    book = room.of("Inventory").slots[0]
    assert _use(room, book) == [t("gear.no_ink")]
    room.give("quill_and_ink")
    _use(room, book)
    xp = room.of("Player").xp
    assert xp > 0
    _use(room, book)
    assert room.of("Player").xp == xp


def test_dice_win_until_they_do_not(monkeypatch):
    room = Room(items=("loaded_dice",))
    dice = room.of("Inventory").slots[0]
    assert _use(room, dice) == [t("gear.dice_alone")]
    drunk = _foe(room, 4, 3)
    room.world.get_component(drunk, "AI").behavior = "idle"
    monkeypatch.setattr(gear, "d20", lambda: 15)
    _use(room, dice)
    assert room.of("Player").gold > 0
    monkeypatch.setattr(gear, "_rested", lambda *a: True)
    monkeypatch.setattr(gear, "d20", lambda: 1)
    _use(room, dice)
    assert room.world.get_component(drunk, "AI").behavior != "idle"
    assert room.carried() == []


def test_a_rod_is_used_beside_water():
    from nhc.dungeon.model import Terrain
    room = Room(items=("fishing_rod",))
    rod = room.of("Inventory").slots[0]
    assert _use(room, rod) == [t("gear.no_water")]
    room.level.tile_at(4, 3).terrain = Terrain.WATER
    assert _use(room, rod)[0] in (t("nature.fish_none"),
                                  t("nature.fish_caught"))
