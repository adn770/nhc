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


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_every_word_is_translated(lang):
    init(lang)
    for key in outdoors.WORDS:
        assert t(key) != key, key
