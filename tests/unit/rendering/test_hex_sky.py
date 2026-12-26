"""The sky over the hex maps, as the browser is told of it."""

import json

import pytest

from nhc.hexcrawl.coords import HexCoord
from nhc.hexcrawl.model import (
    FLOWER_COORDS, Biome, HexCell, HexFeatureType, HexFlower, HexWorld,
    MinorFeatureType, SubHexCell,
)
from nhc.hexcrawl.weather import REGION, Weather, sky_over
from nhc.rendering.hex_sky import LIT, flower_sky, world_sky
from nhc.rendering.web_client import build_hex_state_msg

SIDE = 24


def _world(day: int = 1, hour: int = 1, biome=Biome.MARSH) -> HexWorld:
    world = HexWorld(pack_id="t", seed=5, width=SIDE, height=SIDE)
    for q in range(SIDE):
        for r in range(SIDE):
            at = HexCoord(q, r - q // 2)
            world.cells[at] = HexCell(coord=at, biome=biome)
    world.day, world.hour = day, hour
    world._sync_time_from_hour()
    world.revealed = set(world.cells)
    return world


def test_what_is_lit_is_something_there_can_be():
    names = {k.value for k in (*HexFeatureType, *MinorFeatureType)}
    assert set(LIT) <= names


def test_it_rains_here_and_not_there():
    told = [world_sky(_world(day))["clouds"] for day in range(1, 12)]
    some = [sum(map(len, clouds.values())) for clouds in told]
    assert any(0 < n < SIDE * SIDE for n in some)
    assert {w for clouds in told for w in clouds} <= {
        w.value for w in Weather} - {"clear"}


def test_a_region_has_one_weather():
    world = _world()
    for q in range(0, SIDE, REGION):
        for row in range(0, SIDE, REGION):
            over = {sky_over(world, HexCoord(q + i, row + j - (q + i) // 2)
                             ).weather
                    for i in range(REGION) for j in range(REGION)}
            assert len(over) == 1


def test_nothing_is_told_of_what_nobody_has_seen():
    world = _world(day=next(
        d for d in range(1, 99) if world_sky(_world(d))["clouds"]))
    town = HexCoord(3, 3)
    world.cells[town].feature = HexFeatureType.VILLAGE
    world.revealed = {HexCoord(0, 0)}
    sky = world_sky(world)
    assert sky["lights"] == []
    assert all(at == [0, 0] for hexes in sky["clouds"].values()
               for at in hexes)
    world.revealed.add(town)
    assert world_sky(world)["lights"] == [[3, 3, LIT["village"]]]


@pytest.mark.parametrize("hour, lit", ((1, True), (13, False)))
def test_the_lights_are_only_for_the_night(hour, lit):
    assert ("lights" in world_sky(_world(hour=hour))) is lit


def test_the_message_of_the_map_carries_the_sky():
    world = _world()
    msg = json.loads(json.dumps(
        build_hex_state_msg(world, HexCoord(0, 0), 1)))
    assert msg["sky"] == json.loads(json.dumps(world_sky(world)))


def test_a_flower_is_lit_where_somebody_has_been():
    world, macro = _world(), HexCoord(3, 3)
    cells = {c: SubHexCell(coord=c, biome=Biome.MARSH)
             for c in FLOWER_COORDS}
    farm, camp = HexCoord(0, 0), HexCoord(1, 0)
    cells[farm].major_feature = HexFeatureType.FARM
    cells[camp].minor_feature = MinorFeatureType.CAMPSITE
    cell = world.cells[macro]
    cell.flower = HexFlower(parent_coord=macro, cells=cells)
    world.sub_hex_revealed[macro] = {farm}
    sky = flower_sky(world, macro, cell)
    assert sky["weather"] == sky_over(world, macro).weather.value
    assert sky["lights"] == [[0, 0, LIT["farm"]]]
    world.sub_hex_revealed[macro].add(camp)
    assert len(flower_sky(world, macro, cell)["lights"]) == 2
    world.hour = 13
    world._sync_time_from_hour()
    assert "lights" not in flower_sky(world, macro, cell)
