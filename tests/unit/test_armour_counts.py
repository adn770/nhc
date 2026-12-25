"""Armour turns blows, and who dies from afar is dead."""

from __future__ import annotations

import asyncio

import pytest

from nhc.core.actions import ZapAction
from nhc.core.actions._helpers import armor_bonus
from nhc.core.events import CreatureDied
from nhc.entities.components import LootTable, Position, StatusEffect
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init as i18n_init

from tests.unit.test_household import Room


@pytest.fixture(autouse=True)
def _ready():
    i18n_init("en")
    EntityRegistry.discover_all()


@pytest.mark.parametrize("worn,bonus", [
    ({}, 0), ({"armor": "chain_mail"}, 4), ({"armor": "gambeson"}, None),
    ({"armor": "chain_mail_plus_1", "shield": "shield"}, 6),
    ({"shield": "shield", "helmet": "helmet"}, 2),
    ({"ring_left": "ring_protection", "ring_right": "ring_evasion"}, 3),
])
def test_what_is_worn_counts(worn, bonus):
    room = Room()
    for slot, kind in worn.items():
        setattr(room.of("Equipment"), slot, room.give(kind))
    got = armor_bonus(room.world, room.hero)
    assert got == bonus if bonus is not None else got > 0


def test_no_armour_is_worse_than_none():
    for kind in EntityRegistry.list_items():
        armor = EntityRegistry.get_item(kind).get("Armor")
        if armor is None:
            continue
        room = Room()
        slot = "armor" if armor.slot == "body" else armor.slot
        setattr(room.of("Equipment"), slot, room.give(kind))
        assert armor_bonus(room.world, room.hero) > 0, kind


@pytest.mark.parametrize("wand", ["firebolt", "cold", "lightning", "death",
                                  "magic_missile", "disintegrate"])
def test_a_wand_kills_once_and_for_all(wand):
    room = Room()
    parts = EntityRegistry.get_creature("goblin")
    parts["Health"].current = 1
    parts["Position"] = Position(5, 3, "t")
    parts["LootTable"] = LootTable(entries=[("rope", 1.0)])
    goblin = room.world.create_entity(parts)
    events = asyncio.run(ZapAction(
        room.hero, room.give(f"wand_{wand}"), goblin).execute(
            room.world, room.level))
    assert sum(isinstance(e, CreatureDied) for e in events) == 1
    assert room.world.get_component(goblin, "Health") is None
    left = [r.item_id for _, r, _ in room.world.query(
        "RegistryId", "Position")]
    assert left == ["rope"]


def test_the_browser_shows_the_armour_class_that_counts():
    from nhc.rendering.web_client import WebClient

    room = Room()
    room.of("Equipment").armor = room.give("chain_mail")
    room.world.add_component(
        room.hero, "StatusEffect", StatusEffect(shielded=3))
    client = WebClient.__new__(WebClient)
    stats = client._gather_stats(room.world, room.hero, 1, room.level)
    text = str(stats)
    assert "16" in text
