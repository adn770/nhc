"""What there is to do at the landmarks of the wilds.

As in ``_fittings.py``, a work is a function of a :class:`Spot`, by the
``use`` of the things it is for (``nhc/sites/landmarks.py`` lays them
out).
"""

from __future__ import annotations

from collections.abc import Callable

from nhc.core.actions._devices import _hurt
from nhc.core.actions._spot import Outcome, Spot, found, point_out
from nhc.i18n import t
from nhc.utils.rng import d20, roll_dice

FAR = 4         # hexes that one sees from the top of a tree
TOOLS = ("pickaxe", "pick", "mattock", "hammer", "chisel", "drill")
STAR = [("gem_opal", 0.7), ("gem_diamond", 0.15), ("ring_elements", 0.04),
        ("gem_topaz", 1.0)]
IN_TAR = [("tar_pot", 0.7), ("gold", 0.6, "3d6"), ("dagger", 0.2),
          ("shield", 0.15), ("gem_garnet", 1.0)]
HIDDEN = [("gold", 1.0, "4d6"), ("potion_healing", 0.4),
          ("gem_sapphire", 0.15), ("scroll_identify", 0.15)]
IN_BARROW = [("gold", 0.9, "4d6"), ("gem_garnet", 0.4), ("sword", 0.2),
             ("shield", 0.2), ("ring_protection", 0.08),
             ("gem_sapphire", 0.15)]
LEFT_BEHIND = [("gold", 0.4, "1d6"), ("torch", 0.4), ("dagger", 0.25),
               ("candles", 0.3)]


def look_out(spot: Spot) -> Outcome:
    """From a tower one sees the hexes about."""
    hw = spot.hex_world
    here = hw.exploring_hex if hw is not None else None
    before = len(hw.revealed) if hw is not None else 0
    if here is not None:
        hw.reveal_with_neighbors(here)
    if hw is None or len(hw.revealed) == before:
        return [t("outdoors.tower_known")], True
    return [t("outdoors.tower_view")], True


def climb(spot: Spot) -> Outcome:
    if d20() + spot.stat("dexterity") < 7:
        return [t("outdoors.tree_fall", damage=_hurt(spot, "1d4"))], False
    place = point_out(spot.hex_world, FAR)
    if place is None:
        return [t("outdoors.tree_leaves")], True
    return [t("outdoors.tree_view", **place)], True


def bathe(spot: Spot) -> Outcome:
    if spot.world.has_component(spot.actor, "Poison"):
        spot.world.remove_component(spot.actor, "Poison")
    return [t("outdoors.spring", hp=spot.heal(roll_dice("2d6")))], True


def chip_star(spot: Spot) -> Outcome:
    if not spot.carries(*TOOLS):
        return [t("outdoors.star_hard")], False
    return found(spot, spot.drop(STAR)), True


def reach_in_tar(spot: Spot) -> Outcome:
    if d20() + spot.stat("strength") < 11:
        return [t("outdoors.tar_keeps")], True
    return found(spot, spot.drop(IN_TAR)), True


def look_under_ice(spot: Spot) -> Outcome:
    luck = d20()
    if luck <= 3 and spot.wake("frozen_dead"):
        return [t("outdoors.ice_hand")], True
    if not spot.carries("fishing_rod"):
        return [t("outdoors.ice_dark")], False
    if luck < 9:
        return [t("nature.fish_none")], False
    spot.drop([("fish", 1.0)])
    return [t("nature.fish_caught")], True


def squeeze_in(spot: Spot) -> Outcome:
    """Where one would hide something, behind falling water."""
    if d20() + spot.stat("dexterity") < 7:
        return [t("outdoors.cleft_slip", damage=_hurt(spot, "1d4"))], False
    return found(spot, spot.drop(HIDDEN)), True


def _tomb(spot: Spot, luck: int) -> Outcome:
    """What lies in a barrow, if whoever lies there lets one have it."""
    if d20() <= luck and spot.wake("skeleton"):
        said = [t("outdoors.barrow_wakes")]
    else:
        said = []
    return said + found(spot, spot.drop(IN_BARROW)), True


def break_seal(spot: Spot) -> Outcome:
    """A slab bars the way in: a tool will move it, or a strong back."""
    if not spot.carries(*TOOLS) and d20() + spot.stat("strength") < 15:
        return [t("outdoors.barrow_sealed")], False
    return _tomb(spot, 7)


def enter_open_barrow(spot: Spot) -> Outcome:
    """Somebody was here before, and did not always come out."""
    if d20() <= 5 and spot.wake("zombie"):
        return [t("outdoors.barrow_robber")], True
    return found(spot, spot.drop(LEFT_BEHIND)), True


def cut_turf(spot: Spot) -> Outcome:
    if not spot.carries("shovel", *TOOLS):
        return [t("outdoors.barrow_turf")], False
    return _tomb(spot, 7)


def go_down_pit(spot: Spot) -> Outcome:
    """The roof has come in; with a rope one gets down unhurt."""
    said = []
    if not spot.carries("rope") and d20() + spot.stat("dexterity") < 11:
        said = [t("outdoors.barrow_fall", damage=_hurt(spot, "1d6"))]
        health = spot.world.get_component(spot.actor, "Health")
        if health is not None and health.current <= 0:
            return said, False
    more, spent = _tomb(spot, 4)
    return said + more, spent


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "lookout": look_out, "climb": climb, "bathe": bathe,
    "star": chip_star, "tar": reach_in_tar, "ice": look_under_ice,
    "cleft": squeeze_in, "barrow": break_seal,
    "open barrow": enter_open_barrow, "turf": cut_turf,
    "barrow pit": go_down_pit,
}
WORDS = tuple(f"outdoors.{k}" for k in (
    "tower_view", "tower_known", "tree_fall", "tree_leaves", "tree_view",
    "spring", "star_hard", "tar_keeps", "ice_hand", "ice_dark",
    "cleft_slip", "barrow_sealed", "barrow_wakes", "barrow_robber",
    "barrow_turf", "barrow_fall"))
