"""The sky over the hex maps: where it rains, and what is lit at night."""

from __future__ import annotations

from nhc.hexcrawl.coords import HexCoord
from nhc.hexcrawl.model import HexCell, HexWorld, TimeOfDay
from nhc.hexcrawl.weather import Weather, sky_over

#: Where there is a light at night, and how far it goes, in hexes.
LIT = {
    "city": 1.5, "village": 1.1, "community": 1.0, "keep": 1.0,
    "tower": 0.7, "mansion": 0.7, "temple": 0.7, "farm": 0.6,
    "cottage": 0.6, "portal": 0.8, "beacon": 1.3, "campsite": 0.6,
    "caravan": 0.7, "outlaw_camp": 0.7, "toll_gate": 0.6, "windmill": 0.5,
    "watermill": 0.5, "charcoal_kiln": 0.7, "snow_huts": 0.6,
    "fishing_camp": 0.6, "watchpost": 0.7,
}


def _light(at: HexCoord, name: str) -> list[float]:
    return [at.q, at.r, LIT[name]]


def world_sky(world: HexWorld) -> dict:
    """What the browser needs for the sky of the whole map. Nothing is
    told of what lies under the fog."""
    clouds: dict[str, list[list[int]]] = {}
    lights = []
    for at in sorted(world.revealed, key=lambda c: (c.q, c.r)):
        cell = world.cells.get(at)
        if cell is None:
            continue
        weather = sky_over(world, at).weather
        if weather is not Weather.CLEAR:
            clouds.setdefault(weather.value, []).append([at.q, at.r])
        if cell.feature.value in LIT:
            lights.append(_light(at, cell.feature.value))
    out: dict = {"weather": "clear", "hour": world.time.name.lower(),
                 "clouds": clouds}
    if world.time is TimeOfDay.NIGHT:
        out["lights"] = lights
    return out


def flower_sky(world: HexWorld, macro: HexCoord, cell: HexCell) -> dict:
    """The same for the inside of a hex, all of it under one weather."""
    sky = sky_over(world, macro)
    out: dict = {"weather": sky.weather.value, "hour": sky.hour.name.lower(),
                 "clouds": {}}
    if sky.dark:
        out["fireflies"] = sky.fireflies
        out["lights"] = [
            _light(at, name)
            for at in sorted(world.sub_hex_revealed.get(macro, ()),
                             key=lambda c: (c.q, c.r))
            if (part := cell.flower.cells.get(at)) is not None
            for name in (part.major_feature.value, part.minor_feature.value)
            if name in LIT]
    return out
