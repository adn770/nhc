"""A wall is in the way of whoever has no hook to climb it."""

from __future__ import annotations

import asyncio

import pytest

from nhc.core.actions import BumpAction, HoldAction, MeleeAttackAction
from nhc.core.actions import _over_the_wall as wall
from nhc.core.ecs import World
from nhc.dungeon.model import Level, Terrain, Tile, edge_between
from nhc.entities.components import (
    BlocksMovement, Health, Inventory, Player, Position, RegistryId, Stats,
)
from nhc.i18n import init, t


def _scene(*pack: str):
    init("en")
    level = Level.create_empty("d", "d", 0, 6, 3)
    for x, y, _ in list(level.iter_world()):
        level.set_tile(x, y, Tile(Terrain.GRASS))
    level.walls = {edge_between((2, y), (3, y)) for y in range(3)}
    world = World()
    slots = [world.create_entity({"RegistryId": RegistryId(item_id=i)})
             for i in pack]
    hero = world.create_entity({
        "Position": Position(2, 1, "d"), "Player": Player(),
        "Stats": Stats(), "Health": Health(current=20, maximum=20),
        "Inventory": Inventory(slots=slots)})
    return world, level, hero


def _bump(scene, dx=1, answer="climb"):
    world, level, hero = scene
    return wall.at_the_wall(
        world, level, BumpAction(hero, dx, 0), lambda *_: answer)


def _said(action):
    return action.message_text


def test_it_is_in_the_way_and_nowhere_else():
    scene = _scene()
    assert _said(_bump(scene)) == t("wall.in_the_way")
    assert isinstance(_bump(scene, dx=-1), BumpAction)


@pytest.mark.parametrize("die, x, hurt", [(20, 3, False), (1, 2, True)])
def test_with_a_hook_one_may_get_over(monkeypatch, die, x, hurt):
    monkeypatch.setattr(wall, "d20", lambda: die)
    scene = world, level, hero = _scene("grappling_hook")
    asyncio.run(_bump(scene).execute(world, level))
    assert world.get_component(hero, "Position").x == x
    assert (world.get_component(hero, "Health").current < 20) is hurt
    assert isinstance(_bump(scene, dx=1 if x == 2 else -1, answer="back"),
                      HoldAction)


def test_there_must_be_room_on_the_other_side():
    scene = world, level, _ = _scene("grappling_hook")
    level.tile_at(3, 1).terrain = Terrain.WALL
    assert _said(_bump(scene)) == t("wall.no_landing")


def test_a_hedge_cannot_be_climbed():
    scene = _scene("grappling_hook")
    scene[1].metadata.theme = "mansion"
    assert _said(_bump(scene)) == t("wall.hedge")


def test_nobody_strikes_through_it():
    world, level, hero = _scene()
    foe = world.create_entity({
        "Position": Position(3, 1, "d"), "Stats": Stats(),
        "Health": Health(current=5, maximum=5),
        "BlocksMovement": BlocksMovement()})
    blow = MeleeAttackAction(hero, foe)
    assert not asyncio.run(blow.validate(world, level))
    level.walls = set()
    assert asyncio.run(blow.validate(world, level))


def test_there_are_no_walls_on_the_map_of_the_land():
    world, _, hero = _scene()
    step = BumpAction(hero, 1, 0)
    assert wall.at_the_wall(world, None, step, None) is step


@pytest.mark.parametrize("theme", ["dungeon", "mansion"])
def test_a_ladder_needs_no_luck_and_minds_no_hedge(monkeypatch, theme):
    monkeypatch.setattr(wall, "d20", lambda: 1)
    scene = world, level, hero = _scene("ladder")
    level.metadata.theme = theme
    asyncio.run(_bump(scene).execute(world, level))
    assert world.get_component(hero, "Position").x == 3
    assert world.get_component(hero, "Health").current == 20


@pytest.mark.parametrize("die, x, hurt", [(20, 3, False), (1, 2, True)])
def test_one_may_dive_under_a_grille(monkeypatch, die, x, hurt):
    monkeypatch.setattr(wall, "d20", lambda: die)
    scene = world, level, hero = _scene()
    for at in (2, 3):
        level.tile_at(at, 1).terrain = Terrain.WATER
    asyncio.run(_bump(scene, answer="dive").execute(world, level))
    assert world.get_component(hero, "Position").x == x
    assert (world.get_component(hero, "Health").current < 20) is hurt
    # Without a hook there is nothing to climb with.
    if x == 2:
        assert isinstance(_bump(scene, answer="climb"), HoldAction)
