"""What the weather does to whoever is out in it."""

from types import SimpleNamespace

import pytest

from nhc.ai import fauna
from nhc.core import sky_ticks
from nhc.core.actions._nature import fish
from nhc.core.ecs import World
from nhc.core.sky_ticks import tick_sky
from nhc.dungeon.model import Decor, Level, Terrain, Tile
from nhc.entities.beasts import parts_of
from nhc.entities.components import (
    AI, Description, Equipment, Health, Inventory, Player, Position, Stats,
    StatusEffect,
)
from nhc.entities.registry import EntityRegistry
from nhc.hexcrawl.model import TimeOfDay
from nhc.hexcrawl.weather import Sky, Weather
from nhc.i18n import init as i18n_init, t
from nhc.rendering.things import worn
from nhc.utils.rng import set_seed
from nhc.utils.spatial import chebyshev

SIDE = 16


@pytest.fixture(autouse=True)
def _ready():
    EntityRegistry.discover_all()
    i18n_init("ca")
    set_seed(5)


def _out(weather: Weather | None, trees=(), hero=(8, 8)) -> SimpleNamespace:
    """A game with somebody in a field, under that weather."""
    level = Level.create_empty("field", "Field", 0, SIDE, SIDE)
    for y in range(SIDE):
        for x in range(SIDE):
            level.set_tile(x, y, Tile(
                terrain=Terrain.GRASS, visible=True, explored=True,
                feature="tree" if (x, y) in trees else None))
    world = World()
    me = world.create_entity({
        "Player": Player(), "Position": Position(*hero, "field"),
        "Stats": Stats(), "Health": Health(40, 40),
        "Equipment": Equipment(), "Inventory": Inventory(),
        "Description": Description(name="Jo")})
    game = SimpleNamespace(
        world=world, level=level, player_id=me, turn=0, killed_by="",
        said=[], effects=[], drawn=0,
        sky=lambda: weather and Sky(weather, TimeOfDay.MIDDAY))
    game.renderer = SimpleNamespace(add_message=game.said.append)
    game._on_visual_effect = lambda e: game.effects.append(e.effect)
    game._redraw_if_worn = lambda: setattr(game, "drawn", game.drawn + 1)
    game.health = world.get_component(me, "Health")
    return game


def _run(game, turns: int) -> None:
    for _ in range(turns):
        game.turn += 1
        tick_sky(game)


def _till_it_sparks(game) -> None:
    for _ in range(500):
        _run(game, 1)
        if getattr(game, "drawn_bolt", None):
            return
    raise AssertionError("no tree drew the lightning")


def test_a_tree_tells_of_the_bolt_a_turn_before():
    game = _out(Weather.STORM, trees=[(9, 8)])
    _till_it_sparks(game)
    assert game.said[-1] == t("sky.hair_rises")
    assert game.effects == ["spark"] and game.health.current == 40
    _run(game, 1)
    assert "lightning" in game.effects
    assert game.health.current < 40
    assert game.level.tile_at(9, 8).feature is None
    assert [d.thing for d in game.level.decor] == ["blasted-tree"]
    assert worn(game.level) == 1 and game.drawn == 1


def test_one_who_steps_away_is_not_struck():
    game = _out(Weather.STORM, trees=[(9, 8)])
    _till_it_sparks(game)
    game.world.get_component(game.player_id, "Position").x = 6
    _run(game, 1)
    assert "lightning" in game.effects and game.health.current == 40


def test_the_bolt_strikes_whoever_stays_beside_the_tree():
    game = _out(Weather.STORM, trees=[(12, 8)])
    foe = game.world.create_entity({
        "Position": Position(13, 8, "field"), "Health": Health(1, 1),
        "AI": AI(), "Description": Description(name="Goblin")})
    _till_it_sparks(game)
    assert game.said[-1] == t("sky.tree_crackles")
    _run(game, 1)
    assert game.world.get_component(foe, "Health") is None
    assert game.health.current == 40


def test_the_bolt_can_kill_the_hero_and_says_so():
    game = _out(Weather.STORM, trees=[(9, 8)])
    game.health.current = 1
    _till_it_sparks(game)
    _run(game, 1)
    assert game.health.current == 0 and game.killed_by == t("sky.bolt")


def test_where_there_is_no_tree_it_only_thunders():
    game = _out(Weather.STORM)
    _run(game, 200)
    assert set(game.said) == {t("sky.thunder")}
    assert game.health.current == 40


def test_the_cold_of_a_blizzard_bites_but_never_kills():
    game = _out(Weather.BLIZZARD)
    _run(game, 5 * sky_ticks.COLD)
    assert game.health.current == 35
    _run(game, 60 * sky_ticks.COLD)
    assert game.health.current == 1


@pytest.mark.parametrize("fire", ("decor", "tile", "ward"))
def test_a_fire_or_a_charm_keeps_the_cold_away(fire):
    game = _out(Weather.BLIZZARD)
    if fire == "decor":
        game.level.decor.append(Decor("campfire", 9, 9))
    elif fire == "tile":
        game.level.tile_at(7, 7).feature = "campfire"
    else:
        game.world.add_component(
            game.player_id, "StatusEffect", StatusEffect(resist_cold=99))
    _run(game, 5 * sky_ticks.COLD)
    assert game.health.current == 40


def test_the_sand_blinds_who_has_no_helmet():
    game = _out(Weather.DUST)
    _run(game, 100)
    status = game.world.get_component(game.player_id, "StatusEffect")
    assert status.blinded == 3
    covered = _out(Weather.DUST)
    covered.world.get_component(
        covered.player_id, "Equipment").helmet = 99
    _run(covered, 100)
    assert covered.said == []


@pytest.mark.parametrize("weather", (None, Weather.CLEAR, Weather.FOG))
def test_other_skies_do_no_harm(weather):
    game = _out(weather, trees=[(9, 8)])
    _run(game, 100)
    assert game.said == [] and game.health.current == 40
    assert game.world.weather == (weather.value if weather else "")


def test_the_sheep_go_under_a_tree_when_it_rains():
    game = _out(Weather.RAIN, trees=[(4, 4)], hero=(14, 14))
    at = Position(8, 7, "field")
    game.world.create_entity({**parts_of("sheep", at=(8, 7)), "Position": at})
    _run(game, 1)
    beside = 0
    for _ in range(60):
        fauna.stir(game.world, game.level, game.player_id)
        beside += chebyshev(at.x, at.y, 4, 4) <= 1
    assert beside > 40


def test_the_fish_bite_better_in_the_rain():
    def caught(weather: str) -> int:
        n = 0
        for _ in range(200):
            game = _out(None)
            game.world.weather = weather
            game.level.tile_at(9, 8).terrain = Terrain.WATER
            rod = game.world.create_entity(
                EntityRegistry.get_item("fishing_rod"))
            game.world.get_component(
                game.player_id, "Inventory").slots.append(rod)
            events = fish(game.world, game.level, game.player_id)
            n += len(events) == 2
        return n
    assert caught("rain") > caught("") + 15 > 15
