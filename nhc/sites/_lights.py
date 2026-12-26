"""What gives light at a place when the night falls, and underground."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nhc.rendering.emit.rooftops import on_the_roofs
from nhc.rendering.things import FEATURE_THINGS

if TYPE_CHECKING:
    from nhc.core.night_ticks import Wisp
    from nhc.dungeon.model import Level
    from nhc.hexcrawl.weather import Sky
    from nhc.sites._site import Site

Square = tuple[int, int]
Light = tuple[int, int, int]        # where, and how far it reaches

#: How many squares each thing lights.
LAMPS = {
    "beacon": 6, "campfire": 4, "hearth": 3, "brazier": 3, "torch": 3,
    "lantern": 3, "street-lamp": 4, "portal": 3, "force-cage": 2,
    "candelabrum": 2,
    "oven": 2, "crystal": 1, "candle": 1, "light-strip": 1,
}
#: These are out, or gone, once somebody has worked them.
_PUT_OUT = frozenset({
    "torch", "lantern", "street-lamp", "candle", "crystal"})

#: Where there is somebody at home to leave a light by the door.
_LIVED_IN = frozenset({
    "town", "farm", "cottage", "mansion", "keep", "temple", "tower",
    "mage_residence"})
_BY_THE_DOOR = 2


def lamps_in(level: "Level") -> list[Light]:
    """Whatever burns or shines on a floor."""
    found = [(d.x, d.y, LAMPS[d.thing]) for d in level.decor
             if d.thing in LAMPS and not (d.used and d.thing in _PUT_OUT)]
    for x, y, tile in level.iter_world():
        thing = FEATURE_THINGS.get(tile.feature or "", ("",))[0]
        if thing in LAMPS and not (
                (x, y) in level.spent and thing in _PUT_OUT):
            found.append((x, y, LAMPS[thing]))
    return found


def lights_of(site: "Site") -> list[Light]:
    """All that shines out of doors, the same every time."""
    found = lamps_in(site.surface)
    if site.kind in _LIVED_IN:
        # Two doors in three; the rest are asleep already.
        found += [(x, y, _BY_THE_DOOR) for x, y in sorted(
            site.building_doors) if (x * 7 + y * 13) % 3]
    return found


def glows_of(site: "Site") -> list[tuple[float, float, float]]:
    """What the browser shows alight: the lamps, and some of the windows
    in the roofs, which light nobody but themselves."""
    windows = []
    if site.kind in _LIVED_IN:
        windows = [
            (round(d.x + d.dx, 2), round(d.y + d.dy, 2), 0.2)
            for d in on_the_roofs(site)
            if d.thing in ("dormer", "skylight") and (d.x * 5 + d.y * 3) % 3]
    return [*lights_of(site), *windows]


def sky_msg(sky: "Sky", site: "Site", wisp: "Wisp | None" = None) -> dict:
    """What the browser needs to draw the sky over a place."""
    out: dict = {"weather": sky.weather.value, "hour": sky.hour.name.lower()}
    if sky.dark:
        out["lights"] = glows_of(site)
        out["fireflies"] = sky.fireflies and site.kind != "town"
        if wisp is not None:
            out["wisp"] = wisp.at
    return out


def lamps_msg(level: "Level") -> dict | None:
    """What the browser needs to draw the lamps of a floor under a roof
    or underground: only those that somebody has seen."""
    seen = [(x, y, far) for x, y, far in lamps_in(level)
            if (tile := level.tile_at(x, y)) is not None and tile.explored]
    if not seen:
        return None
    return {"weather": "clear", "hour": "indoors", "lights": seen}


def lit(lights: list[Light]) -> set[Square]:
    """The squares that some light reaches."""
    return {(x + i, y + j) for x, y, far in lights
            for i in range(-far, far + 1) for j in range(-far, far + 1)
            if i * i + j * j <= far * far + 1}
