"""Tests for sub-hex actions: search, forage, rest, interact.

Milestone M12.
"""

from __future__ import annotations

import random

from nhc.core.ecs import World
from nhc.hexcrawl.coords import HexCoord
from nhc.hexcrawl.model import (
    Biome,
    HexCell,
    HexFeatureType,
    HexWorld,
    MinorFeatureType,
    SubHexCell,
    FLOWER_COORDS,
)
from nhc.hexcrawl._flowers import generate_flower
from nhc.core.actions._sub_hex_actions import (
    SearchSubHexAction,
    ForageSubHexAction,
    RestSubHexAction,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _setup() -> tuple[HexWorld, HexCoord]:
    hw = HexWorld(pack_id="test", seed=1, width=4, height=4)
    cell = HexCell(
        coord=HexCoord(2, 2),
        biome=Biome.FOREST,
        elevation=0.3,
    )
    cell.flower = generate_flower(
        cell, {cell.coord: cell}, seed=42,
    )
    hw.set_cell(cell)
    hw.enter_flower(HexCoord(2, 2), HexCoord(0, 0))
    return hw, HexCoord(2, 2)


def _make_ecs_with_health(hp: int = 10) -> tuple[World, int]:
    w = World()
    from nhc.entities.components import Health
    pid = w.create_entity({"Health": Health(current=5, maximum=hp)})
    return w, pid


# ---------------------------------------------------------------------------
# SearchSubHexAction
# ---------------------------------------------------------------------------


def test_search_marks_searched() -> None:
    hw, macro = _setup()
    w, pid = _make_ecs_with_health()
    action = SearchSubHexAction(actor=pid, hex_world=hw)
    assert action.validate_sync()
    result = action.execute_sync()
    sub = hw.exploring_sub_hex
    cell = hw.get_cell(macro)
    assert cell.flower.cells[sub].searched is True


def test_search_advances_clock() -> None:
    hw, macro = _setup()
    w, pid = _make_ecs_with_health()
    old_min = hw.hour * 60 + hw.minute
    action = SearchSubHexAction(actor=pid, hex_world=hw)
    action.execute_sync()
    new_min = hw.hour * 60 + hw.minute + (hw.day - 1) * 24 * 60
    assert new_min > old_min


def test_search_cannot_search_twice() -> None:
    hw, macro = _setup()
    w, pid = _make_ecs_with_health()
    cell = hw.get_cell(macro)
    cell.flower.cells[HexCoord(0, 0)].searched = True
    action = SearchSubHexAction(actor=pid, hex_world=hw)
    assert not action.validate_sync()


# ---------------------------------------------------------------------------
# ForageSubHexAction
# ---------------------------------------------------------------------------


def test_forage_advances_clock() -> None:
    hw, macro = _setup()
    w, pid = _make_ecs_with_health()
    old_min = hw.hour * 60 + hw.minute
    action = ForageSubHexAction(actor=pid, hex_world=hw)
    assert action.validate_sync()
    action.execute_sync()
    new_min = hw.hour * 60 + hw.minute + (hw.day - 1) * 24 * 60
    assert new_min > old_min


def test_forage_returns_items() -> None:
    hw, macro = _setup()
    w, pid = _make_ecs_with_health()
    action = ForageSubHexAction(
        actor=pid, hex_world=hw, rng=random.Random(42),
    )
    result = action.execute_sync()
    # Result should be a list of events or items found
    assert isinstance(result, list)


# ---------------------------------------------------------------------------
# RestSubHexAction
# ---------------------------------------------------------------------------


def test_rest_heals_hp() -> None:
    hw, macro = _setup()
    w, pid = _make_ecs_with_health(hp=10)
    health = w.get_component(pid, "Health")
    health.current = 5
    action = RestSubHexAction(actor=pid, hex_world=hw, ecs_world=w)
    action.execute_sync()
    assert health.current > 5


def test_rest_advances_30_minutes() -> None:
    hw, macro = _setup()
    w, pid = _make_ecs_with_health()
    old_min = hw.hour * 60 + hw.minute
    action = RestSubHexAction(actor=pid, hex_world=hw, ecs_world=w)
    action.execute_sync()
    new_min = hw.hour * 60 + hw.minute + (hw.day - 1) * 24 * 60
    # 30 minutes = 0.5 hours
    assert new_min - old_min == 30


def test_rest_always_valid() -> None:
    hw, macro = _setup()
    w, pid = _make_ecs_with_health()
    action = RestSubHexAction(actor=pid, hex_world=hw, ecs_world=w)
    assert action.validate_sync()


# ---------------------------------------------------------------------------
# What they give
# ---------------------------------------------------------------------------


def _pack(slots: int = 11) -> tuple[World, int]:
    from nhc.entities.components import Inventory
    from nhc.entities.registry import EntityRegistry
    from nhc.i18n import init

    init("en")
    EntityRegistry.discover_all()
    w = World()
    return w, w.create_entity({"Inventory": Inventory(max_slots=slots)})


class _Lucky(random.Random):
    def random(self) -> float:
        return 0.0


class _Unlucky(random.Random):
    def random(self) -> float:
        return 0.999


def _bare_center(hw: HexWorld, macro: HexCoord, biome=Biome.FOREST):
    sc = hw.get_cell(macro).flower.cells[HexCoord(0, 0)]
    sc.minor_feature, sc.biome = MinorFeatureType.NONE, biome
    sc.has_road = sc.has_river = False
    return sc


def test_forage_fills_the_pack_once_a_day() -> None:
    hw, macro = _setup()
    _bare_center(hw, macro)
    w, pid = _pack()
    slots = w.get_component(pid, "Inventory").slots
    forage = ForageSubHexAction(pid, hw, rng=_Lucky(1), ecs_world=w)
    forage.execute_sync()
    assert len(slots) == 1
    forage.execute_sync()
    assert len(slots) == 1, "picked clean"
    hw.day += 1
    forage.execute_sync()
    assert len(slots) == 2


def test_forage_with_a_full_pack_says_so() -> None:
    hw, macro = _setup()
    sc = _bare_center(hw, macro)
    w, pid = _pack(slots=0)
    said = ForageSubHexAction(
        pid, hw, rng=_Lucky(1), ecs_world=w).execute_sync()
    assert "full" in said[0].text
    assert not sc.foraged_day, "there is still some to come back for"
    assert not w.get_component(pid, "Inventory").slots


def test_every_land_forages_known_items() -> None:
    from nhc.core.actions._sub_hex_actions import FORAGE, LOST
    from nhc.entities.registry import EntityRegistry

    _pack()
    assert set(FORAGE) == set(Biome) - {Biome.WATER}
    for item in {i for _, t in FORAGE.values() for i in t} | set(LOST):
        assert EntityRegistry.get_item(item)


def test_search_brings_a_hidden_place_to_light() -> None:
    hw, macro = _setup()
    sc = _bare_center(hw, macro)
    w, pid = _pack()
    SearchSubHexAction(pid, hw, rng=_Lucky(1), ecs_world=w).execute_sync()
    assert sc.minor_feature is not MinorFeatureType.NONE


def test_search_hides_nothing_where_one_has_walked() -> None:
    hw, macro = _setup()
    sc = _bare_center(hw, macro)
    w, pid = _pack()
    SearchSubHexAction(pid, hw, rng=_Lucky(1), ecs_world=w,
                       trodden=True).execute_sync()
    assert sc.minor_feature is MinorFeatureType.NONE
    assert len(w.get_component(pid, "Inventory").slots) == 1


def test_search_may_find_nothing() -> None:
    hw, macro = _setup()
    sc = _bare_center(hw, macro)
    w, pid = _pack()
    SearchSubHexAction(pid, hw, rng=_Unlucky(1), ecs_world=w).execute_sync()
    assert sc.minor_feature is MinorFeatureType.NONE
    assert not w.get_component(pid, "Inventory").slots
