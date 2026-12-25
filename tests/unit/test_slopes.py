"""High ground helps in a fight, and a crag has to be climbed."""

from __future__ import annotations

import asyncio

import pytest

from nhc.core.actions import MoveAction, _slopes
from nhc.core.actions._shove import over_the_edge
from nhc.core.actions._slopes import cliffs, from_above, height
from nhc.core.ecs import World
from nhc.dungeon.model import GroundPatch, Level, Terrain, Tile
from nhc.entities.components import (
    Description, Health, Inventory, Player, Position, RegistryId, Stats,
)
from nhc.i18n import init


@pytest.fixture(autouse=True)
def _english():
    init("en")


def scene(relief: str = "crag", *pack: str):
    """The hero on low ground at 2, 2; the high ground begins at 3."""
    level = Level.create_empty("d", "d", 0, 9, 5)
    for x in range(9):
        for y in range(5):
            level.set_tile(x, y, Tile(Terrain.GRASS))
    level.patches.append(GroundPatch(
        "grass", {(x, y) for x in range(3, 9) for y in range(5)},
        relief=relief))
    world = World()
    slots = [world.create_entity({"RegistryId": RegistryId(item_id=i)})
             for i in pack]
    hero = world.create_entity({
        "Position": Position(x=2, y=2, level_id="d"), "Player": Player(),
        "Stats": Stats(), "Health": Health(current=2, maximum=20),
        "Inventory": Inventory(slots=slots)})
    return world, level, hero


def step(world, level, hero, dx):
    events = asyncio.run(MoveAction(hero, dx, 0).execute(world, level))
    return world.get_component(hero, "Position").x, events


def foe(world, x, y=2):
    return world.create_entity({
        "Position": Position(x=x, y=y, level_id="d"), "Stats": Stats(),
        "Health": Health(current=30, maximum=30),
        "Description": Description(name="Orc")})


@pytest.mark.parametrize("luck, there", ((20, 3), (1, 2)))
def test_a_crag_is_climbed_with_luck(monkeypatch, luck, there):
    monkeypatch.setattr(_slopes, "d20", lambda: luck)
    world, level, hero = scene()
    x, events = step(world, level, hero, 1)
    assert x == there and events


def test_a_rope_never_slips(monkeypatch):
    monkeypatch.setattr(_slopes, "d20", lambda: 1)
    world, level, hero = scene("crag", "rope")
    assert step(world, level, hero, 1)[0] == 3
    assert step(world, level, hero, -1)[0] == 2
    assert world.get_component(hero, "Health").current == 2


def test_a_fall_hurts_but_does_not_kill(monkeypatch):
    monkeypatch.setattr(_slopes, "d20", lambda: 1)
    monkeypatch.setattr(_slopes, "roll_dice", lambda dice: 4)
    world, level, hero = scene()
    world.get_component(hero, "Position").x = 3
    assert step(world, level, hero, -1)[0] == 2
    assert world.get_component(hero, "Health").current == 1


def test_a_knoll_is_only_walked_up(monkeypatch):
    monkeypatch.setattr(_slopes, "d20", lambda: 1)
    world, level, hero = scene("knoll")
    assert step(world, level, hero, 1)[0] == 3


def test_who_is_higher_has_the_better_of_it():
    world, level, hero = scene("knoll")
    other = foe(world, 5)
    assert from_above(world, level, other, hero) == 1
    assert from_above(world, level, hero, other) == -1
    assert from_above(world, level, other, foe(world, 6)) == 0
    assert height(level, 5, 2) == 1 and cliffs(level, 5, 2) == 0
    level.patches[0].relief = "hollow"
    assert from_above(world, level, other, hero) == -1


@pytest.mark.parametrize("below, falls", ((False, True), (True, False)))
def test_a_blow_sends_a_foe_off_a_crag(monkeypatch, below, falls):
    from nhc.core.actions import _shove
    monkeypatch.setattr(_shove, "d20", lambda: 20)
    world, level, hero = scene()
    world.get_component(hero, "Position").x = 4
    orc = foe(world, 3)
    if below:
        foe(world, 2)
    events: list = []
    over_the_edge(world, level, hero, orc, events)
    assert (world.get_component(orc, "Position").x == 2) is falls
    assert (world.get_component(orc, "Health").current < 30) is falls
