"""Furniture in play: it stands in the way, and can be used."""

from __future__ import annotations

import asyncio
import random

import pytest

from nhc.core.actions import BumpAction, SearchAction
from nhc.core.actions._furniture import FINDS
from nhc.core.actions._interaction import describe_tile
from nhc.core.ecs import World
from nhc.core.events import FurnitureUsed, MessageEvent
from nhc.core.game import Game
from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.generator import GenerationParams
from nhc.dungeon.model import (
    Decor, EntityPlacement, Level, Rect, Room, Terrain, Tile,
)
from nhc.dungeon.pipeline import generate_level
from nhc.dungeon.settle import furniture_at, settle
from nhc.entities.components import (
    BlocksMovement, Description, Health, Player, Position,
)
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init as i18n_init
from nhc.rendering.things import THINGS
from nhc.sites._site import SITE_KINDS, assemble_site
from nhc.utils.rng import set_seed


@pytest.fixture(autouse=True)
def _ready():
    i18n_init("en")
    EntityRegistry.discover_all()
    set_seed(3)


def _room(w: int = 7, h: int = 7) -> Level:
    level = Level.create_empty("t", "t", 1, w + 2, h + 2)
    for x in range(1, w + 1):
        for y in range(1, h + 1):
            level.set_tile(x, y, Tile(Terrain.FLOOR))
    level.rooms = [Room(id="1", rect=Rect(1, 1, w, h))]
    return level


def _seen(level: Level) -> Level:
    for tile in level.iter_tiles():
        tile.visible = True
    return level


def _play(level: Level, x: int, y: int, **health):
    settle(level)
    world = World()
    hero = world.create_entity({
        "Player": Player(), "Position": Position(x, y, level.id),
        "Description": Description(name="hero"),
        "BlocksMovement": BlocksMovement(),
        "Health": Health(**(health or {"current": 5, "maximum": 8}))})
    return world, hero


def _bump(world, level, hero, dx, dy):
    events = asyncio.run(BumpAction(hero, dx, dy).execute(world, level))
    return events, [e.text for e in events if isinstance(e, MessageEvent)]


def _patches(level: Level) -> dict[tuple[int, int], int]:
    """Which connected part of the level each walkable square is in."""
    part: dict[tuple[int, int], int] = {}
    for x, y, tile in level.iter_world():
        if not tile.walkable or (x, y) in part:
            continue
        number = len(set(part.values()))
        part[x, y] = number
        todo = [(x, y)]
        while todo:
            at = todo.pop()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                near = (at[0] + dx, at[1] + dy)
                there = level.tile_at(*near)
                if there is None or not there.walkable or near in part:
                    continue
                door = any("door" in (t.feature or "")
                           for t in (there, level.tile_at(*at)))
                if (level.interior_edges and not door
                        and edge_blocks_movement(level, at, near)):
                    continue
                part[near] = number
                todo.append(near)
    return part


def _nobody_is_cut_off(level: Level) -> int:
    level.settled = False
    for tile in level.iter_tiles():
        tile.blocked = False
    before = _patches(level)
    settle(level)
    after = _patches(level)
    joined: dict[int, set[int]] = {}
    for square, part in after.items():
        joined.setdefault(before[square], set()).add(part)
    assert all(len(parts) == 1 for parts in joined.values()), level.id
    return sum(t.blocked for t in level.iter_tiles())


def test_solid_things_block_and_the_rest_do_not():
    level = _room()
    level.decor = [Decor("table", 3, 3, long=2, dx=0.5), Decor("rug", 5, 5),
                   Decor("stool", 2, 5)]
    settle(level)
    blocked = {(x, y) for x, y, t in level.iter_world() if t.blocked}
    assert blocked == {(3, 3), (4, 3)}
    assert not level.tile_at(3, 3).walkable


def test_nothing_closes_a_passage_or_stands_on_anybody():
    level = _room(7, 1)
    level.decor = [Decor("table", 4, 1)]
    settle(level)
    assert level.tile_at(4, 1).walkable, "it would cut the corridor"
    level = _room()
    level.entities = [EntityPlacement("creature", "goblin", 3, 3)]
    level.decor = [Decor("table", 3, 3), Decor("crate", 1, 1)]
    level.tile_at(5, 5).feature = "stairs_down"
    level.decor.append(Decor("crate", 5, 5))
    settle(level)
    assert level.tile_at(3, 3).walkable and level.tile_at(5, 5).walkable
    assert level.tile_at(1, 1).blocked


def test_a_row_of_things_leaves_a_way_round():
    level = _room(5, 5)
    level.decor = [Decor("bars", x, 3) for x in range(1, 6)]
    assert _nobody_is_cut_off(level) == 4


@pytest.mark.parametrize("kind", SITE_KINDS)
def test_no_site_is_cut_in_two(kind):
    blocked = 0
    for seed in range(4):
        site = assemble_site(kind, f"b{seed}", random.Random(seed))
        for level in [site.surface] + [
                f for b in site.buildings for f in b.floors]:
            blocked += _nobody_is_cut_off(level)
    assert blocked >= 4


def test_no_dungeon_is_cut_in_two():
    for seed in range(8):
        _nobody_is_cut_off(generate_level(GenerationParams(
            width=90, height=45, depth=4, seed=seed, theme="dungeon")))


def test_what_is_in_the_way_says_its_name():
    level = _room()
    level.decor = [Decor("fence", 3, 3, used=True)]
    world, hero = _play(level, 2, 3)
    _, said = _bump(world, level, hero, 1, 0)
    assert said == ["In the way: fence."]
    assert world.get_component(hero, "Position").x == 2
    i18n_init("ca")
    assert "tanca" in _bump(world, level, hero, 1, 0)[1][0]


def test_a_search_is_done_once(monkeypatch):
    monkeypatch.setitem(FINDS, "books", [("blank_book", 1.0)])
    level = _room()
    level.decor = [Decor("bookshelf", 3, 3)]
    world, hero = _play(level, 2, 3)
    events, said = _bump(world, level, hero, 1, 0)
    assert said[0].startswith("Bookshelf: you find")
    assert any(isinstance(e, FurnitureUsed) for e in events)
    books = [p for _, d, p in world.query("Description", "Position")
             if "book" in d.name.lower()]
    assert [(p.x, p.y) for p in books] == [(2, 3)], "at one's feet"
    assert "In the way" in _bump(world, level, hero, 1, 0)[1][0]


def test_an_empty_drawer_says_so(monkeypatch):
    monkeypatch.setitem(FINDS, "clothes", [])
    level = _room()
    level.decor = [Decor("wardrobe", 3, 3)]
    world, hero = _play(level, 2, 3)
    assert "Nothing of use" in _bump(world, level, hero, 1, 0)[1][0]


def test_what_one_cannot_bump_into_is_reached_by_searching():
    """(``test_nature.py`` has the rest.)"""
    level = _room()
    level.decor = [Decor("sack", 3, 3, holds=(("rope", ""),))]
    world, hero = _play(level, 2, 3)
    events = asyncio.run(SearchAction(hero).execute(world, level))
    assert any("rope" in e.text for e in events
               if isinstance(e, MessageEvent))


def test_a_well_is_drunk_from_once():
    level = _room()
    level.decor = [Decor("well", 3, 3)]
    world, hero = _play(level, 2, 3, current=2, maximum=8)
    for _ in range(4):
        _bump(world, level, hero, 1, 0)
    assert world.get_component(hero, "Health").current == 3


def test_what_an_author_put_there_is_found():
    level = _room()
    level.decor = [Decor("table", 3, 3, look="A letter, half burnt.",
                         holds=(("potion_healing", ""), ("gold", "60d1")))]
    world, hero = _play(level, 2, 3)
    _, said = _bump(world, level, hero, 1, 0)
    assert said[0] == "A letter, half burnt."
    assert "60" in said[1] and "," in said[1]


def test_things_dropped_on_furniture_can_be_reached():
    level = _room()
    level.decor = [Decor("table", 3, 3)]
    world, hero = _play(level, 2, 3)
    parts = EntityRegistry.get_item("dagger")
    parts["Position"] = Position(3, 3, level.id)
    dagger = world.create_entity(parts)
    _, said = _bump(world, level, hero, 1, 0)
    assert "you find" in said[0]
    assert world.get_component(dagger, "Position").x == 2


def test_a_wall_between_keeps_hands_off():
    level = _room()
    level.interior_edges = {(3, y, "west") for y in range(1, 8)}
    level.decor = [Decor("bookshelf", 3, 3)]
    world, hero = _play(level, 2, 3)
    assert _bump(world, level, hero, 1, 0)[1] == []


def test_farlook_names_the_furniture_but_not_the_secrets():
    level = _seen(_room())
    level.decor = [Decor("rug", 3, 3), Decor("table", 3, 3),
                   Decor("lever", 5, 5, secret=True)]
    world, hero = _play(level, 1, 1)
    assert "table" in describe_tile(world, level, hero, 3, 3)
    assert "lever" not in describe_tile(world, level, hero, 5, 5)
    assert furniture_at(level, 3, 3).thing == "table"


def test_a_level_settles_when_it_comes_into_play():
    game = object.__new__(Game)
    level = _room()
    level.decor = [Decor("table", 3, 3)]
    game.level = level
    assert game.level is level and level.tile_at(3, 3).blocked
    game.level = None
    assert game.level is None


def test_searched_furniture_stays_searched_in_a_site_built_again():
    game = object.__new__(Game)
    level = _room()
    level.decor = [Decor("bookshelf", 3, 3), Decor("bookshelf", 5, 3)]
    game._apply_site_mutations_to_level(level, {"searched": [[3, 3]]})
    assert [d.used for d in level.decor] == [True, False]


def test_whatever_is_in_the_way_is_good_for_something():
    assert not [k for k, thing in THINGS.items()
                if thing.solid and not thing.use]
