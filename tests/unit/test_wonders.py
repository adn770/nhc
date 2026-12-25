"""Cocoons, sand, consoles, beds of cold and bells."""

from __future__ import annotations

import pytest

from nhc.core.actions import _wonders as wonders
from nhc.dungeon.generator import GenerationParams
from nhc.dungeon.pipeline import generate_level
from nhc.entities.components import (
    AI, Description, Health, Position, Undead,
)
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init, t
from nhc.utils.rng import set_seed

from tests.unit.test_household import Room


@pytest.fixture(autouse=True)
def _ready():
    init("en")
    EntityRegistry.discover_all()
    set_seed(3)
    yield
    init("en")


def rolls(monkeypatch, value):
    monkeypatch.setattr(wonders, "d20", lambda: value)


def foes(room):
    return [e for e, _ in room.world.query("AI")]


def use(room):
    """Bump into it, or search on it if one walks over it."""
    decor = room.level.decor[0]
    if room.level.tile_at(decor.x, decor.y).blocked:
        return room.bump()
    room.of("Position").x = decor.x
    return room.search()


def test_a_cocoon_may_bite(monkeypatch):
    rolls(monkeypatch, 1)
    room = Room("cocoon")
    assert t("wonder.cocoon_bites") in use(room)
    assert len(foes(room)) == 1
    rolls(monkeypatch, 20)
    room = Room("cocoon")
    use(room)
    assert not foes(room) and room.level.decor[0].used


def test_sand_hastens_or_dizzies(monkeypatch):
    rolls(monkeypatch, 20)
    room = Room("hourglass")
    assert t("wonder.sand_fast") in use(room)
    assert room.of("StatusEffect").hasted == wonders.QUICK
    rolls(monkeypatch, 1)
    room = Room("hourglass")
    use(room)
    assert room.of("StatusEffect").confused == wonders.DIZZY


def test_a_console_shows_the_place_or_stings_and_can_be_tried_again(
        monkeypatch):
    rolls(monkeypatch, 1)
    room = Room("console", hp=1)
    use(room)
    assert room.of("Health").current == 1, "it never kills"
    assert not room.level.tile_at(8, 8).explored
    rolls(monkeypatch, 20)
    assert t("wonder.console_map") in use(room)
    assert room.level.tile_at(8, 8).explored


@pytest.mark.parametrize("luck, key", [(1, "pod_wakes"), (20, "pod_heals")])
def test_who_sleeps_in_the_cold(monkeypatch, luck, key):
    rolls(monkeypatch, luck)
    room = Room("cryo-pod")
    assert t(f"wonder.{key}", hp=25) in use(room)
    assert bool(foes(room)) == (key == "pod_wakes")
    assert (room.of("Health").current == 30) == (key == "pod_heals")


@pytest.mark.parametrize("thing", ["bell", "gong"])
def test_a_bell_stops_the_dead_and_only_them(thing):
    room = Room(thing)

    def foe(x, y, **parts):
        return room.world.create_entity({
            "AI": AI(behavior="aggressive_melee"),
            "Position": Position(x, y, "t"), "Health": Health(9, 9),
            "Description": Description(name="foe"), **parts})

    use(room)
    assert not room.level.decor[0].used, "it can wait for them"
    dead, alive = foe(7, 7, Undead=Undead()), foe(6, 6)
    use(room)
    status = room.world.get_component(dead, "StatusEffect")
    assert status.paralyzed >= wonders.STUNNED
    assert room.world.get_component(alive, "StatusEffect") is None
    assert room.level.decor[0].used


def test_a_pile_of_coins_is_worth_taking():
    room = Room("coins")
    use(room)
    assert any(room.world.has_component(e, "Gold")
               for e, _ in room.world.query("Position"))


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_all_is_said(lang):
    init(lang)
    for key in wonders.WORDS:
        assert t(key) != key


def test_stairs_are_not_put_in_a_special_room_or_on_furniture():
    from nhc.core.game import _kept_squares

    some = False
    for seed in range(8):
        level = generate_level(GenerationParams(
            width=60, height=30, depth=9, seed=seed, theme="cave",
            special_rooms=1.0))
        kept = _kept_squares(level)
        for room in level.rooms:
            if "special" in room.tags:
                some = True
                assert room.floor_tiles() <= kept
        assert all((x, y) in kept for x, y, tile in level.iter_world()
                   if tile.blocked)
    assert some


# ── What opens when all is done ────────────────────────────────


@pytest.mark.parametrize("kind", ["sealed-tomb", "three-idols"])
def test_the_vault_opens_once_every_stone_has_been_touched(
        kind, monkeypatch):
    from nhc.core.actions._nature import Spot, work
    from nhc.dungeon.generators import _special
    from nhc.entities.components import Health, Player, Stats
    from nhc.core.ecs import World

    monkeypatch.setattr(_special, "kinds_for", lambda *_: {kind: 1.0})
    level = next(lv for lv in (generate_level(GenerationParams(
        width=80, height=40, depth=3, seed=s, special_rooms=1.0))
        for s in range(20)) if any(kind in r.tags for r in lv.rooms))
    room = next(r for r in level.rooms if kind in r.tags)
    vault = next(r for r in level.rooms if r.id == f"{room.id}.1")
    door = next(level.tile_at(*s) for s in vault.floor_tiles()
                if level.tile_at(*s).feature)
    assert door.feature == "door_secret" and door.door_style
    own = room.floor_tiles()
    stones = [d for d in level.decor
              if d.thing == room.seal and (d.x, d.y) in own]
    assert len(stones) >= 3
    world = World()
    hero = world.create_entity({
        "Player": Player(), "Position": Position(0, 0, level.id),
        "Stats": Stats(), "Health": Health(9, 9)})
    said = []
    for n, stone in enumerate(stones):
        assert door.feature == "door_secret", n
        said = [e.text for e in work(Spot(
            world, level, hero, stone.thing, stone.x, stone.y, stone))
            if hasattr(e, "text")]
    assert door.feature == "door_closed"
    assert t("wonder.vault_opens") in said
