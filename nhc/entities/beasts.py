"""The animals that go about their own business, and their ways.

They are laid out as things are (``Decor``), so that a map can be
printed with them. When a level comes into play they are let loose
(``let_loose``): each becomes an entity with a ``Beast`` component,
which moves as ``nhc/ai/fauna.py`` tells. They are nobody's enemies and
have no ``AI`` component: no spell, arrow or henchman aims at them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from nhc.dungeon.model import (
    Decor, EntityPlacement, Level, Terrain, Tile,
)
from nhc.entities.components import (
    Beast, BlocksMovement, Description, Renderable,
)
from nhc.i18n import current_lang
from nhc.rendering.things import THINGS

FOWL = frozenset({"chicken", "rooster", "chicks", "duck", "pigeon"})
GRASS_EATER = frozenset({"apple", "bread", "berries", "wolfsbane"})
MEAT_EATER = frozenset({"dried_meat", "game_meat", "fish", "cheese", "rations"})
PECKER = frozenset({"bread", "berries", "rations"})
ANYTHING = GRASS_EATER | MEAT_EATER | {"mushroom", "garlic", "honeycomb"}


@dataclass(frozen=True)
class Habit:
    """How a kind of animal lives."""

    # "herd", "fowl", "pond", "dog", "cat", "wild", "fox", "owl", "bat"
    way: str
    glyph: str
    color: str
    stir: float         # how often it takes a step for no reason
    wary: int = 0       # how near the hero may come before it runs
    stride: int = 1     # squares a turn, when it runs
    roam: int = 6       # squares from where it lives
    eats: frozenset[str] = frozenset()
    leaves: str = ""    # how it gets away: "wings", "tree", "edge", "hole"
    swims: bool = False
    walks: bool = True      # out of the water
    hunts: frozenset[str] = frozenset()
    meat: int = 0       # pieces of it, for who hunts it
    nocturnal: bool = False     # as lively at night as others by day


def _herd(color: str, stir: float = 0.12, **kw: Any) -> Habit:
    return Habit("herd", "q", color, stir, eats=GRASS_EATER, **kw)


def _fowl(color: str, **kw: Any) -> Habit:
    return Habit("fowl", "b", color, 0.35, wary=1, eats=PECKER, **kw)


HABITS: dict[str, Habit] = {
    "cow": _herd("white"), "brown-cow": _herd("yellow"),
    "bull": _herd("bright_black", 0.06), "calf": _herd("yellow", 0.2),
    "sheep": _herd("bright_white"), "black-sheep": _herd("bright_black"),
    "lamb": _herd("bright_white", 0.3), "goat": _herd("white", 0.25),
    "horse": _herd("yellow"), "grey-horse": _herd("white"),
    "donkey": _herd("bright_black", 0.08),
    "pig": Habit("herd", "q", "bright_magenta", 0.2, eats=ANYTHING),
    "piglets": Habit("herd", "q", "bright_magenta", 0.3, eats=ANYTHING),
    "chicken": _fowl("bright_white"), "rooster": _fowl("bright_red"),
    "chicks": _fowl("bright_yellow"),
    "goose": Habit("pond", "b", "bright_white", 0.25, eats=PECKER, swims=True),
    "duck": Habit("pond", "b", "green", 0.3, wary=1, eats=PECKER, swims=True),
    "frog": Habit("pond", "f", "green", 0.15, wary=2, stride=2, swims=True),
    "toad": Habit("pond", "f", "yellow", 0.06, swims=True),
    "lizard": Habit("wild", "r", "green", 0.15, wary=2, stride=2),
    "dog": Habit("dog", "d", "yellow", 0.25, roam=9, eats=MEAT_EATER),
    "cat": Habit("cat", "c", "yellow", 0.15, roam=9, eats=MEAT_EATER,
                 hunts=frozenset({"mouse"})),
    "stag": Habit("wild", "q", "yellow", 0.15, wary=7, stride=2, roam=10,
                  eats=GRASS_EATER, leaves="edge", meat=3),
    "doe": Habit("wild", "q", "yellow", 0.15, wary=7, stride=2, roam=10,
                 eats=GRASS_EATER, leaves="edge", meat=2),
    "boar": Habit("wild", "q", "bright_black", 0.2, wary=4, roam=10,
                  eats=ANYTHING, leaves="edge", meat=3),
    "rabbit": Habit("wild", "r", "white", 0.3, wary=4, stride=2,
                    eats=GRASS_EATER, leaves="edge", meat=1),
    "squirrel": Habit("wild", "r", "bright_red", 0.45, wary=3, stride=2,
                      eats=GRASS_EATER, leaves="tree"),
    "crow": Habit("wild", "b", "bright_black", 0.3, wary=3,
                  eats=ANYTHING, leaves="wings"),
    "heron": Habit("wild", "b", "white", 0.08, wary=5, swims=True,
                   eats=frozenset({"fish"}), leaves="wings"),
    "fox": Habit("fox", "d", "bright_red", 0.4, wary=5, stride=2, roam=20,
                 eats=MEAT_EATER, leaves="edge", hunts=FOWL | {"rabbit"},
                 nocturnal=True),
    "pigeon": Habit("wild", "b", "white", 0.4, wary=1, eats=PECKER,
                    leaves="wings"),
    "gull": Habit("wild", "b", "bright_white", 0.3, wary=2, swims=True,
                  eats=MEAT_EATER | PECKER, leaves="wings"),
    "swan": Habit("pond", "b", "bright_white", 0.2, eats=PECKER, swims=True),
    "mouse": Habit("wild", "r", "white", 0.5, wary=2, stride=2,
                   eats=ANYTHING, leaves="hole", nocturnal=True),
    "hedgehog": Habit("wild", "r", "yellow", 0.15, eats=ANYTHING,
                      nocturnal=True),
    "owl": Habit("owl", "b", "yellow", 0.0, wary=2, roam=12, leaves="wings",
                 hunts=frozenset({"mouse", "lizard"}), nocturnal=True),
    "pipistrelle": Habit("bat", "b", "bright_black", 0.9, wary=1, stride=2,
                         roam=4, nocturnal=True),
    "fish-shoal": Habit("wild", "~", "cyan", 0.4, wary=2, stride=2,
                        eats=PECKER, swims=True, walks=False),
}
# These are several under one name, and nothing is told of them.
MANY = frozenset({"piglets", "chicks"})
HERS: dict[str, frozenset[str]] = {
    "ca": frozenset({
        "cow", "brown-cow", "sheep", "black-sheep", "goat", "chicken",
        "goose", "frog", "lizard", "doe", "fox", "gull", "owl",
        "pipistrelle"}),
    "es": frozenset({
        "cow", "brown-cow", "sheep", "black-sheep", "goat", "chicken",
        "goose", "frog", "lizard", "doe", "squirrel", "heron", "gull",
        "pigeon", "owl"}),
}


def parts_of(thing: str, size: float = 1.0, turn: float = 0.0,
             at: tuple[int, int] = (0, 0)) -> dict[str, Any]:
    """The components of an animal, but for its place."""
    habit, names, lang = HABITS[thing], THINGS[thing].names, current_lang()
    name = names.get(lang, names["en"])
    gender = "" if lang not in HERS else (
        "f" if thing in HERS[lang] else "m")
    return {
        "Beast": Beast(thing, size, turn, *at),
        "BlocksMovement": BlocksMovement(),
        "Description": Description(name=name, short=name, gender=gender),
        "Renderable": Renderable(habit.glyph, habit.color, render_order=2),
    }


_TURNS = {"": 0.0, "south": 0.0, "west": 90.0, "north": 180.0, "east": 270.0}


def at_home_on(habit: Habit, tile: Tile) -> bool:
    """Whether it goes on such ground, or in the water."""
    return habit.swims if tile.terrain is Terrain.WATER else habit.walks


def _loose(level: Level, decor: Decor, taken: set[tuple[int, int]]) -> bool:
    if decor.thing not in HABITS or (decor.x, decor.y) in taken:
        return False
    if decor.holds or decor.look or decor.secret:
        return False    # an author has something to say of this one
    tile = level.tile_at(decor.x, decor.y)
    return tile is not None and tile.walkable and not tile.feature and (
        at_home_on(HABITS[decor.thing], tile))


def let_loose(level: Level) -> None:
    """Turn the animals that are drawn on a level into live ones."""
    taken = {(e.x, e.y) for e in level.entities}
    kept = []
    for decor in level.decor:
        if not _loose(level, decor, taken):
            kept.append(decor)
            continue
        taken.add((decor.x, decor.y))
        level.entities.append(EntityPlacement(
            "beast", decor.thing, decor.x, decor.y, extra={
                "size": decor.size,
                "turn": (_TURNS[decor.facing] + decor.turn) % 360}))
    level.decor[:] = kept
