"""Things outdoors that one can do something with.

Furniture is used by walking into it; most of what lies in a field can
be walked over, so it is worked by searching beside it. What a thing is
good for is its ``use`` (``nhc/rendering/things.py``): a table of
finds in ``_furniture.py``, or a function of :data:`WORKS` here. Each
thing gives what it has once.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from nhc.core.actions._furniture import FINDS, furniture_name, rummage
from nhc.core.events import (
    Event, FurnitureUsed, MessageEvent, PortalStepped,
)
from nhc.dungeon.model import Decor, Level, Terrain
from nhc.entities.components import (
    BlocksMovement, LootTable, Position, StatusEffect,
)
from nhc.entities.registry import EntityRegistry
from nhc.i18n import t
from nhc.rendering.things import FEATURE_THINGS, THINGS
from nhc.rules.loot import generate_loot
from nhc.utils.rng import d20, get_rng, roll_dice

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.hexcrawl.coords import HexCoord
    from nhc.hexcrawl.model import HexWorld

BLESSED_TURNS = 60
FAR = 6         # hexes that an old map in stone reaches
DIRECTIONS = ("n", "ne", "se", "s", "sw", "nw")
# What wakes in a den, by the faction of the place.
DENIZENS: dict[str, tuple[str, ...]] = {
    "undead": ("ghoul", "zombie"),
    "forest_beasts": ("wolf", "giant_snake", "black_bear"),
    "mountain_beasts": ("wolf", "giant_lizard", "giant_bat"),
    "": ("giant_rat", "wolf", "giant_snake"),
}
DWELLERS_ABOUT = 0.4    # how often one of them is seen outside


def den_dwellers(surface: Level, rng: random.Random,
                 den: tuple[int, int] | None) -> list[tuple]:
    """One or two of those that live in a den, lying near it."""
    if den is None or rng.random() >= DWELLERS_ABOUT:
        return []
    kind = rng.choice(DENIZENS.get(
        surface.metadata.faction or "", DENIZENS[""]))
    solid = {(d.x, d.y) for d in surface.decor}
    way_in = (surface.width // 2, surface.height - 2)
    spots = [
        (x, y) for x in range(den[0] - 3, den[0] + 4)
        for y in range(den[1] - 3, den[1] + 4)
        if (tile := surface.tile_at(x, y)) is not None and tile.walkable
        and tile.terrain is not Terrain.WATER
        and (x, y) not in solid and (x, y) != den
        and max(abs(x - way_in[0]), abs(y - way_in[1])) > 4]
    count = min(len(spots), rng.choice((1, 1, 2)))
    return [(kind, at) for at in rng.sample(spots, count)]


WORDS = tuple(f"nature.{k}" for k in (
    "worth_a_look", "pray_blessed", "pray_healed", "pray_silence",
    "runes_place", "runes_worn", "hive_stung", "hive_smoked", "hive_calm",
    "fire_warm", "fire_lit", "fire_no_light", "fish_none", "fish_caught",
    "den_awake", "den_empty", "portal_hum",
    "portal_shows", "portal_through",
)) + tuple(f"direction.{d}" for d in DIRECTIONS)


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

    def carries(self, *items: str) -> bool:
        inventory = self.world.get_component(self.actor, "Inventory")
        for eid in inventory.slots if inventory else ():
            known = self.world.get_component(eid, "RegistryId")
            if known is not None and known.item_id in items:
                return True
        return False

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


def _found(spot: Spot, names: list[str]) -> list[str]:
    name = spot.name
    if not names:
        return [t("explore.furniture_empty", thing=name)]
    return [t("explore.furniture_found", thing=name[:1].upper() + name[1:],
              items=", ".join(names))]


def _wisdom(spot: Spot) -> int:
    stats = spot.world.get_component(spot.actor, "Stats")
    return stats.wisdom if stats else 0


def pray(spot: Spot) -> Outcome:
    faith = d20() + _wisdom(spot) + (
        4 if spot.carries("holy_symbol") else 0)
    if faith >= 13:
        status = spot.world.get_component(spot.actor, "StatusEffect")
        if status is None:
            status = StatusEffect()
            spot.world.add_component(spot.actor, "StatusEffect", status)
        status.blessed = max(status.blessed, BLESSED_TURNS)
        return [t("nature.pray_blessed")], True
    if faith >= 7 and (gained := spot.heal(roll_dice("1d4"))):
        return [t("nature.pray_healed", hp=gained)], True
    return [t("nature.pray_silence")], True


def read_runes(spot: Spot) -> Outcome:
    """Old stones point to other places."""
    hw = spot.hex_world
    if hw is None or d20() + _wisdom(spot) < 6:
        return [t("nature.runes_worn")], True
    here = hw.exploring_hex
    if here is None:
        return [t("nature.runes_worn")], True
    from nhc.hexcrawl.coords import distance
    from nhc.hexcrawl.model import HexFeatureType

    unknown = sorted(
        (distance(here, c), c.q, c.r, c) for c, cell in hw.cells.items()
        if cell.feature is not HexFeatureType.NONE
        and c not in hw.revealed and distance(here, c) <= FAR)
    if not unknown:
        return [t("nature.runes_worn")], True
    there = unknown[0][-1]
    hw.reveal(there)
    kind = hw.cells[there].feature.value
    return [t("nature.runes_place", place=t(f"hex.feature.{kind}").lower(),
              direction=t(f"direction.{bearing(here, there)}"))], True


def bearing(here, there) -> str:
    """Which of the six ways of the map leads from one hex to another."""
    dq, dr = there.q - here.q, there.r - here.r
    angle = math.degrees(math.atan2(1.5 * dq, -math.sqrt(3) * (dr + dq / 2)))
    return DIRECTIONS[round(angle / 60) % 6]


def rob_hive(spot: Spot) -> Outcome:
    honey = _found(spot, spot.drop([("honeycomb", 1.0)]))
    if spot.carries("torch", "incense"):
        return [t("nature.hive_smoked")] + honey, True
    stats = spot.world.get_component(spot.actor, "Stats")
    if d20() + (stats.dexterity if stats else 0) >= 12:
        return [t("nature.hive_calm")] + honey, True
    health = spot.world.get_component(spot.actor, "Health")
    if health is not None:
        health.current = max(1, health.current - roll_dice("1d4"))
    return [t("nature.hive_stung")] + honey, True


def warm_up(spot: Spot) -> Outcome:
    return [t("nature.fire_warm", hp=spot.heal(roll_dice("1d4+1")))], True


def light_fire(spot: Spot) -> Outcome:
    if not spot.carries("tinderbox", "torch"):
        return [t("nature.fire_no_light")], False
    return [t("nature.fire_lit", hp=spot.heal(roll_dice("1d4+1")))], True


def look_in_den(spot: Spot) -> Outcome:
    if d20() <= 9:
        faction = getattr(spot.level.metadata, "faction", None) or ""
        pool = DENIZENS.get(faction, DENIZENS[""])
        if spot.wake(get_rng().choice(pool)):
            return [t("nature.den_awake")], True
    names = spot.drop([("gold", 0.5, "3d6"), ("gem_garnet", 0.10),
                       ("dagger", 0.10)])
    return (_found(spot, names) if names else [t("nature.den_empty")]), True


def far_side(hw: "HexWorld | None") -> "HexCoord | None":
    """Where the portal of the hex that is being explored leads: to
    the next portal of the map, round and round, or else to some other
    place of power."""
    from nhc.hexcrawl.model import HexFeatureType as Kind

    here = hw.exploring_hex if hw is not None else None
    if here is None:
        return None
    for kinds in ((Kind.PORTAL,), (Kind.STONES, Kind.CRYSTALS, Kind.WONDER)):
        places = sorted((c for c, cell in hw.cells.items()
                         if cell.feature in kinds and c != here),
                        key=lambda c: (c.q, c.r))
        if places:
            after = [c for c in places if (c.q, c.r) > (here.q, here.r)]
            return (after or places)[0]
    return None


def use_portal(spot: Spot) -> Outcome:
    """A first look shows where it leads; the next one goes there."""
    there = far_side(spot.hex_world)
    if there is None:
        return [t("nature.portal_hum")], True
    if there not in spot.hex_world.revealed:
        spot.hex_world.reveal(there)
        return [t("nature.portal_shows")], False
    spot.events.append(PortalStepped(
        entity=spot.actor, q=there.q, r=there.r))
    return [t("nature.portal_through")], False


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "pray": pray, "runes": read_runes, "hive": rob_hive, "fire": warm_up,
    "cold-fire": light_fire, "den": look_in_den, "portal": use_portal,
}


def spot_at(world: "World", level: Level, actor: int, x: int, y: int,
            hex_world: "HexWorld | None" = None) -> Spot | None:
    """What on a square can still be worked, if anything."""
    from nhc.dungeon.settle import furniture_at

    tile = level.tile_at(x, y)
    if tile is None:
        return None
    decor = furniture_at(level, x, y)
    if decor is not None and not decor.used and (
            decor.holds or THINGS[decor.thing].use not in ("", "drink")):
        return Spot(world, level, actor, decor.thing, x, y, decor, hex_world)
    tagged = FEATURE_THINGS.get(tile.feature or "")
    if tagged and (x, y) not in level.spent and THINGS[tagged[0]].use:
        return Spot(world, level, actor, tagged[0], x, y, None, hex_world)
    return None


def within_reach(world: "World", level: Level, actor: int,
                 hex_world: "HexWorld | None" = None) -> Spot | None:
    """The nearest thing that can still be worked."""
    from nhc.dungeon.edges import edge_blocks_movement

    pos = world.get_component(actor, "Position")
    squares = sorted(
        ((dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)),
        key=lambda d: (abs(d[0]) + abs(d[1]), d))
    for dx, dy in squares:
        at = (pos.x + dx, pos.y + dy)
        if level.interior_edges and 0 in (dx, dy) and (dx or dy) and (
                edge_blocks_movement(level, (pos.x, pos.y), at)):
            continue
        spot = spot_at(world, level, actor, *at, hex_world)
        if spot is not None:
            return spot
    return None


def work(spot: Spot) -> list[Event]:
    """Do what the thing is good for."""
    use = THINGS[spot.thing].use
    if use in WORKS and not (spot.decor and spot.decor.holds):
        said, spent = WORKS[use](spot)
    else:
        said, spent = _found(spot, rummage(
            spot.world, spot.decor, use, spot.pos)), True
    events: list[Event] = [MessageEvent(text=line) for line in said]
    events += spot.events
    if spent:
        x, y = spot.x, spot.y
        if spot.decor is not None:
            spot.decor.used = True
            x, y = spot.decor.x, spot.decor.y
        else:
            spot.level.spent.add((x, y))
        events.append(FurnitureUsed(entity=spot.actor, x=x, y=y))
    return events


def fish(world: "World", level: Level, actor: int) -> list[Event]:
    """Cast a line into the water beside one, with a rod in the pack."""
    pos = world.get_component(actor, "Position")
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            at = (pos.x + dx, pos.y + dy)
            tile = level.tile_at(*at)
            if (tile is None or tile.terrain is not Terrain.WATER
                    or at in level.spent):
                continue
            spot = Spot(world, level, actor, "boat", *at)
            if not spot.carries("fishing_rod"):
                return []
            if d20() + _wisdom(spot) < 13:
                return [MessageEvent(text=t("nature.fish_none"))]
            spot.drop([("fish", 1.0)])
            level.spent.add(at)
            return [MessageEvent(text=t("nature.fish_caught")),
                    FurnitureUsed(entity=actor, x=at[0], y=at[1])]
    return []


# Common things that would be told of at every step.
_UNTOLD = frozenset({"bush", "mushroom", "flowers", "bones", "logs", "stump",
                     "skull"})


def worth_a_look(world: "World", level: Level, actor: int) -> list[Event]:
    """Tell of what one has just stepped on."""
    pos = world.get_component(actor, "Position")
    spot = spot_at(world, level, actor, pos.x, pos.y)
    if spot is None or (spot.thing in _UNTOLD and spot.decor is not None
                        and not spot.decor.holds):
        return []
    return [MessageEvent(text=t("nature.worth_a_look", thing=spot.name))]


__all__ = ["DENIZENS", "FINDS", "WORDS", "WORKS", "Spot", "bearing", "fish",
           "spot_at", "within_reach", "work", "worth_a_look"]
