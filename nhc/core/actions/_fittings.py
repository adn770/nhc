"""What there is to do with the fittings of a dungeon.

One can put an ear to a door, tip a brazier over somebody, or dig at a
vein of ore. As in ``_household.py``, a work is a function of a
:class:`Spot`, by the ``use`` of the things it is for.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from nhc.core.actions._base import _closed_door_blocks
from nhc.core.actions._furniture import rummage
from nhc.core.actions._death import strike_dead
from nhc.core.actions._helpers import _msg, tempered
from nhc.core.actions._household import _done, _rested, in_danger
from nhc.core.actions._spot import Outcome, Spot, found
from nhc.core.events import Event, MessageEvent
from nhc.entities.components import Poison
from nhc.i18n import t
from nhc.rules.combat import apply_damage, is_dead
from nhc.utils.rng import d20, get_rng, roll_dice
from nhc.utils.spatial import chebyshev

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.dungeon.model import Level

Square = tuple[int, int]
CAGED = ("giant_rat", "giant_centipede", "zombie")
# What a fountain below ground may do, and how often.
WATERS = {"heals": 3, "bless": 2, "eyes": 2, "skin": 2, "coins": 3,
          "sick": 2, "dizzy": 2}
UNDERGROUND = frozenset({"dungeon", "crypt", "cave", "castle", "abyss",
                         "mine", "sacred"})
HEARING = 9             # squares beyond a door
MANY = 3
CIRCLE_TURNS = 80
STEPS = ((0, -1), (1, 0), (0, 1), (-1, 0))
GEMS = [("gem_garnet", 0.4), ("gem_amethyst", 0.2), ("gem_ruby", 0.05),
        ("gold", 1.0, "3d6")]


# ── listening ────────────────────────────────────────────────

def _on_this_side(level: "Level", start: Square, reach: int,
                  shut: set[Square] = frozenset()) -> set[Square]:
    """Squares that one can walk to without opening a door."""
    seen, edge = {start}, [start]
    for _ in range(reach):
        ahead = []
        for x, y in edge:
            for dx, dy in STEPS:
                at = (x + dx, y + dy)
                tile = level.tile_at(*at)
                if (at in seen or at in shut or tile is None
                        or not tile.walkable
                        or _closed_door_blocks(level, x, y, *at)):
                    continue
                seen.add(at)
                ahead.append(at)
        edge = ahead
    return seen


def beyond(world: "World", level: "Level", actor: int,
           ) -> list[int] | None:
    """Who is on the far side of a closed door beside one; None if there
    is no such door."""
    pos = world.get_component(actor, "Position")
    here = (pos.x, pos.y)
    for dx, dy in STEPS:
        there = (pos.x + dx, pos.y + dy)
        doors = [tile for at in (here, there)
                 if (tile := level.tile_at(*at)) is not None
                 and tile.feature in ("door_closed", "door_locked")]
        ahead = level.tile_at(*there)
        if doors and ahead is not None and (
                ahead.walkable or ahead.feature in (
                    "door_closed", "door_locked")) and (
                _closed_door_blocks(level, *here, *there)):
            break
    else:
        return None
    near = _on_this_side(level, here, HEARING)
    # A door in the middle of its square has the square to itself.
    starts = [there] if ahead.walkable else []
    starts += [at for sx, sy in STEPS
               if not ahead.door_side
               and (at := (there[0] + sx, there[1] + sy)) not in near
               and (tile := level.tile_at(*at)) is not None and tile.walkable]
    far: set[Square] = set()
    for start in starts:
        far |= _on_this_side(level, start, HEARING, near)
    return [eid for eid, _, at in world.query("AI", "Position")
            if at.level_id == pos.level_id and (at.x, at.y) in far - near]


def listen(world: "World", level: "Level", actor: int) -> list[Event]:
    """Put an ear to a closed door beside one, if there is any."""
    heard = beyond(world, level, actor)
    if heard is None:
        return []
    stats = world.get_component(actor, "Stats")
    if d20() + (stats.wisdom if stats else 0) < 7:
        return [MessageEvent(text=t("door.unsure"))]
    if not heard:
        key = "silence"
    elif any(world.has_component(eid, "Undead") for eid in heard):
        key = "dead"
    else:
        key = "many" if len(heard) >= MANY else "one"
    return [MessageEvent(text=t(f"door.{key}"))]


# ── fire, stone and bone ─────────────────────────────────────

def foes_beside(spot: Spot) -> list[int]:
    from nhc.ai.behavior import PEACEFUL_BEHAVIORS

    level_id = spot.pos.level_id
    return [eid for eid, ai, at in spot.world.query("AI", "Position")
            if at.level_id == level_id
            and chebyshev(spot.x, spot.y, at.x, at.y) <= 1
            and ai.behavior not in PEACEFUL_BEHAVIORS
            and not spot.world.has_component(eid, "Henchman")]


def tip_coals(spot: Spot) -> Outcome:
    foes = foes_beside(spot)
    if not foes:
        return [t("fit.coals_idle")], False
    harm(spot, foes, "2d6", "fire", "fit.coals_burn")
    return [t("fit.coals_tipped")], True


def harm(spot: Spot, foes: list[int], dice: str, kind: str,
         said: str) -> None:
    """Let foes have it; who is quick has half of it."""
    for eid in foes:
        health = spot.world.get_component(eid, "Health")
        if health is None:
            continue
        stats = spot.world.get_component(eid, "Stats")
        damage = roll_dice(dice)
        if d20() + (stats.dexterity if stats else 0) >= 12:
            damage = max(1, damage // 2)
        spot.events.append(MessageEvent(text=_msg(
            said, spot.world, target=eid,
            damage=apply_damage(
                health, tempered(spot.world, eid, damage, kind)))))
        if is_dead(health):
            strike_dead(spot.world, eid, spot.actor, spot.events)


def dig_ore(spot: Spot) -> Outcome:
    if not spot.carries("pick", "pickaxe", "mattock"):
        return [t("fit.ore_no_pick")], False
    if d20() + spot.stat("strength") < 10:
        return [t("fit.ore_hard")], False
    kind = get_rng().choices(GEMS, weights=(4, 2, 1, 8))[0]
    return [t("fit.ore_yields", items=", ".join(
        spot.drop([(kind[0], 1.0, *kind[2:])])))], True


def open_niche(spot: Spot) -> Outcome:
    if d20() <= 4 and spot.wake("skeleton"):
        return [t("fit.niche_wakes")], True
    return found(spot, rummage(
        spot.world, spot.decor, "grave", spot.pos)), True


def enter_circle(spot: Spot) -> Outcome:
    luck = d20() + spot.stat("intelligence")
    if luck >= 13:
        status = spot.status()
        status.protected = max(status.protected, CIRCLE_TURNS)
        return [t("fit.circle_guards")], True
    if luck <= 5 and spot.wake("fell_spirit"):
        return [t("fit.circle_calls")], True
    return [t("fit.circle_sleeps")], True


def pull(spot: Spot) -> Outcome:
    """A lever opens what is hidden, or else what is locked; and one
    that does neither may have opened a cage."""
    here = spot.pos
    for feature, said in (("door_secret", "secret"), ("door_locked", "lock")):
        doors = [(chebyshev(here.x, here.y, x, y), x, y)
                 for x, y, tile in spot.level.iter_world()
                 if tile.feature == feature]
        if doors:
            _, x, y = min(doors)
            spot.level.tile_at(x, y).feature = "door_closed"
            return [t(f"fit.lever_{said}")], True
    if d20() <= 7 and spot.wake(get_rng().choice(CAGED)):
        return [t("fit.lever_cage")], True
    return [t("fit.lever_nothing")], True


# ── strange fountains ────────────────────────────────────────

def is_strange(spot: Spot) -> bool:
    """Whether the water of a fountain is of the sort found below."""
    about = spot.level.metadata
    return ("fountain" in spot.thing and about is not None
            and getattr(about, "theme", "") in UNDERGROUND)


def _water() -> str:
    return get_rng().choices(list(WATERS), weights=list(WATERS.values()))[0]


def taste(spot: Spot) -> list[str]:
    what, hp, coins = _water(), 0, ""
    status = spot.status()
    if what == "heals":
        hp = spot.heal(1000)
    elif what == "sick":
        spot.world.add_component(spot.actor, "Poison", Poison(
            damage_per_turn=1, turns_remaining=3))
    elif what == "coins":
        coins = ", ".join(spot.drop([("gold", 1.0, "3d6")]))
    else:
        name, turns = {
            "bless": ("blessed", 60), "eyes": ("infravision", 200),
            "dizzy": ("confused", 8), "skin": ("protected", 100)}[what]
        setattr(status, name, max(getattr(status, name), turns))
    return [t(f"fit.water_{what}", hp=hp, items=coins)]


# ── rest and company ─────────────────────────────────────────

def sit(spot: Spot) -> Outcome:
    if in_danger(spot) or not _rested(spot, "sit"):
        return [t("fit.sit_no")], False
    _done(spot, "sit")
    return [t("fit.sit", hp=spot.heal(roll_dice("1d4")))], False


def pat(spot: Spot) -> Outcome:
    return [t("fit.pat", thing=spot.name)], True


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "coals": tip_coals, "ore": dig_ore, "niche": open_niche,
    "circle": enter_circle, "sit": sit, "pat": pat, "pull": pull,
}
READY: dict[str, Callable[[Spot], bool]] = {
    "coals": lambda s: bool(foes_beside(s)),
    "ore": lambda s: s.carries("pick", "pickaxe", "mattock"),
    "sit": lambda s: _rested(s, "sit") and not in_danger(s),
}
WORDS = tuple(f"door.{k}" for k in (
    "silence", "unsure", "dead", "one", "many")) + tuple(
    f"fit.{k}" for k in (
        "coals_idle", "coals_tipped", "coals_burn", "ore_no_pick",
        "ore_hard", "ore_yields", "niche_wakes", "circle_guards",
        "circle_calls", "circle_sleeps", "sit", "sit_no", "pat",
        "lever_secret", "lever_lock", "lever_cage", "lever_nothing",
        *(f"water_{k}" for k in WATERS)))
