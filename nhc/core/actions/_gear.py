"""Adventuring gear: nets, poles, stakes and all that a pack holds.

A piece of gear is used from the pack, as a potion is. What each does is
a function of :data:`GEAR`, by the id of the item, that takes a
:class:`Spot` and the item and returns what is said. Those of
:data:`SNARES` are laid on the square one stands on, and catch the next
that steps there, unless it is who laid it or one of theirs.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from nhc.ai.tactics import morale_check
from nhc.core.actions import _household as household
from nhc.core.actions._helpers import _msg, tempered
from nhc.core.actions._spot import Spot
from nhc.core.events import Event, MessageEvent, TrapTriggered
from nhc.entities.components import (
    Description, Position, Renderable, StatusEffect, Trap,
)
from nhc.entities.registry import EntityRegistry
from nhc.i18n import t
from nhc.rules.combat import apply_damage
from nhc.utils.rng import d20, get_rng, roll_dice
from nhc.utils.spatial import chebyshev

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.dungeon.model import Level


@dataclass(frozen=True)
class Snare:
    damage: str = ""
    held: int = 0       # turns
    burns: bool = False
    again: bool = False     # the item can be picked up afterwards
    scattered: bool = False     # over the squares beside it too


SNARES = {
    "bear_trap": Snare("2d6", held=4, again=True),
    "nails": Snare("1d4", held=1, scattered=True),
    "grease": Snare(held=2),
    "glass_marbles": Snare(held=2, scattered=True),
    "glue": Snare(held=6),
    "lamp_oil": Snare("2d6", burns=True),
    "tar_pot": Snare("2d6", held=2, burns=True),
}
SNARE_DC = 14
FLAMES = ("tinderbox", "torch", "lantern")
NET_REACH, NET_TURNS = 5, 5
FRIGHT_REACH = 8
POLE_REACH = 2
EARSHOT = 25
INCENSE_TURNS = 40


def use_gear(world: "World", level: "Level", actor: int, item: int,
             hex_world: object = None) -> list[Event]:
    kind = gear_kind(world, item)
    spot = Spot(world, level, actor, "bed", 0, 0, None, hex_world)
    said = GEAR[kind](spot, item)
    return [MessageEvent(text=line) for line in said] + spot.events


def gear_kind(world: "World", item: int) -> str | None:
    """The id of an item that is gear with a use."""
    known = world.get_component(item, "RegistryId")
    if known is None or known.item_id not in GEAR:
        return None
    return known.item_id


# ── snares ───────────────────────────────────────────────────

def lay(spot: Spot, item: int) -> list[str]:
    kind, here = gear_kind(spot.world, item), spot.pos
    snare = SNARES[kind]
    taken = {(p.x, p.y) for _, _, p in spot.world.query("Trap", "Position")
             if p.level_id == here.level_id}
    beside = ((0, -1), (1, 0), (0, 1), (-1, 0)) if snare.scattered else ()
    free = [at for dx, dy in ((0, 0), *beside)
            if (at := (here.x + dx, here.y + dy)) not in taken
            and (tile := spot.level.tile_at(*at)) is not None
            and tile.walkable and not tile.feature]
    if (here.x, here.y) not in free:
        return [t("gear.no_room")]
    if snare.burns and not spot.carries(*FLAMES):
        return [t("gear.no_flame")]
    name = spot.use_up(item)
    for at in free:
        spot.world.create_entity({
            "Trap": Trap(damage=snare.damage, dc=SNARE_DC, hidden=False,
                         effect=kind, owner=spot.actor),
            "Position": Position(*at, here.level_id),
            "Renderable": Renderable(glyph="^", color="bright_green",
                                     render_order=0),
            "Description": Description(name=name, short=name)})
    return [t("gear.lit" if snare.burns else "gear.laid", item=name)]


def is_friend(world: "World", who: int, owner: int) -> bool:
    """Whether somebody knows where the owner's snares are."""
    hench = world.get_component(who, "Henchman")
    return who == owner or (
        hench is not None and hench.hired and hench.owner == owner)


def spring(world: "World", victim: int, eid: int, trap: Trap,
           ) -> list[Event]:
    """Somebody steps on what another laid."""
    name = world.get_component(eid, "Description").name
    stats = world.get_component(victim, "Stats")
    if d20() + (stats.dexterity if stats else 0) >= trap.dc:
        return [MessageEvent(text=_msg(
            "gear.stepped_over", world, actor=victim, trap=name))]
    snare = SNARES[trap.effect]
    events: list[Event] = [MessageEvent(text=_msg(
        "gear.caught", world, actor=victim, trap=name))]
    health = world.get_component(victim, "Health")
    if snare.damage and health is not None:
        harm = roll_dice(snare.damage)
        if snare.burns:
            harm = tempered(world, victim, harm, "fire")
        hurt = apply_damage(health, harm)
        events += [
            TrapTriggered(entity=victim, damage=hurt, trap_name=name),
            MessageEvent(text=_msg("gear.hurt", world, actor=victim,
                                   damage=hurt))]
    if snare.held:
        _hold(world, victim, snare.held)
    at = world.get_component(eid, "Position")
    if snare.again:
        parts = EntityRegistry.get_item(trap.effect)
        parts["Position"] = Position(at.x, at.y, at.level_id)
        world.create_entity(parts)
    world.destroy_entity(eid)
    return events


def _hold(world: "World", who: int, turns: int) -> None:
    status = world.get_component(who, "StatusEffect")
    if status is None:
        status = StatusEffect()
        world.add_component(who, "StatusEffect", status)
    status.webbed = max(status.webbed, turns)


# ── against others ───────────────────────────────────────────

def foes(spot: Spot, reach: int) -> Iterator[tuple[int, Position]]:
    """Those in sight that would attack, the nearest first."""
    from nhc.ai.behavior import PEACEFUL_BEHAVIORS

    here = spot.pos
    near = []
    for eid, ai, at in spot.world.query("AI", "Position"):
        tile = spot.level.tile_at(at.x, at.y)
        away = chebyshev(here.x, here.y, at.x, at.y)
        if (at.level_id == here.level_id and away <= reach
                and tile is not None and tile.visible
                and ai.behavior not in PEACEFUL_BEHAVIORS
                and not spot.world.has_component(eid, "Henchman")):
            near.append((away, eid, at))
    return ((eid, at) for _, eid, at in sorted(near, key=lambda n: n[:2]))


def cast_net(spot: Spot, item: int) -> list[str]:
    prey = next(foes(spot, NET_REACH), None)
    if prey is None:
        return [t("gear.nobody")]
    eid, at = prey
    spot.world.get_component(spot.actor, "Inventory").slots.remove(item)
    spot.world.add_component(
        item, "Position", Position(at.x, at.y, at.level_id))
    stats = spot.world.get_component(eid, "Stats")
    if d20() + (stats.dexterity if stats else 0) >= SNARE_DC:
        return [_msg("gear.net_missed", spot.world, target=eid)]
    _hold(spot.world, eid, NET_TURNS)
    return [_msg("gear.netted", spot.world, target=eid)]


def _cow(spot: Spot, eid: int, scared: bool) -> bool:
    """Try a creature's nerve. It is only tried once."""
    ai = spot.world.get_component(eid, "AI")
    ai.cowed = True
    if scared:
        ai.state = "fleeing"
        spot.events.append(MessageEvent(text=_msg(
            "morale.flee_panic", spot.world, actor=eid)))
    return scared


def _uncowed(spot: Spot, dead: bool) -> list[int]:
    return [eid for eid, _ in foes(spot, FRIGHT_REACH)
            if spot.world.has_component(eid, "Undead") == dead
            and not getattr(spot.world.get_component(eid, "AI"),
                            "cowed", False)]


def turn_undead(spot: Spot, item: int) -> list[str]:
    dead = _uncowed(spot, dead=True)
    if not dead:
        return [t("gear.nothing_to_turn")]
    power = spot.stat("wisdom") + getattr(
        spot.world.get_component(spot.actor, "Player"), "level", 1)
    turned = [_cow(spot, eid, d20() + power >= 8 + spot.world.get_component(
        eid, "Health").maximum // 4) for eid in dead]
    return [t("gear.turned" if any(turned) else "gear.not_turned")]


def blow_horn(spot: Spot, item: int) -> list[str]:
    for eid in _uncowed(spot, dead=False):
        morale = spot.world.get_component(eid, "AI").morale
        _cow(spot, eid, not morale_check(morale))
    return [t("gear.horn")]


def call_out(spot: Spot, item: int) -> list[str]:
    """Those that hear it come to see who it was."""
    from nhc.ai.behavior import PEACEFUL_BEHAVIORS

    here = spot.pos
    for eid, ai, at in spot.world.query("AI", "Position"):
        if (at.level_id == here.level_id
                and chebyshev(here.x, here.y, at.x, at.y) <= EARSHOT
                and ai.behavior not in PEACEFUL_BEHAVIORS
                and not spot.world.has_component(eid, "Henchman")):
            ai.heard = (here.x, here.y)
    return [t("gear.noise")]


# ── doors and floors ─────────────────────────────────────────

def spike_door(spot: Spot, item: int) -> list[str]:
    here = spot.pos
    for dx, dy in ((0, 0), (0, -1), (1, 0), (0, 1), (-1, 0)):
        tile = spot.level.tile_at(here.x + dx, here.y + dy)
        if tile is not None and tile.feature == "door_closed":
            tile.feature = "door_locked"
            spot.use_up(item)
            return [t("gear.spiked")]
    return [t("gear.no_door")]


def probe(spot: Spot, item: int) -> list[str]:
    here, names = spot.pos, []
    for eid, trap, at in spot.world.query("Trap", "Position"):
        if (trap.hidden and at.level_id == here.level_id
                and chebyshev(here.x, here.y, at.x, at.y) <= POLE_REACH):
            trap.hidden = False
            names.append(spot.world.get_component(eid, "Description").name)
    if not names:
        return [t("gear.pole_nothing")]
    return [t("gear.pole_found", traps=", ".join(names).lower())]


# ── camp and ceremony ────────────────────────────────────────

def camp(spot: Spot, item: int) -> list[str]:
    can = household.READY["sleep"](spot)
    said, _ = household.sleep(spot)
    if can and d20() <= 4 and spot.wake(
            get_rng().choice(("giant_rat", "giant_bat", "giant_centipede"))):
        said.append(t("gear.bad_night"))
    return said


def burn_incense(spot: Spot, item: int) -> list[str]:
    if not spot.carries(*FLAMES):
        return [t("gear.no_flame")]
    spot.use_up(item)
    status = spot.status()
    status.blessed = max(status.blessed, INCENSE_TURNS)
    return [t("gear.incense")]


def play_music(spot: Spot, item: int) -> list[str]:
    return household.play(spot)[0]


def spy(spot: Spot, item: int) -> list[str]:
    if getattr(spot.hex_world, "exploring_hex", None) is None:
        return [t("gear.nothing_far")]
    return household.look_afar(spot, reach=1)[0]


GEAR: dict[str, Callable[[Spot, int], list[str]]] = {
    **dict.fromkeys(SNARES, lay),
    "net": cast_net, "iron_stakes": spike_door, "wooden_stakes": spike_door,
    "holy_symbol": turn_undead, "horn": blow_horn, "bell": call_out, "whistle": call_out,
    "pole": probe,
    "tent": camp, "sleeping_bag": camp, "incense": burn_incense,
    "instrument": play_music, "spyglass": spy,
}

WORDS = tuple(f"gear.{k}" for k in (
    "no_room", "no_flame", "laid", "lit", "stepped_over", "caught", "hurt",
    "nobody", "net_missed", "netted", "nothing_to_turn", "turned",
    "not_turned", "horn", "noise", "no_door", "spiked", "pole_nothing", "pole_found",
    "bad_night", "incense", "nothing_far",
))
