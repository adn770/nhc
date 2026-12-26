"""What others left behind them, or are not done with: tracks, tents,
graves, great bones, and the leavings of a trade.

As in ``_fittings.py``, a work is a function of a :class:`Spot`, by the
``use`` of the things it is for.
"""

from __future__ import annotations

from collections.abc import Callable

from nhc.core.actions._devices import _hurt
from nhc.core.actions._spot import Outcome, Spot, found, point_out
from nhc.i18n import t
from nhc.utils.rng import d20, roll_dice

DIGGERS = ("shovel", "mattock", "pickaxe", "pick")
BLADES = ("dagger", "silver_dagger", "sword", "short_sword", "hand_axe",
          "axe")
IN_TENT = [("rations", 0.35), ("torch", 0.3), ("gold", 0.3, "2d6"),
           ("healing_bandage", 0.2), ("sleeping_bag", 0.1),
           ("tinderbox", 0.15)]
IN_GRAVE = [("gold", 0.6, "3d6"), ("gem_garnet", 0.2), ("dagger", 0.2),
            ("ring_protection", 0.03), ("holy_symbol", 0.1)]
AMONG_BONES = [("gold", 0.35, "3d6"), ("spear", 0.15), ("shield", 0.1),
               ("gem_garnet", 0.15), ("potion_healing", 0.08)]
IN_NET = [("fish", 0.6), ("twine", 0.3), ("gold", 0.05, "1d6")]
IN_DUNG = [("mushroom", 0.3), ("gold", 0.12, "2d6"), ("egg", 0.05)]
IN_VAT = [("face_paint", 0.4)]
MOST_STAKES = [("wooden_stakes", 1.0)]
SIGNED = 5      # hexes that a road sign tells of
FAR = 40        # squares that a track is followed


def _way(dx: int, dy: int) -> str:
    """Which of the eight ways of a map, where south is down."""
    across = "" if abs(dx) * 2 < abs(dy) else "e" if dx > 0 else "w"
    along = "" if abs(dy) * 2 < abs(dx) else "s" if dy > 0 else "n"
    return along + across


def follow(spot: Spot) -> Outcome:
    """Tracks tell of the creature that is nearest, and where it is."""
    here = spot.pos
    near = sorted(
        (max(abs(at.x - here.x), abs(at.y - here.y)), eid, at.x, at.y)
        for eid, ai, at in spot.world.query("AI", "Position")
        if at.level_id == here.level_id and ai.behavior != "henchman"
        and (at.x, at.y) != (here.x, here.y))
    if not near or near[0][0] > FAR:
        return [t("traces.track_old")], True
    if d20() + spot.stat("wisdom") < 9:
        return [t("traces.track_lost")], True
    _, eid, x, y = near[0]
    desc = spot.world.get_component(eid, "Description")
    return [t("traces.track", name=desc.short or desc.name, direction=t(
        f"direction.{_way(x - here.x, y - here.y)}"))], True


def look_in_tent(spot: Spot) -> Outcome:
    if d20() <= 3 and spot.wake("bandit"):
        return [t("traces.tent_awake")], True
    return found(spot, spot.drop(IN_TENT)), True


def dig_up(spot: Spot) -> Outcome:
    if not spot.carries(*DIGGERS):
        return [t("traces.grave_hands")], False
    said = [t("traces.grave_dug")]
    if d20() <= 7 and spot.wake("ghoul" if d20() > 14 else "skeleton"):
        said = [t("traces.grave_wakes")]
    return said + found(spot, spot.drop(IN_GRAVE)), True


def disturb_ants(spot: Spot) -> Outcome:
    """Ants bring up what they find below, grains of gold among it."""
    if d20() + spot.stat("dexterity") < 9:
        return [t("traces.ants_bite", damage=_hurt(spot, "1d2"))], True
    names = spot.drop([("gold", 0.5, "1d4")])
    return (found(spot, names) if names else [t("traces.ants")]), True


def search_bones(spot: Spot) -> Outcome:
    """Of a beast so large that some lie among its ribs who hunted it."""
    if d20() <= 4 and spot.wake("giant_rat"):
        return [t("traces.bones_lair")], True
    names = spot.drop(AMONG_BONES)
    return (found(spot, names) if names else [t("traces.bones")]), True


def cut_reeds(spot: Spot) -> Outcome:
    if not spot.carries(*BLADES):
        return [t("traces.reeds_blade")], False
    if d20() <= 3 and spot.wake("giant_frog"):
        return [t("traces.reeds_frog")], True
    return found(spot, spot.drop([("twine", 0.8)])), True


def peel_willow(spot: Spot) -> Outcome:
    """The bark of a willow eases pain."""
    if not spot.carries(*BLADES):
        return [t("traces.willow_blade")], False
    return [t("traces.willow", hp=spot.heal(roll_dice("1d4")))], True


def pull_stakes(spot: Spot) -> Outcome:
    if d20() + spot.stat("strength") < 11:
        return [t("traces.stakes_fast")], False
    return found(spot, spot.drop(MOST_STAKES)), True


def read_sign(spot: Spot) -> Outcome:
    """Where the road goes, for whoever does not know it."""
    place = point_out(spot.hex_world, SIGNED)
    if place is None:
        return [t("traces.sign_worn")], True
    return [t("traces.sign", **place)], True


def _look_through(table: list[tuple], nothing: str) -> Callable[
        [Spot], Outcome]:
    def look(spot: Spot) -> Outcome:
        names = spot.drop(table)
        return (found(spot, names) if names else [t(nothing)]), True
    return look


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "tracks": follow, "tent": look_in_tent, "mound": dig_up,
    "ants": disturb_ants, "great bones": search_bones, "reeds": cut_reeds,
    "willow": peel_willow, "stakes": pull_stakes,
    "road sign": read_sign,
    "net": _look_through(IN_NET, "traces.net"),
    "muck": _look_through(IN_DUNG, "traces.muck"),
    "dye": _look_through(IN_VAT, "traces.dye"),
}
