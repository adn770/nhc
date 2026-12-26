"""Walls about a site: they are in the way, unless one has a hook and
the nerve to climb them, or a ladder, which needs no nerve. Where a
canal goes through there is a grille, and a way under it for good lungs."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from nhc.core.actions._base import Action, HoldAction
from nhc.core.actions._movement import BumpAction
from nhc.core.events import Event, MessageEvent
from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.model import Terrain
from nhc.i18n import t
from nhc.rules.combat import apply_damage
from nhc.utils.rng import d20, roll_dice

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.dungeon.model import Level

HOOKS = frozenset({"grappling_hook", "rope_ladder"})
HOLD = 9                # to be reached with a die and one's dexterity
FALL = "1d6"
BREATH = 11             # the same, with one's constitution
MOUTHFUL = "1d4"
# Where what is in the way is a hedge: too thick, and nothing to hook.
HEDGED = frozenset({"mansion", "mage_residence"})


def walled_off(level: "Level", a: tuple[int, int],
               b: tuple[int, int]) -> bool:
    """Whether a wall about a site is between two squares that touch."""
    return bool(level.walls) and edge_blocks_movement(level, a, b)


class ClimbWallAction(Action):
    """Up one side of a wall and down the other, or back down."""

    def __init__(self, actor: int, to: tuple[int, int],
                 ladder: bool = False) -> None:
        super().__init__(actor)
        self.to = to
        self.ladder = ladder

    async def validate(self, world: "World", level: "Level") -> bool:
        return True

    async def execute(self, world: "World", level: "Level") -> list[Event]:
        stats = world.get_component(self.actor, "Stats")
        if self.ladder or d20() + getattr(stats, "dexterity", 0) >= HOLD:
            pos = world.get_component(self.actor, "Position")
            pos.x, pos.y = self.to
            return [MessageEvent(text=t(
                "wall.by_ladder" if self.ladder else "wall.over"))]
        health = world.get_component(self.actor, "Health")
        hurt = 0
        if health is not None:
            # It hurts, but nobody dies of it.
            hurt = min(roll_dice(FALL), max(0, health.current - 1))
            apply_damage(health, hurt)
        return [MessageEvent(text=t("wall.fell", damage=hurt))]


class DiveAction(Action):
    """Under the grille that a canal goes through."""

    def __init__(self, actor: int, to: tuple[int, int]) -> None:
        super().__init__(actor)
        self.to = to

    async def validate(self, world: "World", level: "Level") -> bool:
        return True

    async def execute(self, world: "World", level: "Level") -> list[Event]:
        stats = world.get_component(self.actor, "Stats")
        status = world.get_component(self.actor, "StatusEffect")
        gills = status is not None and status.water_breathing > 0
        if gills or d20() + getattr(stats, "constitution", 0) >= BREATH:
            pos = world.get_component(self.actor, "Position")
            pos.x, pos.y = self.to
            return [MessageEvent(text=t("wall.dived"))]
        health = world.get_component(self.actor, "Health")
        hurt = 0
        if health is not None:
            # A mouthful of the canal, and nobody dies of that either.
            hurt = min(roll_dice(MOUTHFUL), max(0, health.current - 1))
            apply_damage(health, hurt)
        return [MessageEvent(text=t("wall.choked", damage=hurt))]


def at_the_wall(
    world: "World", level: "Level | None", action: Action,
    prompt_fn: Callable | None,
) -> Action:
    """``action``, unless it is the player walking into a wall. On the
    map of the land there is no level."""
    if (level is None or not level.walls or not isinstance(action, BumpAction)
            or not world.has_component(action.actor, "Player")):
        return action
    pos = world.get_component(action.actor, "Position")
    if pos is None or not (action.dx or action.dy):
        return action
    there = (pos.x + action.dx, pos.y + action.dy)
    if not walled_off(level, (pos.x, pos.y), there):
        return action
    pack = world.get_component(action.actor, "Inventory")
    carried = {
        known.item_id for item in (pack.slots if pack else ())
        if (known := world.get_component(item, "RegistryId")) is not None}
    ladder = "ladder" in carried
    if level.metadata.theme in HEDGED and not ladder:
        return HoldAction(action.actor, t("wall.hedge"))
    hooked = ladder or not HOOKS.isdisjoint(carried)
    grille = all(
        (tile := level.tile_at(*at)) is not None
        and tile.terrain is Terrain.WATER for at in ((pos.x, pos.y), there))
    if not (hooked or grille) or action.dx and action.dy:
        return HoldAction(action.actor, t("wall.in_the_way"))
    tile = level.tile_at(*there)
    if tile is None or not tile.walkable or any(
            (at.x, at.y, at.level_id) == (*there, pos.level_id)
            for _, _, at in world.query("BlocksMovement", "Position")):
        return HoldAction(action.actor, t("wall.no_landing"))
    if prompt_fn is None:
        return HoldAction(action.actor, t("wall.in_the_way"))
    options = [("back", t("wall.leave_it"))]
    if grille:
        options.append(("dive", t("wall.dive")))
    if hooked:
        options.append(
            ("climb", t("wall.set_ladder" if ladder else "wall.climb")))
    choice = prompt_fn(t("wall.grille" if grille else "wall.title"), options)
    if choice == "dive" and grille:
        return DiveAction(action.actor, there)
    if choice == "climb" and hooked:
        return ClimbWallAction(action.actor, there, ladder)
    return HoldAction(action.actor)
