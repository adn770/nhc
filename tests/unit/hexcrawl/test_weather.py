"""The weather: the same whenever it is asked for, and felt out of doors."""

import re
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from nhc.core.game import FOV_RADIUS_SURFACE, Game, sight_radius
from nhc.dungeon.model import Level, Terrain, Tile
from nhc.hexcrawl.coords import HexCoord
from nhc.hexcrawl.mode import WorldType
from nhc.hexcrawl.model import Biome, HexCell, HexWorld, TimeOfDay
from nhc.hexcrawl.weather import NEAREST, Sky, Weather, sky_over, weather_at
from nhc.i18n import t

WEB = Path(__file__).resolve().parents[3] / "nhc" / "web"
JS = (WEB / "static/js/sky.js").read_text(encoding="utf-8")
CSS = (WEB / "static/css/nhc.css").read_text(encoding="utf-8")
HERE = HexCoord(0, 0)


def _year(biome, hours=tuple(TimeOfDay)):
    return Counter(weather_at(7, day, hour, biome)
                   for day in range(1, 366) for hour in hours)


@pytest.mark.parametrize("biome", Biome)
def test_every_country_has_weather_and_clear_days(biome):
    year = _year(biome)
    assert len(year) >= 3
    assert year[Weather.CLEAR] > sum(year.values()) * 0.35


def test_each_weather_is_somewhere_and_where_it_should_be():
    seen = {biome: _year(biome) for biome in Biome}
    assert {w for year in seen.values() for w in year} == set(Weather)
    assert not seen[Biome.SANDLANDS][Weather.SNOW]
    assert not seen[Biome.ICELANDS][Weather.RAIN]
    assert not seen[Biome.GREENLANDS][Weather.DUST]


def test_fog_comes_with_the_morning_and_goes_by_noon():
    assert (_year(Biome.MARSH, (TimeOfDay.MORNING,))[Weather.FOG]
            > 3 * _year(Biome.MARSH, (TimeOfDay.MIDDAY,))[Weather.FOG])


def test_the_weather_is_the_same_in_every_process():
    """Written down: a hash of strings would not give it twice."""
    days = [weather_at(3, day, TimeOfDay.MORNING, Biome.SWAMP)
            for day in range(1, 60)]
    assert days == [weather_at(3, day, TimeOfDay.MORNING, Biome.SWAMP)
                    for day in range(1, 60)]
    assert len(set(days)) >= 3


@pytest.mark.parametrize("weather", Weather)
def test_the_sky_shortens_the_sight_but_never_blinds(weather):
    day = Sky(weather, TimeOfDay.MIDDAY).sight(FOV_RADIUS_SURFACE)
    night = Sky(weather, TimeOfDay.NIGHT).sight(FOV_RADIUS_SURFACE)
    assert NEAREST <= night <= day <= FOV_RADIUS_SURFACE
    assert (day < FOV_RADIUS_SURFACE) == (weather is not Weather.CLEAR)
    assert night < FOV_RADIUS_SURFACE


def _game(weather, hour=TimeOfDay.MIDDAY):
    """Somebody at a place out of doors, on a day with that weather."""
    ground = Level.create_empty("place", "place", 0, 3, 3)
    for tile in ground.iter_tiles():
        tile.terrain = Terrain.FLOOR
    ground.metadata.prerevealed = True
    game = Game.__new__(Game)
    game.world_type = WorldType.HEXCRAWL
    game.hex_world = HexWorld(pack_id="test", seed=1, width=1, height=1)
    game.hex_world.cells[HERE] = HexCell(coord=HERE, biome=Biome.HILLS)
    game.hex_player_position = HERE
    game.hex_world.hour = 6 * [TimeOfDay.NIGHT, TimeOfDay.MORNING,
                               TimeOfDay.MIDDAY,
                               TimeOfDay.EVENING].index(hour)
    game.hex_world._sync_time_from_hour()
    game.hex_world.day = next(
        d for d in range(1, 999)
        if weather_at(1, d, hour, Biome.HILLS) is weather)
    game.level = ground
    game._active_site = SimpleNamespace(surface=ground)
    game.world = SimpleNamespace(time_of_day=None, query=lambda *a: [])
    game.told = []
    game.renderer = SimpleNamespace(add_message=game.told.append)
    return game


def test_one_sees_less_in_the_fog():
    fog = _game(Weather.FOG)
    clear = _game(Weather.CLEAR)
    assert (sight_radius(fog.level, None, fog.sky())
            < sight_radius(clear.level, None, clear.sky())
            == FOV_RADIUS_SURFACE)


def test_there_is_no_sky_under_a_roof_or_off_the_map():
    game = _game(Weather.RAIN)
    assert game.sky().weather is Weather.RAIN
    game.level = Level.create_empty("in", "in", 1, 3, 3)
    game.level.building_id = "house"
    assert game.sky() is None
    assert sky_over(game.hex_world, HexCoord(9, 9)) is None


def test_the_weather_is_told_once():
    game = _game(Weather.RAIN)
    game._advance_site_clock()
    game._advance_site_clock()
    assert game.told == [t("sky.comes.rain")]


def test_a_clear_sky_is_not_worth_a_word():
    game = _game(Weather.CLEAR)
    game._advance_site_clock()
    assert game.told == []


def test_nightfall_is_told_where_nobody_calls_the_hours():
    game = _game(Weather.CLEAR, TimeOfDay.EVENING)
    game.hex_world.hour, game.hex_world.minute = 23, 59
    game._advance_site_clock()
    assert t("sky.falls.night") in game.told


def test_the_page_draws_every_weather_and_hour():
    html = (WEB / "templates/index.html").read_text(encoding="utf-8")
    assert html.index("fog_texture.js") < html.index("js/sky.js") \
        < html.index("js/nhc.js")
    assert 'id="sky-layer"' in html and 'id="sky-night"' in html
    for weather in Weather:
        if weather is not Weather.CLEAR:
            assert re.search(rf"\n    {weather.value}\(sky, ctx", JS), weather
            assert f"#sky-sheet.sky-{weather.value} " in CSS, weather
    for hour in TimeOfDay:
        if hour in (TimeOfDay.MORNING, TimeOfDay.EVENING):
            assert f"#sky-dark.hour-{hour.name.lower()} " in CSS, hour


def test_the_sky_can_be_still():
    assert "prefers-reduced-motion" in CSS
