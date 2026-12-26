"""Animal-den site assembler.

A hole among rocks, or a nest, in the country round it. Covers the
ANIMAL_DEN, LAIR, NEST and BURROW minor features. The surface's
``metadata.faction`` comes from the biome, and says what lives there.
"""

from __future__ import annotations

import random

from nhc.hexcrawl.model import Biome, HexFeatureType, MinorFeatureType
from nhc.sites._dens import lair
from nhc.sites._site import Site
from nhc.sites._types import SiteTier
from nhc.sites.places import assemble_place


def assemble_den(
    site_id: str, rng: random.Random,
    *,
    feature: "HexFeatureType | MinorFeatureType",
    biome: Biome,
    tier: SiteTier = SiteTier.SMALL,
    road: bool = False,
    water: str = "",
) -> Site:
    """Assemble an animal-den site."""
    site = assemble_place(
        site_id, rng, kind="den", tag="den_mouth",
        scene=lair(feature is MinorFeatureType.NEST),
        biome=biome, tier=tier, road=road, water=water)
    site.surface.metadata.faction = creature_faction(biome)
    return site


def creature_faction(biome: Biome) -> str:
    """Default creature faction for an animal-den level."""
    if biome in (Biome.DEADLANDS, Biome.SWAMP, Biome.MARSH):
        return "undead"
    if biome is Biome.FOREST:
        return "forest_beasts"
    if biome is Biome.MOUNTAIN:
        return "mountain_beasts"
    return "beasts"
