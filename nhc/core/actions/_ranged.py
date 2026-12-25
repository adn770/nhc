"""Ranged actions: throw things, shoot arrows and zap wands."""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

from nhc.core.actions._base import Action
from nhc.core.actions._death import strike_dead
from nhc.core.actions._henchman import MAX_HENCHMEN, _count_hired
from nhc.core.actions._slopes import from_above
from nhc.core.actions._helpers import (
    _entity_name, _msg, armor_bonus, tempered,
)
from nhc.core.actions._spot import Spot
from nhc.core.events import (
    CreatureAttacked, DoorOpened, Event, ItemUsed, MessageEvent,
)
from nhc.dungeon.model import SurfaceType, Terrain
from nhc.entities.components import (
    Henchman, Poison, Position, StatusEffect,
)
from nhc.i18n import t
from nhc.rules.combat import apply_damage, heal as do_heal, is_dead
from nhc.utils.rng import d20, get_rng, roll_dice, roll_dice_max

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.dungeon.model import Level


def _bury(
    world: "World", target: int, killer: int, events: list[Event],
) -> None:
    """See to who was hit from afar, if that was the end of them."""
    health = world.get_component(target, "Health")
    if (health is not None and is_dead(health)
            and not world.has_component(target, "Player")):
        strike_dead(world, target, killer, events)


# What shoots, and must be in hand for it. A sling finds its own stones.
LAUNCHERS = ("bow", "crossbow", "sling")
LAST_ARROW = 0.05       # of a quiver, at each shot
IMPROVISED = "1d3"      # what was not made to be thrown
BLUNT = {"hammer": "1d4", "torch": "1d4", "crowbar": "1d4"}
HOLY_WATER = "2d6"
BLIND_PENALTY = 4

WORDS = tuple(f"missile.{k}" for k in (
    "not_in_hand", "no_arrows", "shoot", "last_arrow", "holy", "splash"))


TAMED, CALMED = 7, 0    # how much better than needed the roll is
BEAST_WORDS = tuple(f"beast.{k}" for k in (
    "tamed", "calmed", "eats", "not_hungry", "grown"))


def _feed(world: "World", actor: int, beast: int) -> Event:
    """Win a beast over with food: the stronger it is, the harder."""
    from nhc.ai.behavior import PEACEFUL_BEHAVIORS

    ai = world.get_component(beast, "AI")
    if (ai is None or ai.faction != "beast"
            or ai.behavior in PEACEFUL_BEHAVIORS - {"idle"}
            or world.has_component(beast, "Henchman")
            # Those that no common weapon hurts are no common beasts.
            or world.has_component(beast, "RequiresMagicWeapon")):
        return MessageEvent(text=t("beast.not_hungry"))
    stats = world.get_component(actor, "Stats")
    luck = d20() + (stats.charisma if stats else 0) - (
        8 + world.get_component(beast, "Health").maximum // 4)
    if luck >= TAMED and _count_hired(world, actor) < MAX_HENCHMEN:
        world.add_component(beast, "Henchman", Henchman(
            owner=actor, hired=True, beast=True))
        ai.behavior, ai.state, ai.heard = "henchman", "unaware", None
        world.remove_component(beast, "BlocksMovement")
        said = "tamed"
    elif luck >= CALMED:
        ai.behavior, ai.state, ai.heard = "idle", "unaware", None
        said = "calmed"
    else:
        status = world.get_component(beast, "StatusEffect")
        if status is None:
            status = StatusEffect()
            world.add_component(beast, "StatusEffect", status)
        status.paralyzed = max(status.paralyzed, 1)
        said = "eats"
    return MessageEvent(text=_msg(f"beast.{said}", world, actor=beast))


def launcher(world: "World", item: int) -> str:
    """The kind of bow or sling that an item is, if it is one."""
    known = world.get_component(item, "RegistryId")
    kind = known.item_id.split("_plus")[0] if known else ""
    return kind if kind in LAUNCHERS else ""


def _strikes(world: "World", actor: int, target: int, item: int | None,
             die: str, above: int = 0) -> int:
    """The harm that a missile does, none if it goes wide. ``above`` is
    what the ground adds."""
    mine = world.get_component(actor, "Stats")
    theirs = world.get_component(target, "Stats")
    status = world.get_component(actor, "StatusEffect")
    weapon = (world.get_component(item, "Weapon")
              if item is not None else None)
    magic = weapon.magic_bonus if weapon else 0
    roll = d20()
    total = (roll + magic + above + (mine.dexterity if mine else 0)
             - (BLIND_PENALTY if status and status.blinded > 0 else 0))
    armour = (10 + (theirs.dexterity if theirs else 0)
              + armor_bonus(world, target))
    if roll == 1 or roll < 20 and total < armour:
        return 0
    harm = roll_dice_max(die) if roll == 20 else roll_dice(die)
    return max(1, harm + magic)


def _fly(world: "World", level: "Level", actor: int, item: int,
         target: int) -> list[Event]:
    """Shoot from a bow, or throw what is no potion."""
    spot = Spot(world, level, actor, "bed", 0, 0)
    equip = world.get_component(actor, "Equipment")
    known = world.get_component(item, "RegistryId")
    kind = known.item_id if known else ""
    weapon = world.get_component(item, "Weapon")
    shot = launcher(world, item)
    said: list[str] = []
    if shot:
        if equip is None or equip.weapon != item:
            return [MessageEvent(text=t("missile.not_in_hand"))]
        quiver = None if shot == "sling" else spot.carried(("arrows",))
        if quiver is None and shot != "sling":
            return [MessageEvent(text=t("missile.no_arrows"))]
        said.append(_msg("missile.shoot", world, actor=actor, target=target))
        if quiver and get_rng().random() < LAST_ARROW:
            spot.use_up(quiver[0])
            said.append(_msg("missile.last_arrow", world, actor=actor))
    else:
        said.append(t("ui.throw_at", item=_entity_name(world, item),
                      target=_entity_name(world, target)))
        spot.world.get_component(actor, "Inventory").slots.remove(item)
        if equip is not None and equip.weapon == item:
            equip.weapon = None
        at = world.get_component(target, "Position")
        world.add_component(item, "Position", Position(
            x=at.x, y=at.y, level_id=at.level_id))
    events: list[Event] = [MessageEvent(text=line) for line in said]

    # Whoever is shot at wants to know who it was.
    ai, here = world.get_component(target, "AI"), spot.pos
    if ai is not None and not world.has_component(target, "Henchman"):
        ai.heard = (here.x, here.y)

    if kind == "holy_water":
        world.destroy_entity(item)
        if not world.has_component(target, "Undead"):
            return events + [MessageEvent(text=t("missile.splash"))]
        harm = apply_damage(
            world.get_component(target, "Health"), roll_dice(HOLY_WATER))
        events.append(MessageEvent(text=_msg(
            "missile.holy", world, target=target, damage=harm)))
    else:
        die = weapon.damage if weapon else BLUNT.get(kind, IMPROVISED)
        _land(world, actor, target, item, die, events, kind == "torch",
              from_above(world, level, actor, target))
        if not world.has_component(target, "Health"):
            return events
    _bury(world, target, actor, events)
    return events


def _land(world: "World", actor: int, target: int, item: int | None,
          die: str, events: list[Event], burns: bool = False,
          above: int = 0) -> None:
    """What comes of a missile once it is in the air."""
    if world.has_component(target, "Beast"):
        from nhc.core.actions._beasts import fell
        events += fell(world, target, _strikes(
            world, actor, target, item, die, above) > 0)
        return
    ward = world.get_component(target, "StatusEffect")
    if ward is not None and ward.prot_missiles > 0:
        events.append(MessageEvent(text=_msg(
            "hindered.missiles", world, actor=target)))
        return
    harm = _strikes(world, actor, target, item, die, above)
    if harm and burns:
        harm = tempered(world, target, harm, "fire")
    if harm:
        harm = apply_damage(world.get_component(target, "Health"), harm)
    events.append(CreatureAttacked(
        attacker=actor, target=target, damage=harm, hit=harm > 0))
    events.append(MessageEvent(text=_msg(
        "combat.hit" if harm else "combat.miss", world,
        actor=actor, target=target, damage=harm)))


class ShootAction(Action):
    """A creature lets fly at someone, by its ``Shoots``."""

    def __init__(self, actor: int, target: int) -> None:
        super().__init__(actor)
        self.target = target

    async def validate(self, world: "World", level: "Level") -> bool:
        shoots = world.get_component(self.actor, "Shoots")
        return (shoots is not None and shoots.shots > 0
                and world.has_component(self.target, "Health"))

    async def execute(self, world: "World", level: "Level") -> list[Event]:
        shoots = world.get_component(self.actor, "Shoots")
        shoots.shots -= 1
        events: list[Event] = [MessageEvent(text=_msg(
            f"missile.shoots_{shoots.what}", world, actor=self.actor,
            target=self.target))]
        _land(world, self.actor, self.target, None, shoots.damage, events,
              above=from_above(world, level, self.actor, self.target))
        _bury(world, self.target, self.actor, events)
        return events


class ThrowAction(Action):
    """Throw something at a target creature, or shoot at it.

    A potion has its effect on whoever it hits.
    """

    def __init__(self, actor: int, item: int, target: int) -> None:
        super().__init__(actor)
        self.item = item
        self.target = target

    async def validate(self, world: "World", level: "Level") -> bool:
        inv = world.get_component(self.actor, "Inventory")
        if not inv or self.item not in inv.slots:
            return False
        if not (world.has_component(self.item, "Consumable")
                or world.has_component(self.item, "Throwable")):
            return False
        if world.has_component(self.target, "Beast"):
            from nhc.core.actions._beasts import in_sight
            return self.target in dict(in_sight(world, level, self.item))
        if not world.has_component(self.target, "Health"):
            return False
        # Target must exist and be visible
        tpos = world.get_component(self.target, "Position")
        if not tpos:
            return False
        tile = level.tile_at(tpos.x, tpos.y)
        return tile is not None and tile.visible

    async def execute(self, world: "World", level: "Level") -> list[Event]:
        if not world.has_component(self.item, "Consumable"):
            return _fly(world, level, self.actor, self.item, self.target)
        if world.has_component(self.target, "Beast"):
            from nhc.core.actions._beasts import toss
            return toss(world, self.actor, self.item, self.target)
        events: list[Event] = []
        inv = world.get_component(self.actor, "Inventory")
        consumable = world.get_component(self.item, "Consumable")
        item_name = _entity_name(world, self.item)
        target_name = _entity_name(world, self.target)

        events.append(MessageEvent(
            text=t("ui.throw_at", item=item_name, target=target_name),
        ))

        # Apply the effect to the target
        effect = consumable.effect
        health = world.get_component(self.target, "Health")

        if effect == "heal" and health:
            amount = roll_dice(consumable.dice)
            do_heal(health, amount)

        elif effect in ("frost", "hold_person"):
            try:
                duration = int(consumable.dice)
            except ValueError:
                duration = roll_dice(consumable.dice)
            status = world.get_component(self.target, "StatusEffect")
            if status is None:
                world.add_component(
                    self.target, "StatusEffect",
                    StatusEffect(paralyzed=duration),
                )
            else:
                status.paralyzed = duration
            events.append(MessageEvent(
                text=t("item.frost_affects", target=target_name),
            ))

        elif effect == "fireball" and health:
            damage = tempered(world, self.target,
                              roll_dice(consumable.dice), "fire")
            actual = apply_damage(health, damage)
            events.append(MessageEvent(
                text=t("item.fireball_hits", target=target_name,
                       damage=actual),
            ))

        elif effect == "satiate":
            events.append(_feed(world, self.actor, self.target))

        elif effect == "sleep":
            total_hd = roll_dice(consumable.dice)
            if not world.has_component(self.target, "Undead"):
                status = world.get_component(self.target, "StatusEffect")
                if status is None:
                    world.add_component(
                        self.target, "StatusEffect",
                        StatusEffect(sleeping=9),
                    )
                else:
                    status.sleeping = 9
                events.append(MessageEvent(
                    text=t("item.sleep_affects", target=target_name),
                ))

        elif effect == "invisibility":
            # Makes the TARGET invisible (confusing but fun)
            try:
                duration = int(consumable.dice)
            except ValueError:
                duration = roll_dice(consumable.dice)
            status = world.get_component(self.target, "StatusEffect")
            if status is None:
                world.add_component(
                    self.target, "StatusEffect",
                    StatusEffect(invisible=duration),
                )
            else:
                status.invisible = duration

        elif effect == "damage_nearest" and health:
            damage = roll_dice(consumable.dice)
            actual = apply_damage(health, damage)
            events.append(MessageEvent(
                text=t("item.lightning_strike", item=item_name,
                       target=target_name, damage=actual),
            ))

        elif effect == "confusion":
            try:
                duration = int(consumable.dice)
            except ValueError:
                duration = roll_dice(consumable.dice)
            status = world.get_component(self.target, "StatusEffect")
            if status is None:
                world.add_component(
                    self.target, "StatusEffect",
                    StatusEffect(confused=duration),
                )
            else:
                status.confused = duration
            events.append(MessageEvent(
                text=t("item.confusion_affects", target=target_name),
            ))

        elif effect == "blindness":
            try:
                duration = int(consumable.dice)
            except ValueError:
                duration = roll_dice(consumable.dice)
            status = world.get_component(self.target, "StatusEffect")
            if status is None:
                world.add_component(
                    self.target, "StatusEffect",
                    StatusEffect(blinded=duration),
                )
            else:
                status.blinded = duration
            events.append(MessageEvent(
                text=t("item.blindness_affects", target=target_name),
            ))

        elif effect == "acid" and health:
            damage = roll_dice(consumable.dice)
            actual = apply_damage(health, damage)
            events.append(MessageEvent(
                text=t("item.acid_hits", target=target_name,
                       damage=actual),
            ))

        elif effect == "sickness":
            world.add_component(
                self.target, "Poison",
                Poison(damage_per_turn=2, turns_remaining=5),
            )
            events.append(MessageEvent(
                text=t("item.sickness_affects", target=target_name),
            ))

        elif effect == "speed":
            try:
                duration = int(consumable.dice)
            except ValueError:
                duration = roll_dice(consumable.dice)
            status = world.get_component(self.target, "StatusEffect")
            if status is None:
                world.add_component(
                    self.target, "StatusEffect",
                    StatusEffect(hasted=duration),
                )
            else:
                status.hasted = duration
            events.append(MessageEvent(
                text=t("item.speed_affects", target=target_name),
            ))

        else:
            # Generic: just report the throw
            pass

        real_id = world.get_component(self.item, "_potion_id") or ""
        events.append(ItemUsed(
            entity=self.actor, item=self.item, effect=effect,
            item_id=real_id,
        ))

        # Remove from inventory and destroy potion
        if self.item in inv.slots:
            inv.slots.remove(self.item)
        world.destroy_entity(self.item)

        _bury(world, self.target, self.actor, events)
        return events


class ZapAction(Action):
    """Zap a wand at a target creature, using one charge."""

    def __init__(self, actor: int, item: int, target: int) -> None:
        super().__init__(actor)
        self.item = item
        self.target = target

    async def validate(self, world: "World", level: "Level") -> bool:
        inv = world.get_component(self.actor, "Inventory")
        if not inv or self.item not in inv.slots:
            return False
        wand = world.get_component(self.item, "Wand")
        if not wand or wand.charges <= 0:
            return False
        tpos = world.get_component(self.target, "Position")
        if not tpos:
            return False
        tile = level.tile_at(tpos.x, tpos.y)
        return tile is not None and tile.visible

    async def execute(self, world: "World", level: "Level") -> list[Event]:
        events: list[Event] = []
        wand = world.get_component(self.item, "Wand")
        target_name = _entity_name(world, self.target)
        health = world.get_component(self.target, "Health")

        wand.charges -= 1

        effect = wand.effect

        if effect == "firebolt" and health:
            damage = tempered(
                world, self.target, roll_dice("2d6"), "fire")
            actual = apply_damage(health, damage)
            events.append(MessageEvent(
                text=t("item.fireball_hits", target=target_name,
                       damage=actual),
            ))

        elif effect == "lightning" and health:
            damage = roll_dice("3d4")
            actual = apply_damage(health, damage)
            events.append(MessageEvent(
                text=t("item.lightning_strike", item="wand",
                       target=target_name, damage=actual),
            ))

        elif effect == "magic_missile" and health:
            damage = roll_dice("1d6+1")
            actual = apply_damage(health, damage)
            events.append(MessageEvent(
                text=t("item.missile_hits", target=target_name,
                       damage=actual),
            ))

        elif effect == "disintegrate" and health:
            damage = roll_dice("3d6")
            actual = apply_damage(health, damage)
            events.append(MessageEvent(
                text=t("item.fireball_hits", target=target_name,
                       damage=actual),
            ))

        elif effect == "teleport":
            # Move target to a random floor tile
            floors = []
            for ty in range(level.height):
                for tx in range(level.width):
                    tile = level.tile_at(tx, ty)
                    if (tile and tile.terrain.name == "FLOOR"
                            and not tile.feature
                            and tile.surface_type != SurfaceType.CORRIDOR):
                        floors.append((tx, ty))
            if floors:
                nx, ny = get_rng().choice(floors)
                tpos = world.get_component(self.target, "Position")
                if tpos:
                    tpos.x = nx
                    tpos.y = ny
            events.append(MessageEvent(
                text=t("item.nothing_happens"),
            ))

        elif effect == "poison":
            world.add_component(self.target, "Poison",
                                Poison(damage_per_turn=2, turns_remaining=5))
            events.append(MessageEvent(
                text=t("combat.poisoned", target=target_name),
            ))

        elif effect == "slowness":
            status = world.get_component(self.target, "StatusEffect")
            if status is None:
                world.add_component(self.target, "StatusEffect",
                                    StatusEffect(webbed=8))
            else:
                status.webbed = 8
            events.append(MessageEvent(
                text=t("item.web_caught", target=target_name),
            ))

        elif effect == "amok":
            status = world.get_component(self.target, "StatusEffect")
            if status is None:
                world.add_component(self.target, "StatusEffect",
                                    StatusEffect(confused=6))
            else:
                status.confused = 6
            events.append(MessageEvent(
                text=t("item.phantasmal_affects", target=target_name),
            ))

        elif effect == "cold" and health:
            damage = tempered(
                world, self.target, roll_dice("2d6"), "cold")
            actual = apply_damage(health, damage)
            events.append(MessageEvent(
                text=t("item.cold_hits", target=target_name,
                       damage=actual),
            ))

        elif effect == "death":
            ai = world.get_component(self.target, "AI")
            faction = ai.faction if ai else ""
            immune = faction in ("undead", "demon")
            if immune:
                events.append(MessageEvent(
                    text=t("item.death_ray_immune", target=target_name),
                ))
            elif health:
                health.current = 0
                events.append(MessageEvent(
                    text=t("item.death_ray", target=target_name),
                ))

        elif effect == "cancellation":
            status = world.get_component(self.target, "StatusEffect")
            if status:
                world.remove_component(self.target, "StatusEffect")
                events.append(MessageEvent(
                    text=t("item.cancel_affects", target=target_name),
                ))
            else:
                events.append(MessageEvent(
                    text=t("item.cancel_no_effects",
                           target=target_name),
                ))

        elif effect == "opening":
            tpos = world.get_component(self.target, "Position")
            if tpos:
                tile = level.tile_at(tpos.x, tpos.y)
                if tile and tile.feature in ("door_closed",
                                             "door_locked"):
                    tile.feature = "door_open"
                    events.append(DoorOpened(
                        entity=self.actor, x=tpos.x, y=tpos.y))
                    events.append(MessageEvent(
                        text=t("item.wand_open_door"),
                    ))
                else:
                    events.append(MessageEvent(
                        text=t("item.wand_no_door"),
                    ))

        elif effect == "locking":
            tpos = world.get_component(self.target, "Position")
            if tpos:
                tile = level.tile_at(tpos.x, tpos.y)
                if tile and tile.feature in ("door_closed",
                                             "door_open"):
                    tile.feature = "door_locked"
                    events.append(MessageEvent(
                        text=t("item.wand_lock_door"),
                    ))
                else:
                    events.append(MessageEvent(
                        text=t("item.wand_no_door"),
                    ))

        elif effect == "digging":
            tpos = world.get_component(self.target, "Position")
            if tpos:
                tile = level.tile_at(tpos.x, tpos.y)
                if tile and tile.terrain == Terrain.WALL:
                    tile.terrain = Terrain.FLOOR
                    events.append(MessageEvent(
                        text=t("item.dig_cast"),
                    ))
                else:
                    events.append(MessageEvent(
                        text=t("item.dig_no_wall"),
                    ))

        real_id = world.get_component(self.item, "_potion_id") or ""
        events.append(ItemUsed(
            entity=self.actor, item=self.item, effect=f"wand_{effect}",
            item_id=real_id,
        ))

        _bury(world, self.target, self.actor, events)
        return events
