"""Things outdoors that one can do something with.

Furniture is used by walking into it; most of what lies in a field can
be walked over, so it is worked by searching beside it. What a thing is
good for is its ``use`` (``nhc/rendering/things.py``): a table of
finds in ``_furniture.py``, or a function of :data:`WORKS`, which are
here and, for what stands in houses, in ``_household.py``. Most things
give what they have once; the others say when they are not ready.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import TYPE_CHECKING

from nhc.core.actions import _devices as devices
from nhc.core.actions import _fittings as fittings
from nhc.core.actions import _wonders as wonders
from nhc.core.actions import _household as household
from nhc.core.actions import _outdoors as outdoors
from nhc.core.actions import _oddments as oddments
from nhc.core.actions import _traces as traces
from nhc.core.actions import _machines as machines
from nhc.core.actions import _leavings as leavings
from nhc.core.actions import _greenery as greenery
from nhc.core.actions import _holes as holes
from nhc.core.actions import _countryside as countryside
from nhc.core.actions import _tableware as tableware
from nhc.core.actions._furniture import FINDS, rummage
from nhc.core.actions._spot import (
    DIRECTIONS, Outcome, Spot, bearing, found, point_out,
)
from nhc.core.events import (
    Event, FurnitureUsed, MessageEvent, PortalStepped,
)
from nhc.dungeon.model import Level, Terrain
from nhc.i18n import t
from nhc.rendering.things import FEATURE_THINGS, THINGS
from nhc.sites._placement import squares_about
from nhc.utils.rng import d20, get_rng, roll_dice

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.hexcrawl.coords import HexCoord
    from nhc.hexcrawl.model import HexWorld

BLESSED_TURNS = 60
# What lies at the bottom of the water.
SUNKEN = [("gold", 1.0, "3d6"), ("gem_sapphire", 0.10),
          ("ring_elements", 0.01)]
FAR = 6         # hexes that an old map in stone reaches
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
    spots = squares_about(surface, den, 3)
    count = min(len(spots), rng.choice((1, 1, 2)))
    return [(kind, at) for at in rng.sample(spots, count)]


WORDS = tuple(f"nature.{k}" for k in (
    "worth_a_look", "pray_blessed", "pray_healed", "pray_silence",
    "runes_place", "runes_worn", "hive_stung", "hive_smoked", "hive_calm",
    "fire_warm", "fire_lit", "fire_no_light", "fish_none", "fish_caught", "dive",
    "den_awake", "den_empty", "portal_hum",
    "portal_shows", "portal_through",
)) + tuple(f"direction.{d}" for d in DIRECTIONS)


def pray(spot: Spot) -> Outcome:
    faith = d20() + spot.stat("wisdom") + (
        4 if spot.carries("holy_symbol") else 0)
    if faith >= 13:
        status = spot.status()
        status.blessed = max(status.blessed, BLESSED_TURNS)
        return [t("nature.pray_blessed")], True
    if faith >= 7 and (gained := spot.heal(roll_dice("1d4"))):
        return [t("nature.pray_healed", hp=gained)], True
    return [t("nature.pray_silence")], True


def read_runes(spot: Spot) -> Outcome:
    """Old stones point to other places."""
    place = (point_out(spot.hex_world, FAR)
             if d20() + spot.stat("wisdom") >= 6 else None)
    if place is None:
        return [t("nature.runes_worn")], True
    return [t("nature.runes_place", **place)], True


def rob_hive(spot: Spot) -> Outcome:
    honey = found(spot, spot.drop([("honeycomb", 1.0)]))
    if spot.carries("torch", "incense"):
        return [t("nature.hive_smoked")] + honey, True
    if d20() + spot.stat("dexterity") >= 12:
        return [t("nature.hive_calm")] + honey, True
    health = spot.world.get_component(spot.actor, "Health")
    if health is not None:
        health.current = max(1, health.current - roll_dice("1d4"))
    return [t("nature.hive_stung")] + honey, True


def warm_up(spot: Spot) -> Outcome:
    return [t("nature.fire_warm", hp=spot.heal(roll_dice("1d4+1")))], True


def cook_or_warm_up(spot: Spot) -> Outcome:
    if household.raw_food(spot) is not None:
        return household.cook(spot)
    return warm_up(spot)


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
    return (found(spot, names) if names else [t("nature.den_empty")]), True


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
    "pray": pray, "runes": read_runes, "hive": rob_hive,
    "cold-fire": light_fire, "den": look_in_den, "portal": use_portal,
    **household.WORKS,
    **fittings.WORKS,
    **wonders.WORKS,
    **devices.WORKS,
    **outdoors.WORKS,
    **traces.WORKS,
    **oddments.WORKS,
    **machines.WORKS,
    **leavings.WORKS, **greenery.WORKS,
    **countryside.WORKS, **tableware.WORKS, **holes.WORKS,
    "fire": cook_or_warm_up,
}


# What is good for nothing, or only when there is nothing better.
_LAST = {"", "drink"} | greenery.GREEN | countryside.BESIDES


def spot_at(world: "World", level: Level, actor: int, x: int, y: int,
            hex_world: "HexWorld | None" = None) -> Spot | None:
    """What on a square can still be worked, if anything."""
    from nhc.dungeon.settle import furniture_at

    tile = level.tile_at(x, y)
    if tile is None:
        return None
    decor = furniture_at(level, x, y)
    if decor is not None and not decor.used and (
            decor.holds or THINGS[decor.thing].use not in _LAST):
        return Spot(world, level, actor, decor.thing, x, y, decor, hex_world)
    tagged = FEATURE_THINGS.get(tile.feature or "")
    if tagged and (x, y) not in level.spent and THINGS[tagged[0]].use:
        return Spot(world, level, actor, tagged[0], x, y, None, hex_world)
    return None


def within_reach(world: "World", level: Level, actor: int,
                 hex_world: "HexWorld | None" = None) -> Spot | None:
    """The nearest thing that can still be worked, and is ready."""
    waiting = None
    from nhc.dungeon.edges import edge_blocks_movement

    pos = world.get_component(actor, "Position")
    squares = sorted(
        ((dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)),
        key=lambda d: (abs(d[0]) + abs(d[1]), d))
    for dx, dy in squares:
        at = (pos.x + dx, pos.y + dy)
        if 0 in (dx, dy) and (dx or dy) and (
                edge_blocks_movement(level, (pos.x, pos.y), at)):
            continue
        spot = spot_at(world, level, actor, *at, hex_world)
        if spot is None:
            continue
        if household.is_ready(spot):
            return spot
        waiting = waiting or spot
    return waiting


def growing(world: "World", level: Level, actor: int) -> Spot | None:
    """The nearest tree or bush that nobody has been at, or whatever
    else is only looked at when there is nothing better."""
    pos = world.get_component(actor, "Position")
    for dx, dy in sorted(
            ((dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)),
            key=lambda d: (abs(d[0]) + abs(d[1]), d)):
        at = (pos.x + dx, pos.y + dy)
        thing = greenery.grown_at(level, *at)
        if thing and at not in level.spent and THINGS[thing].use:
            return Spot(world, level, actor, thing, *at)
        decor = countryside.beside(level, *at)
        if decor is not None:
            return Spot(world, level, actor, decor.thing, *at, decor)
    return None


def work(spot: Spot) -> list[Event]:
    """Do what the thing is good for."""
    use = THINGS[spot.thing].use
    if use in WORKS and not (spot.decor and spot.decor.holds):
        said, spent = WORKS[use](spot)
    else:
        said, spent = found(spot, rummage(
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
        events += wonders.unseal(spot)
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
            if spot.status().water_breathing > 0:
                spot.drop(SUNKEN if d20() >= 6 else [("fish", 1.0)])
                level.spent.add(at)
                return [MessageEvent(text=t("nature.dive")),
                        FurnitureUsed(entity=actor, x=at[0], y=at[1])]
            if not spot.carries("fishing_rod"):
                return []
            # They bite better while it rains.
            wet = 4 if getattr(world, "weather", "") == "rain" else 0
            if d20() + spot.stat("wisdom") + wet < 13:
                return [MessageEvent(text=t("nature.fish_none"))]
            spot.drop([("fish", 1.0)])
            level.spent.add(at)
            return [MessageEvent(text=t("nature.fish_caught")),
                    FurnitureUsed(entity=actor, x=at[0], y=at[1])]
    return []


# Common things that would be told of at every step.
_UNTOLD = frozenset({"mushroom", "flowers", "bones", "logs", "stump",
                     "skull", "gravestone", "grave-cross", "rug",
                     "round-rug", "cobweb", "orb-web", "torn-web",
                     "funnel-web", "sheet-web", "web-curtain", "bench",
                     "chair", "stool", "armchair", "sofa", "cushions"})


def worth_a_look(world: "World", level: Level, actor: int) -> list[Event]:
    """Tell of what one has just stepped on, once for each kind."""
    pos = world.get_component(actor, "Position")
    spot = spot_at(world, level, actor, pos.x, pos.y)
    if spot is None or (spot.thing in _UNTOLD and spot.decor is not None
                        and not spot.decor.holds):
        return []
    if spot.thing in level.told or not household.is_ready(spot):
        return []
    level.told.add(spot.thing)
    return [MessageEvent(text=t("nature.worth_a_look", thing=spot.name))]


__all__ = ["DENIZENS", "FINDS", "WORDS", "WORKS", "Spot", "bearing", "fish",
           "spot_at", "within_reach", "work", "worth_a_look"]
