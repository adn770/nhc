"""What only happens at night: the stars, and the lights of the bogs."""

from types import SimpleNamespace

import pytest

from nhc.core import night_ticks
from nhc.core.ecs import World
from nhc.core.night_ticks import SHY, WAY, tick_night
from nhc.dungeon.model import Decor, Level, Terrain, Tile
from nhc.entities.components import Health, Player, Position, StatusEffect
from nhc.entities.registry import EntityRegistry
from nhc.hexcrawl.model import Biome, TimeOfDay
from nhc.hexcrawl.weather import Sky, Weather
from nhc.i18n import init as i18n_init, t
from nhc.utils.rng import set_seed
from nhc.utils.spatial import chebyshev


@pytest.fixture(autouse=True)
def _ready():
    EntityRegistry.discover_all()
    i18n_init("ca")
    set_seed(3)


def _night(biome=Biome.SWAMP, weather=Weather.CLEAR, hour=TimeOfDay.NIGHT,
           hp=10):
    level = Level.create_empty("bog", "Bog", 0, 40, 30)
    for y in range(30):
        for x in range(40):
            level.set_tile(x, y, Tile(terrain=Terrain.GRASS))
    world = World()
    me = world.create_entity({
        "Player": Player(), "Position": Position(20, 15, "bog"),
        "Health": Health(hp, 10)})
    game = SimpleNamespace(
        world=world, level=level, player_id=me, said=[],
        hex_world=SimpleNamespace(day=1),
        sky=lambda: Sky(weather, hour, biome))
    game.renderer = SimpleNamespace(add_message=game.said.append)
    game.pos = world.get_component(me, "Position")
    game.at = lambda: (game.pos.x, game.pos.y)
    return game


def _till(game, key: str, turns: int = 900) -> None:
    for _ in range(turns):
        tick_night(game)
        if game.said and game.said[-1] == t(key):
            return
    raise AssertionError(key)


def _follow(game) -> str:
    """Go after the light to the end; what is said then."""
    told = len(game.said)
    for _ in range(80):
        x, y = game.wisp.way[0]
        game.pos.x += (x > game.pos.x) - (x < game.pos.x)
        game.pos.y += (y > game.pos.y) - (y < game.pos.y)
        tick_night(game)
        if game.wisp is None:
            return next(s for s in game.said[told:]
                        if s in (t("sky.wisp_mire"), t("sky.wisp_hoard")))
    raise AssertionError("it leads nowhere")


def test_who_stands_still_makes_a_wish():
    game = _night(Biome.HILLS)
    _till(game, "sky.star_falls")
    tick_night(game)
    assert game.said[-1] == t("sky.wish_blessed")
    assert game.world.get_component(
        game.player_id, "StatusEffect").blessed == night_ticks.WISH_TURNS


def test_the_wish_of_who_is_hurt_is_to_be_well():
    game = _night(Biome.HILLS, hp=2)
    _till(game, "sky.star_falls")
    tick_night(game)
    assert game.said[-1] == t("sky.wish_healed")
    assert game.world.get_component(game.player_id, "Health").current == 10


def test_who_walks_on_makes_none():
    game = _night(Biome.HILLS)
    _till(game, "sky.star_falls")
    game.pos.x += 1
    tick_night(game)
    assert game.said[-1] == t("sky.star_falls")


@pytest.mark.parametrize("sky", (
    dict(hour=TimeOfDay.EVENING), dict(weather=Weather.STORM),
    dict(biome=Biome.SANDLANDS, weather=Weather.DUST)))
def test_nothing_shines_by_day_or_behind_the_clouds(sky):
    game = _night(**sky)
    for _ in range(600):
        tick_night(game)
    assert game.said == [] and getattr(game, "wisp", None) is None


def test_the_light_keeps_ahead_and_leads_to_one_end_or_the_other():
    ends = set()
    for seed in range(14):
        set_seed(seed)
        game = _night()
        _till(game, "sky.wisp_comes")
        assert SHY < chebyshev(*game.wisp.at, *game.at()) <= SHY + 2
        assert 1 < len(game.wisp.way) <= WAY[-1]
        ends.add(_follow(game))
        if ends and game.said[-1] == t("sky.wisp_mire"):
            assert game.world.get_component(
                game.player_id, "StatusEffect").webbed > 0
    assert ends == {t("sky.wisp_mire"), t("sky.wisp_hoard")}


def test_what_the_light_leads_to_is_worth_the_walk():
    game = _night()
    _till(game, "sky.wisp_comes")
    game.wisp.ill = False
    assert _follow(game) == t("sky.wisp_hoard")
    assert any((p.x, p.y) == game.at() for _, _, p in game.world.query(
        "RegistryId", "Position"))


def test_it_does_not_wait_for_ever_nor_come_twice_in_a_night():
    game = _night()
    _till(game, "sky.wisp_comes")
    _till(game, "sky.wisp_goes")
    told = game.said.count(t("sky.wisp_comes"))
    for _ in range(300):
        tick_night(game)
    assert game.said.count(t("sky.wisp_comes")) == told == 1
    game.hex_world.day = 2
    _till(game, "sky.wisp_comes")


def test_the_light_goes_round_what_cannot_be_crossed():
    game = _night()
    for y in range(30):
        if y != 2:
            game.level.tile_at(24, y).terrain = Terrain.WALL
    ways = night_ticks._ways(game.level, (20, 15))
    assert ways and all(
        game.level.tile_at(*s).walkable for way in ways.values()
        for s in way)


def test_the_fireflies_are_out_on_still_green_nights():
    assert Sky(Weather.CLEAR, TimeOfDay.NIGHT, Biome.FOREST).fireflies
    assert not Sky(Weather.RAIN, TimeOfDay.NIGHT, Biome.FOREST).fireflies
    assert not Sky(Weather.CLEAR, TimeOfDay.NIGHT, Biome.ICELANDS).fireflies
    assert not Sky(Weather.CLEAR, TimeOfDay.MIDDAY, Biome.FOREST).fireflies


def _visitors(game):
    return sorted(b.thing for _, b, at in game.world.query(
        "Beast", "Position") if at.level_id == game.level.id)


def test_bats_and_owls_come_at_night_and_are_gone_by_day():
    seen = set()
    for seed in range(12):
        set_seed(seed)
        game = _night(Biome.FOREST)
        for x in range(5, 35, 5):
            game.level.tile_at(x, 9).feature = "tree"
        tick_night(game)
        came = _visitors(game)
        assert came.count("owl") <= 1 and came.count("pipistrelle") <= 4
        for _, _, at in game.world.query("Beast", "Position"):
            assert game.level.tile_at(at.x, at.y).walkable
            assert chebyshev(at.x, at.y, *game.at()) >= 3
        for _ in range(20):
            tick_night(game)
        assert _visitors(game) == came, "they come once a night"
        seen |= set(came)
        game.sky = lambda: Sky(Weather.CLEAR, TimeOfDay.MORNING, Biome.FOREST)
        tick_night(game)
        assert not _visitors(game)
    assert seen == {"owl", "pipistrelle"}


@pytest.mark.parametrize("biome, weather", [
    (Biome.ICELANDS, Weather.CLEAR), (Biome.FOREST, Weather.STORM)])
def test_nobody_comes_out_on_such_a_night(biome, weather):
    for seed in range(8):
        set_seed(seed)
        game = _night(biome, weather)
        tick_night(game)
        assert not _visitors(game)


def test_bats_go_about_the_lamps():
    for seed in range(8):
        set_seed(seed)
        game = _night(Biome.HILLS)
        game.level.decor = [Decor("street-lamp", 28, 15)]
        tick_night(game)
        for _, beast, at in game.world.query("Beast", "Position"):
            assert chebyshev(at.x, at.y, 28, 15) <= 3
