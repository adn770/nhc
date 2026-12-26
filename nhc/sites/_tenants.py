"""Whoever holds a ruin now, by what they keep in its yard: the den of
beasts, the camp of bandits, the circle of a cult."""

from __future__ import annotations

import math
import random

from nhc.dungeon.model import Decor, GroundPatch, Level, Rect
from nhc.sites._plots import Plot, corners, squares

# faction → the ground they tread, what is in the middle with its size,
# and what goes round it, from the first to the last.
_Signs = tuple[str, str, float, tuple[str, ...]]
SIGNS: dict[str, _Signs] = {
    "bandit": ("dirt", "campfire", 1.7, (
        "tent", "tent", "chest", "weapon-rack", "stump", "sack-pile")),
    "cultist": ("dirt", "chalk-circle", 2.6, (
        "stained-altar", "candelabrum", "candelabrum", "idol", "bones",
        "brazier")),
    "beast": ("mud", "ribs", 1.4, (
        "bones", "paw-prints", "bones", "skull", "paw-prints", "nest")),
    "undead": ("mud", "open-coffin", 1.0, (
        "barrow-pit", "skull", "coffin", "bones", "gravestone",
        "fallen-arms")),
    "lizardman": ("mud", "totem", 1.3, (
        "stilt-hut", "fish-rack", "eggs", "reeds", "stilt-hut", "skull")),
    "gnoll": ("dirt", "campfire", 1.7, (
        "stakes", "hanging-meat", "bones", "cage", "stakes", "tent")),
    "frozen_dead": ("snow", "ice-block", 1.4, (
        "fallen-arms", "ice-block", "bones", "skull", "ice-block",
        "stone-figure")),
    "yeti": ("snow", "nest", 1.6, (
        "bones", "paw-prints", "ribs", "paw-prints", "ice-block",
        "skull")),
}
SPAN = 7
SIZES = {"tent": 2.0, "stilt-hut": 1.8, "cage": 1.5}     # else 1.2


def _camp(signs: _Signs) -> Plot:
    ground, middle, size, about = signs

    def put(surface: Level, r: Rect, rng: random.Random) -> None:
        surface.patches.append(
            GroundPatch(ground, squares(r) - set(corners(r))))
        cx, cy = r.x + r.width // 2, r.y + r.height // 2
        surface.decor.append(Decor(middle, cx, cy, size=size))
        start = rng.uniform(0, math.tau)
        for n, thing in enumerate(about):
            a = start + math.tau * n / len(about)
            surface.decor.append(Decor(
                thing, cx + round(2.6 * math.cos(a)),
                cy + round(2.6 * math.sin(a)), size=SIZES.get(thing, 1.2),
                turn=rng.uniform(-15, 15)))

    return put, (SPAN, SPAN)


def signs_of(faction: str | None) -> tuple[Plot, ...]:
    """The plot of those who hold a place, if they leave any trace."""
    signs = SIGNS.get(faction or "")
    return (_camp(signs),) if signs else ()
