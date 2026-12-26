"""The lights of a place at night, and what one sees by them."""

import random
from types import SimpleNamespace

import pytest

from nhc.core.ecs import World
from nhc.core.game import FOV_RADIUS_SURFACE, Game
from nhc.dungeon.model import Decor, Level, Terrain, Tile
from nhc.entities.components import (
    AI, PatrolRoute, Position, StatusEffect,
)
from nhc.hexcrawl.model import Biome, TimeOfDay
from nhc.hexcrawl.weather import Sky, Weather
from nhc.rendering.things import THINGS
from nhc.sites._lights import (
    LAMPS, carried, glows_of, lamps_msg, lights_of, lit, sky_msg,
)
from nhc.sites._site import assemble_site


def _place(*decor, kind="wayside", doors=()):
    level = Level.create_empty("place", "Place", 0, 40, 9)
    for y in range(9):
        for x in range(40):
            level.set_tile(x, y, Tile(terrain=Terrain.GRASS))
    level.metadata.prerevealed = True
    level.decor = list(decor)
    return SimpleNamespace(
        kind=kind, surface=level, building_doors={d: ("b", 0, 0)
                                                  for d in doors})


def test_the_lamps_are_things_and_say_how_far_they_reach():
    assert set(LAMPS) <= set(THINGS)
    assert lights_of(_place(Decor("campfire", 5, 5), Decor("tent", 9, 5))) \
        == [(5, 5, LAMPS["campfire"])]


def test_a_fire_that_is_the_heart_of_a_place_shines_too():
    site = _place()
    site.surface.tile_at(4, 4).feature = "campfire"
    assert lights_of(site) == [(4, 4, LAMPS["campfire"])]


def test_a_torch_that_was_taken_gives_no_light():
    assert not lights_of(_place(Decor("torch", 5, 5, used=True)))
    # One warms up at a fire, and it goes on burning.
    assert lights_of(_place(Decor("campfire", 5, 5, used=True)))


def test_there_is_light_by_the_doors_where_somebody_lives():
    doors = [(x, 4) for x in range(1, 30)]
    home = lights_of(_place(kind="town", doors=doors))
    assert 0 < len(home) < len(doors)
    assert {(x, y) for x, y, _ in home} <= set(doors)
    assert not lights_of(_place(kind="ruin", doors=doors))


@pytest.mark.parametrize("kind", ("town", "farm", "keep"))
def test_places_have_lights_at_night(kind):
    seen = [lights_of(assemble_site(kind, f"s{n}", random.Random(n)))
            for n in range(6)]
    assert any(seen)


def test_a_light_is_round_and_reaches_that_far():
    ring = lit([(5, 5, 3)])
    assert {(5, 5), (8, 5), (5, 2)} <= ring
    assert (9, 5) not in ring and (8, 8) not in ring


def _seen(site, hour, status=None, weather=Weather.CLEAR):
    """The squares that somebody at the left end of a place sees."""
    game = Game.__new__(Game)
    game.world = World()
    parts = {"Position": Position(4, 4, "place")}
    if status is not None:
        parts["StatusEffect"] = status
    game.player_id = game.world.create_entity(parts)
    game.level, game._active_site = site.surface, site
    game.renderer = SimpleNamespace(edge_doors=False)
    game._seen_creatures = set()
    game.sky = lambda: Sky(weather, hour)
    game._update_fov()
    return {(x, y) for x, y, tile in game.level.iter_world()
            if tile.visible}


def test_one_sees_by_a_far_lamp_what_the_night_hides():
    far = 4 + FOV_RADIUS_SURFACE - 1
    dark = _seen(_place(), TimeOfDay.NIGHT)
    lamp = _seen(_place(Decor("lantern", far, 4)), TimeOfDay.NIGHT)
    day = _seen(_place(), TimeOfDay.MIDDAY)
    assert (far, 4) not in dark and (far, 4) in lamp
    # But not what is between, nor farther than by day.
    assert (far - 4, 4) not in lamp - dark
    assert dark < lamp < day


def test_the_fog_hides_the_lamps_and_the_blind_see_none():
    lamp = _place(Decor("lantern", 13, 4))
    assert (13, 4) not in _seen(lamp, TimeOfDay.NIGHT, weather=Weather.FOG)
    assert (13, 4) not in _seen(
        lamp, TimeOfDay.NIGHT, StatusEffect(blinded=3))


def test_the_windows_in_the_roofs_shine_but_light_nothing():
    site = assemble_site("town", "t1", random.Random(1), size_class="town")
    lamps, glows = lights_of(site), glows_of(site)
    assert glows[:len(lamps)] == lamps and len(glows) > len(lamps)


def test_a_town_has_lamps_in_its_streets_and_a_hamlet_has_none():
    def lamps(size):
        return [[(d.x, d.y) for d in assemble_site(
            "town", f"t{n}", random.Random(n), size_class=size
        ).surface.decor if d.thing == "street-lamp"] for n in range(5)]
    assert not any(lamps("hamlet"))
    towns = lamps("town") + lamps("city")
    assert all(towns)
    for town in towns:
        for i, (x, y) in enumerate(town):
            assert all(max(abs(x - a), abs(y - b)) >= 9
                       for a, b in town[:i])


def test_the_browser_is_told_of_the_lights_only_at_night():
    site = _place(Decor("campfire", 5, 5))
    assert "lights" not in sky_msg(Sky(Weather.RAIN, TimeOfDay.MIDDAY), site)
    wisp = SimpleNamespace(at=(3, 3))
    night = sky_msg(Sky(Weather.CLEAR, TimeOfDay.NIGHT, Biome.SWAMP), site,
                    wisp)
    assert night == {"weather": "clear", "hour": "night", "wisp": (3, 3),
                     "lights": [(5, 5, LAMPS["campfire"])],
                     "fireflies": True}


def _hall(*decor):
    """A long dark hall, with somebody at its left end."""
    level = Level.create_empty("hall", "Hall", 1, 40, 9)
    for y in range(9):
        for x in range(40):
            edge = x in (0, 39) or y in (0, 8)
            level.set_tile(x, y, Tile(
                terrain=Terrain.WALL if edge else Terrain.FLOOR))
    level.decor = list(decor)
    return level


def _seen_underground(level, status=None):
    game = Game.__new__(Game)
    game.world = World()
    parts = {"Position": Position(4, 4, "hall")}
    if status is not None:
        parts["StatusEffect"] = status
    game.player_id = game.world.create_entity(parts)
    game.level, game._active_site = level, None
    game.renderer = SimpleNamespace(edge_doors=False)
    game._seen_creatures = set()
    game.sky = lambda: None
    game._update_fov()
    return {(x, y) for x, y, tile in level.iter_world() if tile.visible}


def test_a_torch_shows_the_far_end_of_a_hall():
    dark = _seen_underground(_hall())
    lamp = _seen_underground(_hall(Decor("torch", 14, 1)))
    assert (14, 2) not in dark and (14, 2) in lamp
    assert (11, 6) not in lamp and dark < lamp


def test_a_torch_behind_a_wall_shows_nothing():
    level = _hall(Decor("torch", 14, 4))
    for y in range(9):
        level.tile_at(11, y).terrain = Terrain.WALL
    assert not any(x > 11 for x, _ in _seen_underground(level))


def test_the_blind_see_no_torch_and_one_too_far_is_not_seen():
    level = _hall(Decor("torch", 14, 1))
    assert (14, 2) not in _seen_underground(level, StatusEffect(blinded=2))
    assert (30, 4) not in _seen_underground(_hall(Decor("torch", 30, 4)))


def test_the_browser_is_told_only_of_the_lamps_one_has_seen():
    level = _hall(Decor("torch", 6, 4), Decor("brazier", 30, 4))
    assert lamps_msg(level) is None
    _seen_underground(level)
    assert lamps_msg(level)["lights"] == [(6, 4, LAMPS["torch"])]


def _somebody(world, x, y, faction="human", where="hall", **parts):
    return world.create_entity({
        "AI": AI(faction=faction), "Position": Position(x, y, where),
        **parts})


def test_who_carries_a_light():
    world, level = World(), _hall()
    _somebody(world, 5, 5, "beast")
    _somebody(world, 6, 5, "human", where="another")
    assert not carried(world, level, all_of_them=True)
    folk = {(x, 3) for x in range(5, 15)}
    for x, y in sorted(folk):
        _somebody(world, x, y)
    assert {(x, y) for x, y, _ in carried(world, level, True)} == folk
    assert 0 < len(carried(world, level)) < len(folk)
    # The watch has one always.
    guard = World()
    for x in (5, 6):
        _somebody(guard, x, 3, PatrolRoute=PatrolRoute())
    assert len(carried(guard, level)) == 2


def test_the_browser_is_not_told_of_a_light_that_is_out_of_sight():
    level, world = _hall(), World()
    _somebody(world, 6, 4)
    _somebody(world, 30, 4)
    assert lamps_msg(level, world) is None
    _seen_underground(level)
    assert [at[:2] for at in lamps_msg(level, world)["lights"]] == [(6, 4)]


def test_one_with_a_light_is_seen_coming():
    level = _hall()
    game = Game.__new__(Game)
    game.world = World()
    game.player_id = game.world.create_entity(
        {"Position": Position(4, 4, "hall")})
    foe = _somebody(game.world, 14, 4, "beast")
    game.level, game._active_site = level, None
    game.renderer = SimpleNamespace(edge_doors=False,
                                    add_message=lambda text: None)
    game._seen_creatures = set()
    game.sky = lambda: None
    game._update_fov()
    assert not level.tile_at(14, 4).visible
    game.world.get_component(foe, "AI").faction = "cultist"
    game._update_fov()
    assert level.tile_at(14, 4).visible
