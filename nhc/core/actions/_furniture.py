"""Bumping into furniture: look at it, go through it, drink from it."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nhc.core.actions._base import Action
from nhc.core.events import Event, FurnitureUsed, MessageEvent
from nhc.dungeon.settle import furniture_at
from nhc.entities.components import LootTable, Position
from nhc.entities.registry import EntityRegistry
from nhc.i18n import current_lang, t
from nhc.rendering.things import THINGS
from nhc.rules.loot import generate_loot
from nhc.utils.rng import roll_dice

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.dungeon.model import Decor, Level

# What turns up in a piece of furniture nobody has searched. Little:
# most people's drawers hold nothing that an adventurer would carry.
FINDS: dict[str, list[tuple]] = {
    "books": [("gold", 0.05, "1d6"), ("blank_book", 0.04),
              ("scroll_light", 0.02), ("scroll_identify", 0.02)],
    "clothes": [("gold", 0.08, "1d6"), ("candles", 0.06),
                ("twine", 0.05)],
    "food": [("bread", 0.08), ("cheese", 0.06), ("apple", 0.06),
             ("rations", 0.03)],
    "grave": [("gold", 0.20, "2d6")],
    "jars": [("lamp_oil", 0.05), ("potion_healing", 0.02)],
    "valuables": [("gold", 0.25, "2d6"), ("candles", 0.08)],
}


def furniture_name(decor: "Decor") -> str:
    names = THINGS[decor.thing].names
    return names.get(current_lang(), names["en"])


class FurnitureAction(Action):
    """Use the furniture on an adjacent square, or find it in the way."""

    def __init__(self, actor: int, x: int, y: int) -> None:
        super().__init__(actor)
        self.x = x
        self.y = y

    async def validate(self, world: "World", level: "Level") -> bool:
        pos = world.get_component(self.actor, "Position")
        return (pos is not None
                and max(abs(pos.x - self.x), abs(pos.y - self.y)) <= 1
                and furniture_at(level, self.x, self.y) is not None)

    async def execute(self, world: "World", level: "Level") -> list[Event]:
        decor = furniture_at(level, self.x, self.y)
        pos = world.get_component(self.actor, "Position")
        name = furniture_name(decor)
        events: list[Event] = []
        fresh = not decor.used
        if decor.look and fresh:
            events.append(MessageEvent(text=decor.look))
        found = self._reach_for_items(world, pos)
        use = THINGS[decor.thing].use
        if fresh and (use or decor.holds):
            decor.used = True
            events.append(FurnitureUsed(
                entity=self.actor, x=decor.x, y=decor.y))
        if fresh and use == "drink":
            events.append(MessageEvent(text=self._drink(world)))
        elif fresh and (use or decor.holds):
            found += self._search(world, level, decor, use, pos)
            if not found:
                events.append(MessageEvent(
                    text=t("explore.furniture_empty", thing=name)))
        if found:
            events.append(MessageEvent(text=t(
                "explore.furniture_found", thing=name[:1].upper() + name[1:],
                items=", ".join(found))))
        if not events:
            events.append(MessageEvent(
                text=t("explore.furniture_blocks", thing=name)))
        return events

    def _reach_for_items(self, world: "World", pos: Position) -> list[str]:
        """What lies on a square nobody can step on comes to hand."""
        out = []
        for eid, desc, ipos in world.query("Description", "Position"):
            if (ipos is None or (ipos.x, ipos.y) != (self.x, self.y)
                    or ipos.level_id != pos.level_id
                    or any(world.has_component(eid, c) for c in (
                        "AI", "BlocksMovement", "Trap", "Player",
                        "Henchman", "BuriedMarker"))):
                continue
            ipos.x, ipos.y = pos.x, pos.y
            out.append(desc.short or desc.name)
        return out

    def _drink(self, world: "World") -> str:
        health = world.get_component(self.actor, "Health")
        if health is not None and health.current < health.maximum:
            health.current += 1
            return t("action.well_drink.healed")
        return t("action.well_drink.rumour")

    def _search(
        self, world: "World", level: "Level", decor: "Decor", use: str,
        pos: Position,
    ) -> list[str]:
        """Find what the author put there, or else try one's luck."""
        if decor.holds:
            ids = []
            for item_id, dice in decor.holds:
                try:
                    parts = EntityRegistry.get_item(item_id)
                except KeyError:
                    continue
                if dice:
                    parts["Description"].name = (
                        f"{roll_dice(dice)} {parts['Description'].name}")
                parts["Position"] = Position(pos.x, pos.y, pos.level_id)
                ids.append(world.create_entity(parts))
        else:
            ids = generate_loot(
                world, LootTable(entries=FINDS[use]), pos.x, pos.y,
                pos.level_id)
        names = []
        for eid in ids:
            desc = world.get_component(eid, "Description")
            names.append(desc.name if world.has_component(eid, "Gold")
                         else desc.short or desc.name)
        return names
