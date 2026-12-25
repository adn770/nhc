"""What there is to do with hangings, grates, mirrors and machines.

As in ``_fittings.py``, a work is a function of a :class:`Spot`, by the
``use`` of the things it is for.
"""

from __future__ import annotations

from collections.abc import Callable

from nhc.core.actions._fittings import foes_beside, harm
from nhc.core.actions._spot import Outcome, Spot, found
from nhc.i18n import t
from nhc.rules.combat import apply_damage
from nhc.utils.rng import d20, get_rng, roll_dice
from nhc.utils.spatial import chebyshev

IN_MIRROR = 8               # squares from it
BEHIND_BANNERS = [("gold", 1.0, "2d8"), ("gem_garnet", 0.15),
                  ("scroll_identify", 0.10)]
OF_CLOTH = [("healing_bandage", 0.25)]
MADE = ("rope", "torch", "iron_stakes", "lockpicks", "healing_bandage",
        "crowbar", "nails", "chain", "lens")


def _hurt(spot: Spot, dice: str) -> int:
    """It hurts, but nobody dies of their own curiosity."""
    health = spot.world.get_component(spot.actor, "Health")
    hurt = min(roll_dice(dice), health.current - 1) if health else 0
    if hurt > 0:
        apply_damage(health, hurt)
    return max(0, hurt)


def pull_down(spot: Spot) -> Outcome:
    """Behind a banner there is a wall, or a hollow in the wall."""
    if d20() + spot.stat("wisdom") >= 16:
        return [t("device.banner_hollow", items=", ".join(
            spot.drop(BEHIND_BANNERS)))], True
    names = spot.drop(OF_CLOTH)
    return (found(spot, names) if names else [t("device.banner_wall")]), True


def reach_down(spot: Spot) -> Outcome:
    """What fell through a grate, or what lives under it."""
    luck = d20()
    if luck <= 4:
        return [t("device.grate_bites", damage=_hurt(spot, "1d4"))], True
    if luck <= 10:
        return [t("device.grate_nothing")], True
    return found(spot, spot.drop([("gold", 1.0, "1d8")])), True


def shake_cables(spot: Spot) -> Outcome:
    foes = foes_beside(spot)
    if not foes:
        return [t("device.cables_idle")], False
    harm(spot, foes, "2d6", "lightning", "device.cables_shock")
    return [t("device.cables")], True


def draw_power(spot: Spot) -> Outcome:
    """What is left in it goes into the emptiest wand of the pack."""
    inventory = spot.world.get_component(spot.actor, "Inventory")
    wands = [(eid, wand) for eid in (inventory.slots if inventory else ())
             if (wand := spot.world.get_component(eid, "Wand")) is not None
             and wand.charges < wand.max_charges]
    if not wands:
        return [t("device.power_hum")], False
    eid, wand = max(wands, key=lambda w: w[1].max_charges - w[1].charges)
    wand.charges = wand.max_charges
    desc = spot.world.get_component(eid, "Description")
    return [t("device.power_wand", item=desc.short or desc.name)], True


def make(spot: Spot) -> Outcome:
    return [t("device.made", items=", ".join(
        spot.drop([(get_rng().choice(MADE), 1.0)])))], True


def look_in(spot: Spot) -> Outcome:
    """A mirror shows the room as it is."""
    doors = [(far, x, y) for x, y, tile in spot.level.iter_world()
             if tile.feature == "door_secret"
             and (far := chebyshev(spot.x, spot.y, x, y)) <= IN_MIRROR]
    if not doors or d20() + spot.stat("wisdom") < 8:
        return [t("device.mirror_self")], True
    _, x, y = min(doors)
    spot.level.tile_at(x, y).feature = "door_closed"
    return [t("device.mirror_door")], True


def lie_down(spot: Spot) -> Outcome:
    """The arms over the table still know their trade; mostly."""
    if d20() <= 5:
        return [t("device.table_cuts", damage=_hurt(spot, "1d6"))], True
    return [t("device.table_sews", hp=spot.heal(roll_dice("3d6")))], True


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "banner": pull_down, "grate": reach_down, "cables": shake_cables,
    "power": draw_power, "make": make, "mirror": look_in,
    "surgery": lie_down,
}
WORDS = tuple(f"device.{k}" for k in (
    "banner_hollow", "banner_wall", "grate_bites", "grate_nothing",
    "cables", "cables_idle", "cables_shock", "power_hum", "power_wand",
    "made", "mirror_self", "mirror_door", "table_cuts", "table_sews"))
