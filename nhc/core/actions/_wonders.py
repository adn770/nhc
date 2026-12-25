"""What there is to do with the stranger things of special rooms.

As in ``_fittings.py``, a work is a function of a :class:`Spot`, by the
``use`` of the things it is for.
"""

from __future__ import annotations

from collections.abc import Callable

from nhc.core.actions._helpers import _msg
from nhc.core.actions._spot import Outcome, Spot, found
from nhc.core.events import MessageEvent
from nhc.entities.components import StatusEffect
from nhc.i18n import t
from nhc.rules.combat import apply_damage
from nhc.utils.rng import d20, get_rng, roll_dice
from nhc.utils.spatial import chebyshev

SEEN_FROM_CONSOLE = 14      # squares about it
HEARD = 8                   # squares from a bell
STUNNED = 4                 # turns, for the dead who hear one
QUICK, DIZZY = 25, 8        # turns, by how the sand falls
LUCK = 120                  # turns of a wish come true
GIFTS = ("gem_topaz", "gem_opal", "potion_healing", "glass_piece_3")
IN_WEBS = [("gold", 0.6, "3d6"), ("dagger", 0.15), ("rope", 0.15),
           ("potion_healing", 0.08), ("gem_garnet", 0.10)]
WITH_SLEEPER = [("potion_healing", 0.4), ("healing_bandage", 0.5),
                ("gem_sapphire", 0.1)]


def cut_open(spot: Spot) -> Outcome:
    """A bundle in a web: somebody's things, or whoever spun it."""
    if d20() <= 5 and spot.wake("giant_tarantula" if spot.level.depth > 4
                                else "giant_centipede"):
        return [t("wonder.cocoon_bites")], True
    names = spot.drop(IN_WEBS)
    return ([t("wonder.cocoon_empty")] if not names else found(spot, names)
            ), True


def turn_over(spot: Spot) -> Outcome:
    """Time runs faster for one, or in circles."""
    status = spot.status()
    if d20() + spot.stat("wisdom") >= 9:
        status.hasted = max(status.hasted, QUICK)
        return [t("wonder.sand_fast")], True
    status.confused = max(status.confused, DIZZY)
    return [t("wonder.sand_round")], True


def press_keys(spot: Spot) -> Outcome:
    """A map of what is about, or a spark; one may try again after it."""
    if d20() + spot.stat("intelligence") >= 10:
        for x, y, tile in spot.level.iter_world():
            if chebyshev(spot.x, spot.y, x, y) <= SEEN_FROM_CONSOLE:
                tile.explored = True
        return [t("wonder.console_map")], True
    health = spot.world.get_component(spot.actor, "Health")
    # It hurts, but no machine this old kills anybody.
    hurt = min(roll_dice("1d4"), health.current - 1) if health else 0
    if hurt > 0:
        apply_damage(health, hurt)
    return [t("wonder.console_spark", damage=max(0, hurt))], False


def lift_lid(spot: Spot) -> Outcome:
    luck = d20()
    if luck <= 6 and spot.wake(get_rng().choice(("zombie", "ghoul"))
                               if spot.level.depth > 2 else "zombie"):
        return [t("wonder.pod_wakes")], True
    if luck >= 17:
        return [t("wonder.pod_heals", hp=spot.heal(1000))], True
    names = spot.drop(WITH_SLEEPER)
    return ([t("wonder.pod_dust")] if not names else found(spot, names)
            ), True


def toll(spot: Spot) -> Outcome:
    """The dead cannot abide it."""
    level_id = spot.pos.level_id
    dead = [eid for eid, _, at in spot.world.query("Undead", "Position")
            if at.level_id == level_id
            and chebyshev(spot.x, spot.y, at.x, at.y) <= HEARD]
    for eid in dead:
        status = spot.world.get_component(eid, "StatusEffect")
        if status is None:
            status = StatusEffect()
            spot.world.add_component(eid, "StatusEffect", status)
        status.paralyzed = max(status.paralyzed, STUNNED)
        spot.events.append(MessageEvent(
            text=_msg("wonder.toll_dead", spot.world, target=eid)))
    return [t("wonder.toll", thing=spot.name)], bool(dead)


def wish(spot: Spot) -> Outcome:
    """In the eye of a figure on a hillside."""
    luck = d20() + spot.stat("charisma")
    if luck >= 18:
        return [t("wonder.wish_gift", items=", ".join(
            spot.drop([(get_rng().choice(GIFTS), 1.0)])))], True
    if luck >= 9:
        status = spot.status()
        status.blessed = max(status.blessed, LUCK)
        return [t("wonder.wish_luck")], True
    return [t("wonder.wish_wind")], True


def unseal(spot: Spot) -> list[MessageEvent]:
    """Open the vault of the room, if this was the last of its seals."""
    level, at = spot.level, (spot.x, spot.y)
    for room in level.rooms:
        if room.seal != spot.thing or at not in (own := room.floor_tiles()):
            continue
        if any(d.thing == room.seal and not d.used and (d.x, d.y) in own
               for d in level.decor):
            return [MessageEvent(text=t("wonder.vault_stirs"))]
        shut = [tile for vault in level.rooms
                if vault.id.startswith(f"{room.id}.")
                for s in vault.floor_tiles()
                if (tile := level.tile_at(*s)).feature == "door_secret"]
        for tile in shut:
            tile.feature = "door_closed"
        return [MessageEvent(text=t("wonder.vault_opens"))] if shut else []
    return []


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "cocoon": cut_open, "sand": turn_over, "keys": press_keys,
    "pod": lift_lid, "toll": toll, "wish": wish,
}
WORDS = tuple(f"wonder.{k}" for k in (
    "cocoon_bites", "cocoon_empty", "sand_fast", "sand_round",
    "console_map", "console_spark", "pod_wakes", "pod_heals", "pod_dust",
    "toll", "toll_dead", "vault_stirs", "vault_opens",
    "wish_gift", "wish_luck", "wish_wind"))
