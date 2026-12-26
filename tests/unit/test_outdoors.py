"""Towers to climb, springs to bathe in, and stars that fell."""

from __future__ import annotations

import pytest

from nhc.core.actions import _outdoors as outdoors
from nhc.core.actions._spot import Spot
from nhc.entities.registry import EntityRegistry
from nhc.hexcrawl.coords import HexCoord
from nhc.hexcrawl.model import Biome, HexCell, HexFeatureType, HexWorld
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
    monkeypatch.setattr(outdoors, "d20", lambda: value)


def _world() -> HexWorld:
    hw = HexWorld(pack_id="t", seed=1, width=9, height=9)
    for q in range(-3, 4):
        for r in range(-3, 4):
            hw.cells[HexCoord(q, r)] = HexCell(
                coord=HexCoord(q, r), biome=Biome.HILLS)
    hw.exploring_hex = HexCoord(0, 0)
    hw.reveal(HexCoord(0, 0))
    return hw


def work(room, thing, hex_world=None):
    spot = Spot(room.world, room.level, room.hero, thing, 4, 3, None,
                hex_world)
    return outdoors.WORKS[thing_use(thing)](spot)


def thing_use(thing):
    from nhc.rendering.things import THINGS
    return THINGS[thing].use


@pytest.mark.parametrize("roll, key", [
    (2, "toad_croak"), (9, "toad_coins"), (18, "toad_luck")])
def test_one_never_knows_with_a_toad_of_stone(monkeypatch, roll, key):
    rolls(monkeypatch, roll)
    room = Room("stone-toad")
    said, spent = work(room, "stone-toad")
    assert spent and len(said) == 1
    start = t(f"outdoors.{key}", items="@").split("@")[0]
    assert said[0].startswith(start)
    status = room.world.get_component(room.hero, "StatusEffect")
    assert (status is not None and status.blessed > 0) == (
        key == "toad_luck")


def test_the_cube_shows_a_place_or_gives_eyes_or_is_too_much(monkeypatch):
    hw = _world()
    hw.cells[HexCoord(3, 0)].feature = HexFeatureType.CITY
    rolls(monkeypatch, 20)
    work(Room("black-cube"), "black-cube", hw)
    assert HexCoord(3, 0) in hw.revealed
    for roll, what in ((9, "infravision"), (2, "confused")):
        rolls(monkeypatch, roll)
        room = Room("black-cube")
        assert work(room, "black-cube", hw)[1]
        status = room.world.get_component(room.hero, "StatusEffect")
        assert getattr(status, what) > 0


@pytest.mark.parametrize("beast", ["frog", "toad", "lizard"])
def test_small_beasts_get_away(beast):
    assert work(Room(beast), beast) == ([t(f"outdoors.{beast}")], True)


def test_from_a_tower_one_sees_the_land_about():
    hw = _world()
    said, spent = work(Room("watchtower"), "watchtower", hw)
    assert spent and len(hw.revealed) >= 7
    assert said == [t("outdoors.tower_view")]
    said, _ = work(Room("watchtower"), "watchtower", hw)
    assert said == [t("outdoors.tower_known")]


def test_a_tree_shows_a_place_or_drops_one(monkeypatch):
    hw = _world()
    hw.cells[HexCoord(2, 0)].feature = HexFeatureType.TOWER
    rolls(monkeypatch, 20)
    said, _ = work(Room("great-tree"), "great-tree", hw)
    assert HexCoord(2, 0) in hw.revealed and "tower" in said[0]
    said, _ = work(Room("great-tree"), "great-tree", hw)
    assert said == [t("outdoors.tree_leaves")]
    rolls(monkeypatch, 1)
    room = Room("great-tree", hp=1)
    _, spent = work(room, "great-tree", hw)
    assert not spent and room.of("Health").current == 1


def test_a_hot_spring_heals():
    room = Room("hot-spring", hp=1)
    _, spent = work(room, "hot-spring")
    assert spent and room.of("Health").current > 1


def test_a_fallen_star_wants_a_tool():
    said, spent = work(Room("fallen-star"), "fallen-star")
    assert not spent and said == [t("outdoors.star_hard")]
    room = Room("fallen-star", items=("pickaxe",))
    before = len(list(room.world.query("Description", "Position")))
    _, spent = work(room, "fallen-star")
    assert spent
    assert len(list(room.world.query("Description", "Position"))) > before


def test_tar_gives_up_what_it_holds_to_the_strong(monkeypatch):
    rolls(monkeypatch, 20)
    said, spent = work(Room("tar-pool"), "tar-pool")
    assert spent and said != [t("outdoors.tar_keeps")]
    rolls(monkeypatch, 1)
    assert work(Room("tar-pool"), "tar-pool") == (
        [t("outdoors.tar_keeps")], True)


def test_under_the_ice_there_are_fish_and_other_things(monkeypatch):
    rolls(monkeypatch, 15)
    assert work(Room("ice-hole"), "ice-hole") == (
        [t("outdoors.ice_dark")], False)
    said, spent = work(Room("ice-hole", items=("fishing_rod",)), "ice-hole")
    assert spent and said == [t("nature.fish_caught")]
    rolls(monkeypatch, 1)
    room = Room("ice-hole")
    said, spent = work(room, "ice-hole")
    assert spent and said == [t("outdoors.ice_hand")]
    assert len(list(room.world.query("AI"))) == 1


def test_behind_the_falls_there_is_a_hiding_place(monkeypatch):
    rolls(monkeypatch, 1)
    room = Room("cleft", hp=1)
    _, spent = work(room, "cleft")
    assert not spent and room.of("Health").current == 1
    rolls(monkeypatch, 20)
    _, spent = work(Room("cleft"), "cleft")
    assert spent


def _woken(room) -> int:
    return len(list(room.world.query("AI")))


def test_the_slab_of_a_barrow_wants_a_tool_or_a_strong_back(monkeypatch):
    rolls(monkeypatch, 1)
    room = Room("barrow-door")
    assert work(room, "barrow-door") == ([t("outdoors.barrow_sealed")], False)
    room = Room("barrow-door", items=("pickaxe",))
    said, spent = work(room, "barrow-door")
    assert spent and said[0] == t("outdoors.barrow_wakes") and _woken(room)
    rolls(monkeypatch, 20)
    room = Room("barrow-door")
    _, spent = work(room, "barrow-door")
    assert spent and not _woken(room)


def test_a_robber_may_still_be_in_a_robbed_barrow(monkeypatch):
    rolls(monkeypatch, 1)
    room = Room("open-barrow-door")
    assert work(room, "open-barrow-door") == (
        [t("outdoors.barrow_robber")], True)
    assert _woken(room)
    rolls(monkeypatch, 20)
    room = Room("open-barrow-door")
    assert work(room, "open-barrow-door")[1] and not _woken(room)


def test_a_covered_door_has_to_be_dug_out(monkeypatch):
    rolls(monkeypatch, 20)
    for door in ("turf-door", "snowy-turf-door", "ashen-turf-door"):
        assert work(Room(door), door) == ([t("outdoors.barrow_turf")], False)
        assert work(Room(door, items=("shovel",)), door)[1]


def test_one_goes_down_a_fallen_barrow_by_a_rope(monkeypatch):
    rolls(monkeypatch, 6)
    room = Room("barrow-pit", hp=9)
    _, spent = work(room, "barrow-pit")
    assert spent and room.of("Health").current < 9
    room = Room("barrow-pit", hp=9, items=("rope",))
    _, spent = work(room, "barrow-pit")
    assert spent and room.of("Health").current == 9


def test_nobody_goes_down_a_mine_without_a_light(monkeypatch):
    rolls(monkeypatch, 20)
    assert work(Room("mine-mouth"), "mine-mouth") == (
        [t("outdoors.mine_dark")], False)
    room = Room("mine-mouth", items=("torch",))
    assert work(room, "mine-mouth")[1] and not _woken(room)
    rolls(monkeypatch, 1)
    room = Room("mine-mouth", items=("torch",))
    assert work(room, "mine-mouth") == ([t("outdoors.mine_wakes")], True)
    assert _woken(room)


def test_another_fire_answers_a_beacon():
    hw = _world()
    assert work(Room("beacon"), "beacon", hw) == (
        [t("outdoors.beacon_cold")], False)
    lit = Room("beacon", items=("torch",))
    assert work(lit, "beacon", hw) == ([t("outdoors.beacon_alone")], True)
    hw.cells[HexCoord(3, 0)].feature = HexFeatureType.KEEP
    said, spent = work(lit, "beacon", hw)
    assert spent and HexCoord(3, 0) in hw.revealed and "keep" in said[0]


@pytest.mark.parametrize("thing, tool, word", [
    ("stone-trunk", "pickaxe", "amber_hard"),
    ("ice-block", "torch", "block_hard")])
def test_what_is_shut_in_stone_or_ice_wants_a_tool(
        monkeypatch, thing, tool, word):
    rolls(monkeypatch, 20)
    assert work(Room(thing), thing) == ([t(f"outdoors.{word}")], False)
    assert work(Room(thing, items=(tool,)), thing)[1]


@pytest.mark.parametrize("thing", ["ice-block", "shipwreck", "sky-bier"])
def test_not_all_that_is_robbed_lies_still(monkeypatch, thing):
    for roll, wakes in ((1, True), (20, False)):
        rolls(monkeypatch, roll)
        room = Room(thing, items=("torch",))
        assert work(room, thing)[1]
        assert bool(_woken(room)) is wakes


def test_a_geyser_scalds_the_slow_and_warms_the_quick(monkeypatch):
    rolls(monkeypatch, 1)
    room = Room("geyser", hp=1)
    assert not work(room, "geyser")[1] and room.of("Health").current == 1
    rolls(monkeypatch, 20)
    assert work(room, "geyser")[1] and room.of("Health").current > 1


def test_black_glass_cuts_bare_hands(monkeypatch):
    rolls(monkeypatch, 1)
    room = Room("obsidian", hp=5)
    assert not work(room, "obsidian")[1] and room.of("Health").current < 5
    said, spent = work(Room("obsidian", items=("pickaxe",)), "obsidian")
    assert spent and said[0] == t("outdoors.glass_breaks")


def test_one_cooks_over_lava(monkeypatch):
    rolls(monkeypatch, 1)
    assert not work(Room("spatter-cone", hp=9), "spatter-cone")[1]
    rolls(monkeypatch, 20)
    said, _ = work(Room("spatter-cone", items=("fish",)), "spatter-cone")
    assert said[0].startswith(t("house.cook_meal", item="@", hp=1).split("@")[0])
    assert work(Room("spatter-cone", hp=1), "spatter-cone")[1]


def test_the_fumes_choke_or_clear_or_show(monkeypatch):
    rolls(monkeypatch, 1)
    assert not work(Room("fumarole", hp=9), "fumarole")[1]
    rolls(monkeypatch, 10)
    room = Room("fumarole", hp=1)
    assert work(room, "fumarole")[1] and room.of("Health").current > 1
    hw = _world()
    hw.cells[HexCoord(3, 0)].feature = HexFeatureType.VOLCANO
    rolls(monkeypatch, 20)
    assert work(Room("fumarole"), "fumarole", hw)[1]
    assert HexCoord(3, 0) in hw.revealed


def test_columns_are_steps_with_a_view(monkeypatch):
    hw = _world()
    hw.cells[HexCoord(2, 0)].feature = HexFeatureType.TOWER
    rolls(monkeypatch, 1)
    assert not work(Room("basalt-columns", hp=9), "basalt-columns", hw)[1]
    rolls(monkeypatch, 20)
    work(Room("basalt-columns"), "basalt-columns", hw)
    assert HexCoord(2, 0) in hw.revealed
    assert work(Room("basalt-columns"), "basalt-columns", hw)[0] == [
        t("outdoors.columns_top")]


def test_a_pitcher_and_a_tray_may_be_tried_again(monkeypatch):
    rolls(monkeypatch, 1)
    assert not work(Room("pitcher-plant", hp=9), "pitcher-plant")[1]
    assert work(Room("sluice"), "sluice") == (
        [t("outdoors.gold_none")], False)
    rolls(monkeypatch, 20)
    assert work(Room("pitcher-plant"), "pitcher-plant")[1]
    room = Room("sluice")
    assert work(room, "sluice")[1]


def test_a_hut_of_snow_is_a_place_to_rest():
    room = Room("igloo", hp=1)
    assert work(room, "igloo")[1] and room.of("Health").current > 1


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_every_word_is_translated(lang):
    init(lang)
    for key in outdoors.WORDS:
        assert t(key) != key, key
