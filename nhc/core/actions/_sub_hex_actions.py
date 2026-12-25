"""Sub-hex exploration actions: search, forage, rest, interact.

Each action advances the clock by its turn cost and produces
effects appropriate to the current sub-hex's biome and features.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

from nhc.core.actions._base import Action
from nhc.core.events import Event, MessageEvent
from nhc.hexcrawl.model import Biome, HexFeatureType, MinorFeatureType
from nhc.i18n import t
from nhc.utils.rng import get_rng

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.dungeon.model import Level
    from nhc.hexcrawl.model import HexWorld

# What each land feeds one with, and how likely one is to find any of
# it in a quarter of an hour. Later entries are for the lucky.
FORAGE: dict[Biome, tuple[float, tuple[str, ...]]] = {
    Biome.FOREST: (0.75, ("berries", "mushroom", "berries",
                          "healing_herbs", "honeycomb")),
    Biome.GREENLANDS: (0.70, ("berries", "apple", "healing_herbs",
                              "garlic")),
    Biome.HILLS: (0.55, ("berries", "healing_herbs", "garlic")),
    Biome.MARSH: (0.50, ("mushroom", "healing_herbs", "fish")),
    Biome.SWAMP: (0.45, ("mushroom", "mushroom", "wolfsbane")),
    Biome.MOUNTAIN: (0.30, ("berries", "wolfsbane")),
    Biome.DRYLANDS: (0.30, ("berries", "garlic")),
    Biome.SANDLANDS: (0.15, ("berries",)),
    Biome.ICELANDS: (0.15, ("berries",)),
    Biome.DEADLANDS: (0.10, ("mushroom",)),
}

# What people lose on the way.
LOST = ("rope", "torch", "candles", "chalk", "tinderbox", "waterskin",
        "dagger", "rations", "fishing_rod")
LOST_CHANCE = 0.25
HIDDEN_CHANCE = 0.25    # of a place that is on no map


def _stow(world: "World", actor: int, item: str) -> str | None:
    """Put a new item in the pack; its name, or None if it is full."""
    from nhc.core.actions._helpers import (
        _count_slots_used, _item_slot_cost,
    )
    from nhc.entities.registry import EntityRegistry

    inventory = world.get_component(actor, "Inventory")
    if inventory is None:
        return None
    eid = world.create_entity(EntityRegistry.get_item(item))
    if (_count_slots_used(world, inventory) + _item_slot_cost(world, eid)
            > inventory.max_slots):
        world.destroy_entity(eid)
        return None
    inventory.slots.append(eid)
    desc = world.get_component(eid, "Description")
    return desc.short or desc.name


class SearchSubHexAction(Action):
    """Search the current sub-hex for hidden features or loot.

    Takes 10-20 minutes. Fails if already searched. Where nothing is
    marked a hidden place may come to light, unless ``trodden``: one
    has walked there already, and knows.
    """

    def __init__(
        self,
        actor: int,
        hex_world: "HexWorld",
        rng: random.Random | None = None,
        ecs_world: "World | None" = None,
        trodden: bool = False,
    ) -> None:
        super().__init__(actor)
        self.ecs_world = ecs_world
        self.trodden = trodden
        self.hex_world = hex_world
        self.rng = rng or get_rng()

    def validate_sync(self) -> bool:
        macro = self.hex_world.exploring_hex
        sub = self.hex_world.exploring_sub_hex
        if macro is None or sub is None:
            return False
        cell = self.hex_world.get_cell(macro)
        if cell is None or cell.flower is None:
            return False
        sc = cell.flower.cells.get(sub)
        if sc is None:
            return False
        return not sc.searched

    async def validate(
        self, world: "World", level: "Level | None" = None,
    ) -> bool:
        return self.validate_sync()

    def execute_sync(self) -> list[Event]:
        macro = self.hex_world.exploring_hex
        sub = self.hex_world.exploring_sub_hex
        cell = self.hex_world.get_cell(macro)
        sc = cell.flower.cells[sub]
        sc.searched = True
        # 10-20 minutes
        minutes = self.rng.randint(10, 20)
        self.hex_world.advance_clock_hours(minutes / 60)
        msg = t("hex.search.nothing")
        if sc.minor_feature is not MinorFeatureType.NONE:
            msg = t("hex.search.place",
                    place=t(f"hex.minor.{sc.minor_feature.value}"))
        elif sc.major_feature is HexFeatureType.NONE:
            if (not self.trodden and not sc.has_river and not sc.has_road
                    and self.rng.random() < HIDDEN_CHANCE):
                from nhc.hexcrawl._flowers import uncover_minor

                if uncover_minor(sc, self.rng):
                    return [MessageEvent(text=t(
                        "hex.search.hidden", place=t(
                            f"hex.minor.{sc.minor_feature.value}")))]
            if (self.ecs_world is not None
                    and self.rng.random() < LOST_CHANCE):
                name = _stow(self.ecs_world, self.actor,
                             self.rng.choice(LOST))
                if name:
                    msg = t("hex.search.lost", item=name)
        return [MessageEvent(text=msg)]

    async def execute(
        self, world: "World", level: "Level | None" = None,
    ) -> list[Event]:
        return self.execute_sync()


class ForageSubHexAction(Action):
    """Forage for herbs, food, or materials.

    Takes 10-20 minutes. Always valid while in a flower, but a place
    feeds one only once a day.
    """

    def __init__(
        self,
        actor: int,
        hex_world: "HexWorld",
        rng: random.Random | None = None,
        ecs_world: "World | None" = None,
    ) -> None:
        super().__init__(actor)
        self.ecs_world = ecs_world
        self.hex_world = hex_world
        self.rng = rng or get_rng()

    def validate_sync(self) -> bool:
        return (
            self.hex_world.exploring_hex is not None
            and self.hex_world.exploring_sub_hex is not None
        )

    async def validate(
        self, world: "World", level: "Level | None" = None,
    ) -> bool:
        return self.validate_sync()

    def execute_sync(self) -> list[Event]:
        macro = self.hex_world.exploring_hex
        sub = self.hex_world.exploring_sub_hex
        cell = self.hex_world.get_cell(macro)
        sc = cell.flower.cells[sub]
        minutes = self.rng.randint(10, 20)
        self.hex_world.advance_clock_hours(minutes / 60)
        chance, table = FORAGE.get(sc.biome, (0.0, ()))
        if sc.has_river:    # there is always something by the water
            chance, table = chance + 0.15, table + ("fish",)
        if sc.foraged_day == self.hex_world.day:
            return [MessageEvent(text=t("hex.forage.again"))]
        sc.foraged_day = self.hex_world.day
        if not table or self.rng.random() >= chance:
            return [MessageEvent(text=t("hex.forage.nothing"))]
        name = (_stow(self.ecs_world, self.actor, self.rng.choice(table))
                if self.ecs_world is not None else None)
        if name:
            msg = t("hex.forage.found", item=name)
        else:   # it will still be there when there is room for it
            sc.foraged_day = 0
            msg = t("hex.forage.full")
        return [MessageEvent(text=msg)]

    async def execute(
        self, world: "World", level: "Level | None" = None,
    ) -> list[Event]:
        return self.execute_sync()


class RestSubHexAction(Action):
    """Rest to recover HP.

    Takes 30 minutes (3 ten-minute turns). Heals 1-3 HP.
    """

    def __init__(
        self,
        actor: int,
        hex_world: "HexWorld",
        ecs_world: "World | None" = None,
        rng: random.Random | None = None,
    ) -> None:
        super().__init__(actor)
        self.hex_world = hex_world
        self.ecs_world = ecs_world
        self.rng = rng or get_rng()

    def validate_sync(self) -> bool:
        return (
            self.hex_world.exploring_hex is not None
            and self.hex_world.exploring_sub_hex is not None
        )

    async def validate(
        self, world: "World", level: "Level | None" = None,
    ) -> bool:
        return self.validate_sync()

    def execute_sync(self) -> list[Event]:
        self.hex_world.advance_clock_hours(0.5)  # 30 minutes
        heal = self.rng.randint(1, 3)
        if self.ecs_world is not None:
            health = self.ecs_world.get_component(
                self.actor, "Health",
            )
            if health is not None:
                health.current = min(
                    health.maximum, health.current + heal,
                )
        return [MessageEvent(text=t("hex.msg.rested", hp=heal))]

    async def execute(
        self, world: "World", level: "Level | None" = None,
    ) -> list[Event]:
        return self.execute_sync()
