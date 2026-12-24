"""A thing that can be worked, with what the works need of it."""

from __future__ import annotations

import math
from collections.abc import Container
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from nhc.core.actions._furniture import furniture_name
from nhc.core.events import Event
from nhc.dungeon.model import Decor, Level
from nhc.entities.components import (
    BlocksMovement, LootTable, Position, StatusEffect,
)
from nhc.entities.registry import EntityRegistry
from nhc.i18n import t
from nhc.rules.loot import generate_loot

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.hexcrawl.model import HexWorld

DIRECTIONS = ("n", "ne", "se", "s", "sw", "nw")


@dataclass
class Spot:
    """A thing that can be worked, and who is working it."""

    world: "World"
    level: Level
    actor: int
    thing: str
    x: int
    y: int
    decor: Decor | None = None
    hex_world: "HexWorld | None" = None
    # What a work brings about besides what it says.
    events: list[Event] = field(default_factory=list)

    @property
    def pos(self) -> Position:
        return self.world.get_component(self.actor, "Position")

    @property
    def name(self) -> str:
        return furniture_name(self.decor or Decor(self.thing, 0, 0))

    def stat(self, name: str) -> int:
        stats = self.world.get_component(self.actor, "Stats")
        return getattr(stats, name) if stats else 0

    def status(self) -> StatusEffect:
        status = self.world.get_component(self.actor, "StatusEffect")
        if status is None:
            status = StatusEffect()
            self.world.add_component(self.actor, "StatusEffect", status)
        return status

    def carried(self, items: Container[str]) -> tuple[int, str] | None:
        """The first of some kinds of item in the pack, and its kind."""
        inventory = self.world.get_component(self.actor, "Inventory")
        for eid in inventory.slots if inventory else ():
            known = self.world.get_component(eid, "RegistryId")
            if known is not None and known.item_id in items:
                return eid, known.item_id
        return None

    def use_up(self, item: int) -> str:
        """Take an item out of the world; what it was."""
        desc = self.world.get_component(item, "Description")
        self.world.get_component(self.actor, "Inventory").slots.remove(item)
        self.world.destroy_entity(item)
        return desc.short or desc.name

    def carries(self, *items: str) -> bool:
        return self.carried(items) is not None

    def heal(self, amount: int) -> int:
        health = self.world.get_component(self.actor, "Health")
        if health is None:
            return 0
        gained = min(amount, health.maximum - health.current)
        health.current += gained
        return gained

    def drop(self, table: list[tuple]) -> list[str]:
        pos = self.pos
        ids = generate_loot(self.world, LootTable(entries=table),
                            pos.x, pos.y, pos.level_id)
        return [self.world.get_component(e, "Description").name for e in ids]

    def wake(self, creature: str) -> bool:
        """A creature on a free square beside the hero."""
        pos = self.pos
        busy = {(p.x, p.y) for _, _, p in self.world.query(
            "BlocksMovement", "Position") if p.level_id == pos.level_id}
        for dx in (0, 1, -1):
            for dy in (-1, 0, 1):
                at = (pos.x + dx, pos.y + dy)
                tile = self.level.tile_at(*at)
                if at in busy | {(pos.x, pos.y)} or tile is None or (
                        not tile.walkable):
                    continue
                parts = EntityRegistry.get_creature(creature)
                parts["BlocksMovement"] = BlocksMovement()
                parts["Position"] = Position(*at, pos.level_id)
                self.world.create_entity(parts)
                return True
        return False


# What a work says, and whether the thing is spent by it.
Outcome = tuple[list[str], bool]


def found(spot: Spot, names: list[str]) -> list[str]:
    name = spot.name
    if not names:
        return [t("explore.furniture_empty", thing=name)]
    return [t("explore.furniture_found", thing=name[:1].upper() + name[1:],
              items=", ".join(names))]


def point_out(hw: "HexWorld | None", reach: int) -> dict[str, str] | None:
    """Put the nearest place nobody has told of on the map; what it is
    and which way."""
    from nhc.hexcrawl.coords import distance
    from nhc.hexcrawl.model import HexFeatureType

    here = hw.exploring_hex if hw is not None else None
    if here is None:
        return None
    unknown = sorted(
        (distance(here, c), c.q, c.r, c) for c, cell in hw.cells.items()
        if cell.feature is not HexFeatureType.NONE and c != here
        and c not in hw.revealed and distance(here, c) <= reach)
    if not unknown:
        return None
    there = unknown[0][-1]
    hw.reveal(there)
    kind = hw.cells[there].feature.value
    return {"place": t(f"hex.feature.{kind}").lower(),
            "direction": t(f"direction.{bearing(here, there)}")}


def bearing(here, there) -> str:
    """Which of the six ways of the map leads from one hex to another."""
    dq, dr = there.q - here.q, there.r - here.r
    angle = math.degrees(math.atan2(1.5 * dq, -math.sqrt(3) * (dr + dq / 2)))
    return DIRECTIONS[round(angle / 60) % 6]
