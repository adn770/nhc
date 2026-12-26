"""Graveyard site assembler.

A walled plot of graves in the country round it, with an open tomb,
and the undead that walk there, by the tier of the site.
"""

from __future__ import annotations

import random

from nhc.dungeon.model import Level, Terrain
from nhc.hexcrawl.model import Biome, HexFeatureType, MinorFeatureType
from nhc.sites._churchyards import graves
from nhc.sites._site import Site
from nhc.sites._types import SiteTier
from nhc.sites.places import assemble_plot


UNDEAD_POOL_BY_TIER: dict[SiteTier, list[str]] = {
    SiteTier.TINY: ["skeleton"],
    SiteTier.SMALL: ["skeleton", "zombie"],
    SiteTier.MEDIUM: ["skeleton", "zombie", "ghoul"],
    SiteTier.LARGE: ["skeleton", "zombie", "ghoul", "wraith"],
    SiteTier.HUGE: ["skeleton", "zombie", "ghoul", "wraith"],
}


UNDEAD_COUNT_BY_TIER: dict[SiteTier, int] = {
    SiteTier.TINY: 1,
    SiteTier.SMALL: 2,
    SiteTier.MEDIUM: 3,
    SiteTier.LARGE: 5,
    SiteTier.HUGE: 8,
}


def assemble_graveyard(
    site_id: str, rng: random.Random,
    *,
    feature: "HexFeatureType | MinorFeatureType" = (
        HexFeatureType.GRAVEYARD
    ),
    biome: Biome = Biome.GREENLANDS,
    tier: SiteTier = SiteTier.SMALL,
    road: bool = False,
    water: str = "",
) -> Site:
    """Assemble a graveyard site."""
    del feature  # one kind today; kwarg kept for assembler-API parity
    site = assemble_plot(
        site_id, rng, kind="graveyard", fill=graves,
        sizes=(range(13, 22), range(10, 15)), theme="crypt",
        biome=biome, tier=tier, road=road, water=water)
    site.surface.metadata.faction = "undead"
    return site


def pick_undead_population(
    surface: Level,
    rng: random.Random,
    tier: SiteTier,
    *,
    exclude: set[tuple[int, int]] | None = None,
) -> list[tuple[str, tuple[int, int]]]:
    """Sample tier-scaled undead placements on open ground.

    Skips ``exclude`` so callers can keep the entry tile and the
    tomb-entrance free of corpses. Deterministic in ``rng``.
    """
    excluded = set(exclude or ()) | {(d.x, d.y) for d in surface.decor}
    free = [
        (x, y)
        for x, y, tile in surface.iter_world()
        if tile.walkable and tile.terrain is not Terrain.WATER
        and (x, y) not in excluded
    ]
    if not free:
        return []
    rng.shuffle(free)
    count = UNDEAD_COUNT_BY_TIER[tier]
    pool = UNDEAD_POOL_BY_TIER[tier]
    return [(rng.choice(pool), xy) for xy in free[:count]]
