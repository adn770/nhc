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
    from nhc.hexcrawl.model import HexWorld

# What turns up in a piece of furniture nobody has searched. Little:
# most people's drawers hold nothing that an adventurer would carry.
FINDS: dict[str, list[tuple]] = {
    "books": [("gold", 0.05, "1d6"), ("blank_book", 0.04),
              ("scroll_light", 0.02), ("scroll_identify", 0.02)],
    "coins": [("gold", 1.0, "2d8")],
    "scrap": [("nails", 0.10), ("crowbar", 0.04), ("chain", 0.05),
              ("glass_piece_1", 0.05), ("gem_topaz", 0.02)],
    "candles": [("candles", 0.25)],
    "clothes": [("gold", 0.08, "1d6"), ("candles", 0.06),
                ("twine", 0.05)],
    "food": [("bread", 0.08), ("cheese", 0.06), ("apple", 0.06),
             ("rations", 0.03)],
    "baking": [("bread", 0.5), ("bread", 0.2)],
    "larder": [("dried_meat", 0.3), ("game_meat", 0.2)],
    "tools": [("nails", 0.15), ("twine", 0.10), ("iron_tongs", 0.05),
              ("crowbar", 0.04)],
    "privy": [("candles", 0.10), ("gold", 0.08, "1d6")],
    "eggs": [("egg", 0.8), ("egg", 0.4)],
    "hay": [("egg", 0.06), ("gold", 0.04, "1d6"), ("dagger", 0.01)],
    "grave": [("gold", 0.20, "2d6")],
    "jars": [("lamp_oil", 0.05), ("potion_healing", 0.02)],
    "valuables": [("gold", 0.25, "2d6"), ("candles", 0.08)],
    "arms": [("arrows", 0.08), ("club", 0.06), ("dagger", 0.04),
             ("spear", 0.03)],
    "armour": [("helmet", 0.05), ("shield", 0.04), ("gambeson", 0.03)],
    "under": [("gold", 0.08, "1d6"), ("lockpicks", 0.02),
              ("gem_garnet", 0.01)],
    "web": [("twine", 0.05), ("gold", 0.05, "1d6"), ("ring_mending", 0.003)],
    "leavings": [("bread", 0.10), ("cheese", 0.08), ("candles", 0.06),
                 ("gold", 0.05, "1d6"), ("loaded_dice", 0.02)],
    "cargo": [("sack", 0.08), ("rope", 0.08), ("nails", 0.06),
              ("lamp_oil", 0.05), ("tent", 0.03), ("net", 0.04)],
    "grim": [("manacles", 0.15), ("iron_tongs", 0.10), ("gold", 0.10, "2d6"),
             ("ring_protection", 0.005)],
    "logs-pile": [("club", 0.15), ("wooden_stakes", 0.10)],
    # What lies or grows outdoors (``_nature.py``).
    "berries": [("berries", 0.75)],
    "cairn": [("gold", 0.30, "2d6"), ("chalk", 0.10), ("rations", 0.10)],
    "mill": [("bread", 0.5), ("sack", 0.2), ("gold", 0.2, "2d6")],
    "salt": [("dried_meat", 0.4), ("sack", 0.3), ("gold", 0.15, "1d6")],
    "toll box": [("gold", 0.8, "3d6"), ("padlock", 0.15)],
    "shelter": [("torch", 0.3), ("rations", 0.25), ("chalk", 0.2),
                ("gold", 0.2, "2d6")],
    "drying fish": [("fish", 0.8), ("fish", 0.4)],
    "kiln": [("torch", 0.4), ("tinderbox", 0.15), ("lamp_oil", 0.1)],
    "lodge": [("club", 0.2), ("fish", 0.35), ("twine", 0.1),
              ("gem_garnet", 0.03)],
    "field arms": [("shield", 0.08), ("sword", 0.06), ("spear", 0.10),
                   ("dagger", 0.06)],
    "field arrows": [("arrows", 0.15)],
    "stone hand": [("gold", 0.6, "2d6"), ("gem_opal", 0.15),
                   ("holy_symbol", 0.1)],
    "gems": [("gem_amethyst", 0.12), ("gem_topaz", 0.06),
             ("gem_sapphire", 0.03)],
    "herbs": [("healing_herbs", 0.12), ("garlic", 0.06),
              ("wolfsbane", 0.04)],
    "hollow": [("mushroom", 0.15), ("honeycomb", 0.05), ("gold", 0.05, "2d6"),
               ("berries", 0.08)],
    "mushrooms": [("mushroom", 0.30)],
    "nest": [("gold", 0.20, "1d8"), ("gem_garnet", 0.10),
             ("fake_jewels", 0.10)],
    "remains": [("gold", 0.08, "2d6"), ("dagger", 0.03),
                ("holy_symbol", 0.02)],
}


def furniture_name(decor: "Decor") -> str:
    names = THINGS[decor.thing].names
    return names.get(current_lang(), names["en"])


class FurnitureAction(Action):
    """Use the furniture on an adjacent square, or find it in the way."""

    def __init__(self, actor: int, x: int, y: int,
                 hex_world: "HexWorld | None" = None) -> None:
        super().__init__(actor)
        self.hex_world = hex_world
        self.x = x
        self.y = y

    async def validate(self, world: "World", level: "Level") -> bool:
        pos = world.get_component(self.actor, "Position")
        return (pos is not None
                and max(abs(pos.x - self.x), abs(pos.y - self.y)) <= 1
                and furniture_at(level, self.x, self.y) is not None)

    async def execute(self, world: "World", level: "Level") -> list[Event]:
        from nhc.core.actions._fittings import is_strange, taste
        from nhc.core.actions._heavy import push
        from nhc.core.actions._hide import hide
        from nhc.core.actions._nature import WORKS, Spot, work

        decor = furniture_at(level, self.x, self.y)
        pos = world.get_component(self.actor, "Position")
        name = furniture_name(decor)
        events: list[Event] = []
        fresh = not decor.used
        if decor.look and fresh:
            events.append(MessageEvent(text=decor.look))
        found = self._reach_for_items(world, pos)
        use = THINGS[decor.thing].use
        if fresh and (use or decor.holds) and (
                use not in WORKS or decor.holds):
            decor.used = True
            events.append(FurnitureUsed(
                entity=self.actor, x=decor.x, y=decor.y))
        spot = Spot(world, level, self.actor, decor.thing, decor.x, decor.y,
                    decor, self.hex_world)
        if fresh and use == "drink" and is_strange(spot):
            events += [MessageEvent(text=line) for line in taste(spot)]
        elif fresh and use == "drink":
            events.append(MessageEvent(text=self._drink(world)))
        elif fresh and (use or decor.holds):
            if use in WORKS and not decor.holds:
                events += work(spot)
            else:
                found += rummage(world, decor, use, pos)
            if not found and (use not in WORKS or decor.holds):
                events.append(MessageEvent(
                    text=t("explore.furniture_empty", thing=name)))
        if found:
            events.append(MessageEvent(text=t(
                "explore.furniture_found", thing=name[:1].upper() + name[1:],
                items=", ".join(found))))
        if not events:
            events += hide(world, level, self.actor, decor.thing, name)
        if not events:
            events += push(world, level, self.actor, decor, name)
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


def rummage(
    world: "World", decor: "Decor | None", use: str, pos: Position,
) -> list[str]:
    """Find what the author put there, or else try one's luck."""
    if decor is not None and decor.holds:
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
            world, LootTable(entries=FINDS[use]), pos.x, pos.y, pos.level_id)
    names = []
    for eid in ids:
        desc = world.get_component(eid, "Description")
        names.append(desc.name if world.has_component(eid, "Gold")
                     else desc.short or desc.name)
    return names
