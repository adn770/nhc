"""What there is to do at the landmarks of the wilds.

As in ``_fittings.py``, a work is a function of a :class:`Spot`, by the
``use`` of the things it is for (``nhc/sites/landmarks.py`` lays them
out).
"""

from __future__ import annotations

from collections.abc import Callable

from nhc.core.actions import _household as household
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
IN_MINE = [("gold", 0.7, "3d6"), ("gem_topaz", 0.4), ("pickaxe", 0.2),
           ("gem_emerald", 0.08), ("gem_ruby", 0.05)]
IN_HOLD = [("gold", 0.8, "4d6"), ("rope", 0.4), ("lamp_oil", 0.4),
           ("spyglass", 0.12), ("gem_sapphire", 0.12)]
ON_BIER = [("gold", 0.7, "3d6"), ("gem_amethyst", 0.4),
           ("silver_dagger", 0.2), ("ring_protection", 0.05)]
AMBER = [("gem_topaz", 0.9), ("gem_topaz", 0.4), ("gem_opal", 0.15)]
SWALLOWED = [("gold", 0.6, "2d6"), ("healing_herbs", 0.5),
             ("dagger", 0.2), ("gem_garnet", 0.25)]
IN_ICE = [("gem_opal", 0.35), ("spear", 0.4), ("gold", 0.4, "2d6"),
          ("gem_diamond", 0.08), ("ring_elements", 0.05)]
BLACK_GLASS = [("dagger", 0.6), ("arrows", 0.35), ("gem_garnet", 0.3),
               ("gem_ruby", 0.08), ("mirror", 0.1)]
FAR_FIRE = 9    # hexes that a beacon is seen from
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



def go_down_mine(spot: Spot) -> Outcome:
    """Old props, old ore, and somebody who has moved in."""
    if not spot.carries("torch", "lantern"):
        return [t("outdoors.mine_dark")], False
    if d20() <= 5 and spot.wake("kobold"):
        return [t("outdoors.mine_wakes")], True
    said = []
    if d20() + spot.stat("dexterity") < 7:
        said = [t("outdoors.mine_falls", damage=_hurt(spot, "1d4"))]
    return said + found(spot, spot.drop(IN_MINE)), True


def light_beacon(spot: Spot) -> Outcome:
    """Where somebody keeps another, one learns that there is a place."""
    if not spot.carries("tinderbox", "torch"):
        return [t("outdoors.beacon_cold")], False
    place = point_out(spot.hex_world, FAR_FIRE)
    if place is None:
        return [t("outdoors.beacon_alone")], True
    return [t("outdoors.beacon_answer", **place)], True


def rest_in_hut(spot: Spot) -> Outcome:
    return [t("outdoors.hut", hp=spot.heal(roll_dice("1d6+1")))], True


def look_in_hold(spot: Spot) -> Outcome:
    said = ([t("outdoors.hold_rats")]
            if d20() <= 6 and spot.wake("giant_rat") else [])
    return said + found(spot, spot.drop(IN_HOLD)), True


def rob_bier(spot: Spot) -> Outcome:
    """They were laid out with what was theirs, and know it."""
    said = ([t("outdoors.bier_wakes")]
            if d20() <= 8 and spot.wake("skeleton") else [])
    return said + found(spot, spot.drop(ON_BIER)), True


def pry_amber(spot: Spot) -> Outcome:
    if not spot.carries(*TOOLS):
        return [t("outdoors.amber_hard")], False
    return found(spot, spot.drop(AMBER)), True


def stand_by_geyser(spot: Spot) -> Outcome:
    if d20() + spot.stat("dexterity") < 9:
        return [t("outdoors.geyser_scalds",
                  damage=_hurt(spot, "1d4"))], False
    return [t("outdoors.geyser_warm", hp=spot.heal(roll_dice("1d6")))], True


def reach_in_pitcher(spot: Spot) -> Outcome:
    if d20() + spot.stat("dexterity") < 11:
        return [t("outdoors.pitcher_shuts",
                  damage=_hurt(spot, "1d4"))], False
    return found(spot, spot.drop(SWALLOWED)), True


def break_ice(spot: Spot) -> Outcome:
    """Iron or fire opens it, and not always onto something dead."""
    if not spot.carries("torch", *TOOLS):
        return [t("outdoors.block_hard")], False
    said = ([t("outdoors.block_wakes")]
            if d20() <= 5 and spot.wake("frozen_dead") else [])
    return said + found(spot, spot.drop(IN_ICE)), True


def wash_gold(spot: Spot) -> Outcome:
    if d20() + spot.stat("wisdom") < 11:
        return [t("outdoors.gold_none")], False
    return found(spot, spot.drop([("gold", 1.0, "2d6")])), True


def rub_toad(spot: Spot) -> Outcome:
    """One rubs its back and hopes; one never knows with toads."""
    roll = d20()
    if roll <= 5:
        return [t("outdoors.toad_croak")], True
    if roll <= 12:
        names = spot.drop([("gold", 1.0, "2d6")])
        return [t("outdoors.toad_coins", items=", ".join(names))], True
    status = spot.status()
    status.blessed = max(status.blessed, 80)
    return [t("outdoors.toad_luck")], True


def touch_cube(spot: Spot) -> Outcome:
    """It shows the way, gives one other eyes, or is too much."""
    status, roll = spot.status(), d20()
    if roll <= 6:
        status.confused = max(status.confused, 8)
        return [t("outdoors.cube_dizzy")], True
    place = point_out(spot.hex_world, 2 * FAR) if roll > 12 else None
    if place is None:
        status.infravision = max(status.infravision, 200)
        return [t("outdoors.cube_eyes")], True
    return [t("outdoors.cube_shows", **place)], True


def crawl_in(spot: Spot) -> Outcome:
    return _tomb(spot, 5)


def break_glass(spot: Spot) -> Outcome:
    """Black glass: it cuts whoever takes it with bare hands."""
    if not spot.carries(*TOOLS) and d20() + spot.stat("dexterity") < 10:
        return [t("outdoors.glass_cuts", damage=_hurt(spot, "1d4"))], False
    return [t("outdoors.glass_breaks")] + found(
        spot, spot.drop(BLACK_GLASS)), True


def lean_over_lava(spot: Spot) -> Outcome:
    """A fire that nobody has to feed."""
    if d20() + spot.stat("dexterity") < 8:
        return [t("outdoors.cone_spits", damage=_hurt(spot, "1d6"))], False
    if household.raw_food(spot) is not None:
        return household.cook(spot)
    return [t("outdoors.cone_warm", hp=spot.heal(roll_dice("1d4")))], True


def breathe_in(spot: Spot) -> Outcome:
    """It chokes one, clears the chest, or shows things."""
    roll = d20()
    if roll + spot.stat("constitution") < 7:
        return [t("outdoors.fumes_choke", damage=_hurt(spot, "1d4"))], False
    place = point_out(spot.hex_world, 2 * FAR) if roll > 14 else None
    if place is not None:
        return [t("outdoors.fumes_show", **place)], True
    if spot.world.has_component(spot.actor, "Poison"):
        spot.world.remove_component(spot.actor, "Poison")
    return [t("outdoors.fumes_clear", hp=spot.heal(roll_dice("1d6")))], True


def climb_columns(spot: Spot) -> Outcome:
    """Steps for a giant, with a view from the last one."""
    if d20() + spot.stat("dexterity") < 6:
        return [t("outdoors.columns_slip", damage=_hurt(spot, "1d4"))], False
    place = point_out(spot.hex_world, FAR)
    if place is None:
        return [t("outdoors.columns_top")], True
    return [t("outdoors.columns_view", **place)], True


def catch_frog(spot: Spot) -> Outcome:
    return [t("outdoors.frog")], True


def pick_up_toad(spot: Spot) -> Outcome:
    return [t("outdoors.toad")], True


def catch_lizard(spot: Spot) -> Outcome:
    return [t("outdoors.lizard")], True


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "lookout": look_out, "climb": climb, "bathe": bathe,
    "star": chip_star, "tar": reach_in_tar, "ice": look_under_ice,
    "cleft": squeeze_in, "barrow": break_seal,
    "open barrow": enter_open_barrow, "turf": cut_turf,
    "barrow pit": go_down_pit, "mine": go_down_mine,
    "beacon": light_beacon, "hut": rest_in_hut, "hold": look_in_hold,
    "bier": rob_bier, "amber": pry_amber, "geyser": stand_by_geyser,
    "pitcher": reach_in_pitcher, "ice block": break_ice,
    "gold": wash_gold, "stone toad": rub_toad, "cube": touch_cube,
    "naveta": crawl_in, "frog": catch_frog, "toad": pick_up_toad,
    "lizard": catch_lizard, "obsidian": break_glass,
    "spatter cone": lean_over_lava, "fumarole": breathe_in,
    "columns": climb_columns,
}
WORDS = tuple(f"outdoors.{k}" for k in (
    "tower_view", "tower_known", "tree_fall", "tree_leaves", "tree_view",
    "spring", "star_hard", "tar_keeps", "ice_hand", "ice_dark",
    "cleft_slip", "barrow_sealed", "barrow_wakes", "barrow_robber",
    "barrow_turf", "barrow_fall", "mine_dark", "mine_wakes", "mine_falls",
    "beacon_cold", "beacon_alone", "beacon_answer", "hut", "hold_rats",
    "bier_wakes", "amber_hard", "geyser_scalds", "geyser_warm",
    "pitcher_shuts", "block_hard", "block_wakes", "gold_none",
    "toad_croak", "toad_coins", "toad_luck", "cube_dizzy", "cube_eyes",
    "cube_shows", "frog", "toad", "lizard", "glass_cuts", "glass_breaks",
    "cone_spits", "cone_warm", "fumes_choke", "fumes_show", "fumes_clear",
    "columns_slip", "columns_top", "columns_view"))
