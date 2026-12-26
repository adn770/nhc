"""At the edge of a chasm one can step back, climb down or jump."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from nhc.core.actions import BumpAction, HoldAction
from nhc.core.actions._brink import (
    LayPlankAction, LeapAction, at_the_brink,
)
from nhc.core.ecs import World
from nhc.core.events import CreatureDied, FurnitureUsed, LevelEntered
from nhc.core.game import Game
from nhc.dungeon.model import Level, Rect, Room, Terrain, Tile
from nhc.entities.components import (
    AI, Description, Health, Inventory, Player, Position, RegistryId, Stats,
)
from nhc.i18n import init
from nhc.rendering.things import worn
from nhc.utils.rng import set_seed


@pytest.fixture(autouse=True)
def _english():
    init("en")
    set_seed(4)


def scene(ahead: Terrain, *pack: str):
    level = Level.create_empty("d", "d", 2, 5, 3)
    for x in range(5):
        level.set_tile(x, 1, Tile(Terrain.FLOOR))
    level.set_tile(3, 1, Tile(ahead))
    world = World()
    slots = [world.create_entity({"RegistryId": RegistryId(item_id=i)})
             for i in pack]
    hero = world.create_entity({
        "Position": Position(x=2, y=1, level_id="d"), "Player": Player(),
        "Stats": Stats(), "Health": Health(current=20, maximum=20),
        "Inventory": Inventory(slots=slots)})
    return world, level, hero


def ask(answer, seen):
    def prompt(title, options):
        seen.append([key for key, _ in options])
        return answer
    return prompt


def run(action, world, level):
    return asyncio.run(action.execute(world, level))


def test_one_may_step_back():
    world, level, hero = scene(Terrain.CHASM)
    seen: list = []
    out = at_the_brink(world, level, BumpAction(hero, 1, 0),
                       ask("back", seen))
    assert isinstance(out, HoldAction)
    assert seen == [["back", "jump"]], "the safe answer is the first one"


def test_a_jump_hurts_and_goes_down():
    world, level, hero = scene(Terrain.CHASM)
    out = at_the_brink(world, level, BumpAction(hero, 1, 0), ask("jump", []))
    assert isinstance(out, LeapAction)
    events = run(out, world, level)
    (down,) = [e for e in events if isinstance(e, LevelEntered)]
    assert down.depth == 3 and down.fell
    assert world.get_component(hero, "Health").current < 20


@pytest.mark.parametrize("thing", ["rope", "rope_ladder", "chain"])
def test_with_a_rope_one_climbs_down_unhurt(thing):
    world, level, hero = scene(Terrain.CHASM, thing)
    seen: list = []
    out = at_the_brink(world, level, BumpAction(hero, 1, 0),
                       ask("climb", seen))
    assert seen == [["back", "climb", "jump"]]
    events = run(out, world, level)
    assert any(isinstance(e, LevelEntered) for e in events)
    assert world.get_component(hero, "Health").current == 20


def test_nobody_walks_into_lava():
    world, level, hero = scene(Terrain.LAVA)
    seen: list = []
    out = at_the_brink(world, level, BumpAction(hero, 1, 0),
                       ask("jump", seen))
    assert isinstance(out, HoldAction) and out.message_text and not seen


def test_elsewhere_a_step_is_a_step():
    world, level, hero = scene(Terrain.FLOOR)
    step = BumpAction(hero, 1, 0)
    assert at_the_brink(world, level, step, ask("jump", [])) is step
    world, level, hero = scene(Terrain.CHASM)
    step = BumpAction(hero, 1, 0)
    assert isinstance(at_the_brink(world, level, step, None), HoldAction)


def test_who_falls_does_not_land_behind_a_lock_or_in_a_vault():
    level = Level.create_empty("d", "d", 2, 12, 5)
    for x in (1, 2, 5, 6, 9, 10):
        level.set_tile(x, 2, Tile(Terrain.FLOOR))
    level.rooms = [Room("a", Rect(1, 2, 2, 1)),
                   Room("v", Rect(5, 2, 2, 1), tags=["vault"]),
                   Room("c", Rect(9, 2, 2, 1), tags=["special", "chamber"])]
    world = World()
    hero = world.create_entity({"Position": Position(x=0, y=0, level_id="")})
    game = SimpleNamespace(level=level, world=world, player_id=hero)
    for _ in range(30):
        assert Game._place_player_random_floor(game)
        assert world.get_component(hero, "Position").x in (1, 2)


@pytest.mark.parametrize("middle", [Terrain.WALL, Terrain.LAVA])
def test_with_no_stairs_one_still_stands_on_the_floor(middle):
    """The middle of a cave or of a round hall may be rock, or lava."""
    level = Level.create_empty("d", "d", 2, 9, 9)
    for x in range(1, 8):
        for y in range(1, 8):
            level.set_tile(x, y, Tile(
                middle if 2 <= x <= 6 and 2 <= y <= 6 else Terrain.FLOOR))
    level.rooms = [Room("a", Rect(1, 1, 7, 7), tags=["entry"])]
    world = World()
    hero = world.create_entity({"Position": Position(x=0, y=0, level_id="")})
    game = SimpleNamespace(level=level, world=world, player_id=hero)
    game._place_player_random_floor = (
        lambda: Game._place_player_random_floor(game))
    assert Game._place_player_in_entry_room(game)
    pos = world.get_component(hero, "Position")
    assert level.tile_at(pos.x, pos.y).walkable and pos.level_id == "d"


# ── Foes go over it too ──────────────────────────────────────


def fight(ahead, monkeypatch, luck, kind="goblin", hp=99):
    """The hero strikes a foe that has the edge behind it."""
    from nhc.core.actions import MeleeAttackAction, _combat, _shove

    monkeypatch.setattr(_shove, "d20", lambda: luck)
    monkeypatch.setattr(_combat, "resolve_melee_attack",
                        lambda *a, **k: (True, 1))
    world, level, hero = scene(ahead)
    world.get_component(hero, "Position").x = 1
    foe = world.create_entity({
        "Position": Position(x=2, y=1, level_id="d"), "Stats": Stats(),
        "Health": Health(current=hp, maximum=hp), "AI": AI(),
        "RegistryId": RegistryId(item_id=kind),
        "Description": Description(name=kind)})
    events = run(MeleeAttackAction(hero, foe), world, level)
    return world, foe, events


def test_a_blow_sends_a_foe_down_the_chasm_with_all_it_had(monkeypatch):
    world, foe, events = fight(Terrain.CHASM, monkeypatch, 19)
    (died,) = [e for e in events if isinstance(e, CreatureDied)]
    assert died.entity == foe and died.max_hp == 99
    assert world.get_component(foe, "Health") is None
    assert not [d for _, d in world.query("Description")
                if "goblin" in d.name], "no corpse is left"


def test_molten_rock_burns_a_foe(monkeypatch):
    world, foe, _ = fight(Terrain.LAVA, monkeypatch, 19)
    assert world.get_component(foe, "Health").current < 98
    _, _, events = fight(Terrain.LAVA, monkeypatch, 19, hp=4)
    assert any(isinstance(e, CreatureDied) for e in events)


@pytest.mark.parametrize("ahead, luck, kind", [
    (Terrain.CHASM, 3, "goblin"), (Terrain.CHASM, 19, "bat"),
    (Terrain.FLOOR, 19, "goblin")])
def test_a_foe_may_keep_its_feet(monkeypatch, ahead, luck, kind):
    world, foe, _ = fight(ahead, monkeypatch, luck, kind)
    assert world.get_component(foe, "Health").current == 98


def test_those_said_to_fly_exist():
    from nhc.core.actions._shove import AIRBORNE
    from nhc.entities.registry import EntityRegistry

    EntityRegistry.discover_all()
    for kind in AIRBORNE:
        assert EntityRegistry.get_creature(kind)


def _bump_with(answer, ahead=Terrain.CHASM, pack=("plank",), wide=1):
    world, level, hero = scene(ahead, *pack)
    if wide > 1:
        wider = Level.create_empty("d", "d", 2, 8, 3)
        for x in range(8):
            wider.set_tile(x, 1, Tile(
                ahead if 3 <= x < 3 + wide else Terrain.FLOOR))
        level = wider
    seen: list = []
    out = at_the_brink(world, level, BumpAction(hero, 1, 0),
                       ask(answer, seen))
    return world, level, hero, out, seen


@pytest.mark.parametrize("ahead", [Terrain.CHASM, Terrain.LAVA])
@pytest.mark.parametrize("wide", [1, 2])
def test_a_plank_makes_a_way_over(ahead, wide):
    world, level, hero, out, seen = _bump_with("lay", ahead, wide=wide)
    assert isinstance(out, LayPlankAction)
    assert ("jump" in seen[0]) is (ahead is Terrain.CHASM)
    before = worn(level)
    assert asyncio.run(out.validate(world, level))
    events = run(out, world, level)
    assert any(isinstance(e, FurnitureUsed) for e in events)
    assert all(level.tile_at(x, 1).walkable for x in range(3, 3 + wide))
    assert not world.get_component(hero, "Inventory").slots
    (board,) = level.decor
    assert board.long == wide
    assert board.x + board.dx == 3 + (wide - 1) / 2
    assert worn(level) != before, "the floor is drawn again"
    assert level.tile_at(3, 1).terrain is ahead, "the hole is still there"
    step = BumpAction(hero, 1, 0)
    assert at_the_brink(world, level, step, ask("jump", [])) is step


def test_a_plank_is_not_that_long():
    *_, seen = _bump_with("back", wide=3)
    assert seen == [["back", "jump"]]
    *_, out, seen = _bump_with("lay", Terrain.LAVA, wide=3)
    assert isinstance(out, HoldAction) and not seen


def test_a_plank_needs_something_to_lie_on():
    world, level, hero = scene(Terrain.CHASM, "plank")
    level.set_tile(4, 1, Tile(Terrain.WALL))
    seen: list = []
    at_the_brink(world, level, BumpAction(hero, 1, 0), ask("back", seen))
    assert seen == [["back", "jump"]]
