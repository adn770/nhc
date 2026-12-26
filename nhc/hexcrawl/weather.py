"""What the sky does over each hex, and how far it lets one see.

Nothing of it is kept: the weather comes of the seed of the world, the
day, the part of the day and the country, so it is the same whenever it
is asked for, and a saved game finds the sky it left.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum

from nhc.hexcrawl.coords import HexCoord
from nhc.hexcrawl.model import Biome, HexWorld, TimeOfDay


class Weather(Enum):
    CLEAR = "clear"
    RAIN = "rain"
    STORM = "storm"
    FOG = "fog"
    SNOW = "snow"
    BLIZZARD = "blizzard"
    DUST = "dust"
    ASH = "ash"


#: How likely each weather is, in parts of a hundred; the rest is clear.
_ODDS: dict[Biome, dict[Weather, int]] = {
    Biome.GREENLANDS: {Weather.RAIN: 18, Weather.STORM: 5, Weather.FOG: 8},
    Biome.FOREST: {Weather.RAIN: 20, Weather.STORM: 5, Weather.FOG: 12},
    Biome.HILLS: {Weather.RAIN: 18, Weather.STORM: 8, Weather.FOG: 12},
    Biome.MOUNTAIN: {Weather.SNOW: 18, Weather.BLIZZARD: 5,
                     Weather.STORM: 8, Weather.FOG: 10},
    Biome.MARSH: {Weather.RAIN: 22, Weather.STORM: 5, Weather.FOG: 20},
    Biome.SWAMP: {Weather.RAIN: 22, Weather.STORM: 8, Weather.FOG: 22},
    Biome.WATER: {Weather.RAIN: 18, Weather.STORM: 10, Weather.FOG: 14},
    Biome.DRYLANDS: {Weather.RAIN: 5, Weather.STORM: 3, Weather.DUST: 14},
    Biome.SANDLANDS: {Weather.RAIN: 1, Weather.DUST: 22},
    Biome.ICELANDS: {Weather.SNOW: 28, Weather.BLIZZARD: 12,
                     Weather.FOG: 6},
    Biome.DEADLANDS: {Weather.ASH: 25, Weather.FOG: 12, Weather.STORM: 6},
}

#: Fog comes with the cold hours; at noon most of it has gone.
_FOG_BY_HOUR = {TimeOfDay.MORNING: 2.0, TimeOfDay.MIDDAY: 0.3,
                TimeOfDay.EVENING: 0.7, TimeOfDay.NIGHT: 1.0}

#: Squares that each weather takes from how far one sees out of doors.
_VEIL = {Weather.CLEAR: 0, Weather.RAIN: 2, Weather.STORM: 4,
         Weather.FOG: 7, Weather.SNOW: 2, Weather.BLIZZARD: 7,
         Weather.DUST: 6, Weather.ASH: 3}
_DARK = 4

#: Where the nights are warm and green.
_FIREFLIES = frozenset({Biome.GREENLANDS, Biome.FOREST, Biome.HILLS,
                        Biome.MARSH, Biome.SWAMP})

#: Hexes across that have the same weather, if they are of one country.
REGION = 6

#: However thick it gets, this much can always be seen.
NEAREST = 4


@dataclass(frozen=True)
class Sky:
    """The weather and the hour, over one place."""

    weather: Weather
    hour: TimeOfDay
    biome: Biome | None = None

    @property
    def fireflies(self) -> bool:
        """Whether there are any about, on a still night."""
        return (self.dark and self.weather is Weather.CLEAR
                and self.biome in _FIREFLIES)

    @property
    def dark(self) -> bool:
        return self.hour is TimeOfDay.NIGHT

    def sight(self, radius: int, lit: bool = False) -> int:
        """How far one sees under it who would see to ``radius``; or how
        far what has a light of its own is seen."""
        less = _VEIL[self.weather] + (_DARK if self.dark and not lit else 0)
        return max(min(radius, NEAREST), radius - less)


def weather_at(seed: int, day: int, hour: TimeOfDay, biome: Biome,
               region: tuple[int, int] = (0, 0)) -> Weather:
    """What the sky does over a country at a part of a day. It can rain
    in one region and not in the next."""
    odds = dict(_ODDS[biome])
    if Weather.FOG in odds:
        odds[Weather.FOG] = round(odds[Weather.FOG] * _FOG_BY_HOUR[hour])
    # A string, since the hash of one is not the same in every process.
    roll = random.Random(
        f"sky:{seed}:{day}:{hour.name}:{biome.value}:{region}"
    ).randrange(100)
    for weather, odd in odds.items():
        if roll < odd:
            return weather
        roll -= odd
    return Weather.CLEAR


def sky_over(world: HexWorld, coord: HexCoord | None) -> Sky | None:
    """The sky over a hex just now; None off the map."""
    cell = world.cells.get(coord)
    if cell is None:
        return None
    # Rows of hexes slant in these coordinates; a region must not.
    region = (coord.q // REGION, (coord.r + coord.q // 2) // REGION)
    return Sky(weather_at(world.seed, world.day, world.time, cell.biome,
                          region), world.time, cell.biome)
