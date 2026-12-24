"""Orchard site assembler: rows of fruit trees inside a fence.
"""

from __future__ import annotations

import random

from nhc.hexcrawl.model import Biome, HexFeatureType, MinorFeatureType
from nhc.sites._site import Site
from nhc.sites._types import SiteTier
from nhc.sites.places import (
    assemble_plot, fruit_trees,
)


def assemble_orchard(
    site_id: str, rng: random.Random,
    *,
    feature: "HexFeatureType | MinorFeatureType" = (
        MinorFeatureType.ORCHARD
    ),
    biome: Biome = Biome.GREENLANDS,
    tier: SiteTier = SiteTier.SMALL,
    road: bool = False,
    water: str = "",
) -> Site:
    """Assemble an orchard site."""
    del feature  # one kind today; kwarg kept for assembler-API parity
    return assemble_plot(
        site_id, rng, kind="orchard", fill=fruit_trees,
        sizes=(range(15, 25), range(12, 18)), theme="settlement",
        biome=biome, tier=tier, road=road, water=water)
