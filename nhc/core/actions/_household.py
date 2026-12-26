"""What one can do with the furniture of a house.

Sleep in the beds, cook, brew, hone a blade, hit the dummy. A work is a
function of a :class:`Spot`, named in :data:`WORKS` by the ``use`` of
the things it is for. Those that can be done again have a test in
:data:`READY`, so that a search passes over them while they cannot.
"""

from __future__ import annotations

from collections.abc import Callable

from nhc.core.actions._crafts import RECIPES, can_make, knead, make
from nhc.core.actions._engines import ENGINES, can_fire, fire
from nhc.core.actions._furniture import rummage
from nhc.core.actions._spot import Outcome, Spot, found, point_out
from nhc.i18n import t
from nhc.rules.advancement import check_level_up
from nhc.utils.rng import d20, get_rng, roll_dice

# What is better cooked, and what each thing brews.
RAW = ("fish", "game_meat", "mushroom", "dried_meat")
BREWS = {
    "healing_herbs": "potion_healing",
    "wolfsbane": "potion_purification",
    "garlic": "potion_purification",
    "mushroom": "potion_mind_vision",
}
HOT_MEAL = 400          # satiation
MILK = 150
HONED_TURNS = 150
HONED_DAMAGE = 1
LESSON = 10             # experience, for each level
NAP_HOURS = 4
EPITAPHS = 12
BOOKS = 20
ANYWHERE = 99           # hexes: the whole map


# ── once a day ───────────────────────────────────────────────

def _day(spot: Spot) -> int:
    if spot.hex_world is not None:
        return spot.hex_world.day
    return 1 + spot.world.turn // 1000


def _rested(spot: Spot, what: str) -> bool:
    """Whether the hero has not done this today."""
    player = spot.world.get_component(spot.actor, "Player")
    done = getattr(player, "done_on", None) or {}
    return done.get(what, 0) < _day(spot)


def _done(spot: Spot, what: str) -> None:
    player = spot.world.get_component(spot.actor, "Player")
    if player is not None:
        player.done_on = {**(getattr(player, "done_on", None) or {}),
                          what: _day(spot)}


# ── bed and board ────────────────────────────────────────────

def in_danger(spot: Spot) -> bool:
    from nhc.ai.behavior import PEACEFUL_BEHAVIORS

    here = spot.pos.level_id
    for _, ai, at in spot.world.query("AI", "Position"):
        tile = spot.level.tile_at(at.x, at.y)
        if (at.level_id == here and tile is not None and tile.visible
                and ai.behavior not in PEACEFUL_BEHAVIORS
                and ai.behavior != "henchman"):
            return True
    return False


def sleep(spot: Spot) -> Outcome:
    if not _rested(spot, "sleep"):
        return [t("house.sleep_not_tired")], False
    if in_danger(spot):
        return [t("house.sleep_danger")], False
    player = spot.world.get_component(spot.actor, "Player")
    gained = spot.heal(roll_dice("1d8") + (player.level if player else 1))
    if spot.hex_world is not None:
        spot.hex_world.advance_clock_hours(NAP_HOURS)
    _done(spot, "sleep")
    return [t("house.sleep_well", hp=gained)], False


def raw_food(spot: Spot) -> tuple[int, str] | None:
    return spot.carried(RAW)


def _feed(spot: Spot, amount: int) -> None:
    hunger = spot.world.get_component(spot.actor, "Hunger")
    if hunger is not None:
        hunger.current = min(hunger.maximum, hunger.current + amount)


def cook(spot: Spot) -> Outcome:
    raw = raw_food(spot)
    if raw is None:
        return [t("house.cook_nothing")], False
    name = spot.use_up(raw[0])
    _feed(spot, HOT_MEAL)
    return [t("house.cook_meal", item=name,
              hp=spot.heal(roll_dice("1d4+1")))], False


def milk(spot: Spot) -> Outcome:
    if not _rested(spot, "milk"):
        return [t("house.milk_dry")], False
    _feed(spot, MILK)
    _done(spot, "milk")
    return [t("house.milk_warm", thing=spot.name)], False


def wash(spot: Spot) -> Outcome:
    if spot.world.has_component(spot.actor, "Poison"):
        spot.world.remove_component(spot.actor, "Poison")
        return [t("house.wash_poison")], False
    return [t("house.wash_clean")], True


# ── trades ───────────────────────────────────────────────────

def brew(spot: Spot) -> Outcome:
    raw = spot.carried(BREWS)
    if raw is None:
        return [t("house.brew_nothing")], False
    item, kind = raw
    name = spot.use_up(item)
    if d20() + spot.stat("intelligence") < 8:
        return [t("house.brew_smoke")], False
    made = spot.drop([(BREWS[kind], 1.0)])
    return [t("house.brew_done", item=name, potion=", ".join(made))], False


def _weapon(spot: Spot) -> int | None:
    equip = spot.world.get_component(spot.actor, "Equipment")
    return equip.weapon if equip is not None else None


def hone(spot: Spot) -> Outcome:
    weapon = _weapon(spot)
    if weapon is None:
        return [t("house.hone_no_weapon")], False
    if spot.status().honed > HONED_TURNS // 2:
        return [t("house.hone_enough")], False
    spot.status().honed = HONED_TURNS
    name = spot.world.get_component(weapon, "Description").name
    return [t("house.hone_done", item=name.lower())], False


def train(spot: Spot) -> Outcome:
    player = spot.world.get_component(spot.actor, "Player")
    if player is None or not _rested(spot, "train"):
        return [t("house.train_enough")], False
    xp = LESSON * player.level
    player.xp += xp
    _done(spot, "train")
    return [t("house.train_done", xp=xp),
            *check_level_up(spot.world, spot.actor)], False


# ── far places ───────────────────────────────────────────────

def study(spot: Spot) -> Outcome:
    """A book left open, or a globe with a pin in it."""
    place = (point_out(spot.hex_world, ANYWHERE)
             if d20() + spot.stat("intelligence") >= 11 else None)
    if place is None:
        return [t("house.study_nothing")], True
    return [t("house.study_place", **place)], True


def browse(spot: Spot) -> Outcome:
    """Books: something between the pages, or something on them."""
    names = rummage(spot.world, spot.decor, "books", spot.pos)
    if names:
        return found(spot, names), True
    title = t(f"book.{get_rng().randrange(BOOKS)}")
    said = [t("house.leaf_through", book=title)]
    if d20() + spot.stat("intelligence") >= 18:
        place = point_out(spot.hex_world, ANYWHERE)
        if place is not None:
            said.append(t("house.study_place", **place))
    return said, True


def look_afar(spot: Spot, reach: int = 2) -> Outcome:
    from nhc.hexcrawl.coords import distance

    hw = spot.hex_world
    here = hw.exploring_hex if hw is not None else None
    if here is None:
        return [t("house.study_nothing")], True
    for at in hw.cells:
        if distance(here, at) <= reach:
            hw.reveal(at)
    return [t("house.telescope")], True


# ── odds and ends ────────────────────────────────────────────

def open_cage(spot: Spot) -> Outcome:
    luck = d20()
    if luck <= 7 and spot.wake(
            get_rng().choice(("giant_rat", "giant_bat", "giant_centipede"))):
        return [t("house.cage_beast")], True
    if luck >= 15:
        spot.drop([("gem_garnet", 1.0)])
        return [t("house.cage_bird")], True
    return [t("house.cage_empty")], True


def sit_enthroned(spot: Spot) -> Outcome:
    if d20() + spot.stat("wisdom") >= 15:
        return [t("house.throne_drawer")] + found(
            spot, spot.drop([("gold", 1.0, "5d6")])), True
    return [t("house.throne_sit")], True


def play(spot: Spot) -> Outcome:
    """For whoever is there to hear it."""
    from nhc.ai.behavior import PEACEFUL_BEHAVIORS

    here = spot.pos
    crowd = sum(
        ai.behavior in PEACEFUL_BEHAVIORS and at.level_id == here.level_id
        and max(abs(at.x - here.x), abs(at.y - here.y)) <= 8
        for _, ai, at in spot.world.query("AI", "Position"))
    if not crowd:
        return [t("house.play_alone")], False
    if not _rested(spot, "play"):
        return [t("house.play_enough")], False
    _done(spot, "play")
    player = spot.world.get_component(spot.actor, "Player")
    if player is None or d20() + spot.stat("charisma") < 10:
        return [t("house.play_badly")], False
    coins = roll_dice("1d6") + min(crowd, 6)
    player.gold += coins
    return [t("house.play_well", gold=coins)], False


def read_epitaph(spot: Spot) -> Outcome:
    return [t(f"epitaph.{(spot.x * 7 + spot.y * 5) % EPITAPHS}")], True


WORKS: dict[str, Callable[[Spot], Outcome]] = {
    "sleep": sleep, "cook": cook, "milk": milk, "wash": wash, "brew": brew,
    "hone": hone, "train": train, "study": study, "read": browse,
    "telescope": look_afar,
    "cage": open_cage, "throne": sit_enthroned, "play": play,
    "epitaph": read_epitaph, "knead": knead,
    **{use: make(use) for use in RECIPES},
    **{use: fire(use) for use in ENGINES},
}
# The others can always be done, until they are spent.
READY: dict[str, Callable[[Spot], bool]] = {
    "sleep": lambda s: _rested(s, "sleep") and not in_danger(s),
    "cook": lambda s: raw_food(s) is not None,
    "milk": lambda s: _rested(s, "milk"),
    "brew": lambda s: s.carried(BREWS) is not None,
    "hone": lambda s: (_weapon(s) is not None
                       and s.status().honed <= HONED_TURNS // 2),
    "train": lambda s: _rested(s, "train"),
    "play": lambda s: _rested(s, "play"),
    "knead": lambda s: _rested(s, "knead"),
    **{use: can_make(use) for use in RECIPES},
    **{use: can_fire(use) for use in ENGINES},
}


def is_ready(spot: Spot) -> bool:
    """Whether a thing would do something for the hero now."""
    from nhc.core.actions._fittings import READY as FITTINGS
    from nhc.rendering.things import THINGS

    if spot.decor is not None and spot.decor.holds:
        return True
    use = THINGS[spot.thing].use
    test = READY.get(use) or FITTINGS.get(use)
    return test is None or test(spot)


WORDS = tuple(f"house.{k}" for k in (
    "sleep_well", "sleep_not_tired", "sleep_danger", "cook_meal",
    "cook_nothing", "milk_warm", "milk_dry", "wash_poison", "wash_clean",
    "brew_done", "brew_smoke", "brew_nothing", "hone_done", "hone_enough",
    "hone_no_weapon", "train_done", "train_enough", "study_place",
    "study_nothing", "telescope", "cage_beast", "cage_bird", "cage_empty",
    "throne_drawer", "throne_sit", "play_well", "play_badly", "play_alone",
    "play_enough", "leaf_through",
)) + tuple(f"book.{i}" for i in range(BOOKS)) + tuple(f"epitaph.{i}" for i in range(EPITAPHS))
