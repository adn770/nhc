"""Campsite site assembler: a fire, and the tents of whoever lit it.
"""

from __future__ import annotations

import random

from nhc.hexcrawl.model import Biome, HexFeatureType, MinorFeatureType
from nhc.sites._camps import camp
from nhc.sites._site import Site
from nhc.sites._types import SiteTier
from nhc.sites.places import assemble_place


def assemble_campsite(
    site_id: str, rng: random.Random,
    *,
    feature: "HexFeatureType | MinorFeatureType" = (
        MinorFeatureType.CAMPSITE
    ),
    biome: Biome = Biome.GREENLANDS,
    tier: SiteTier = SiteTier.SMALL,
    road: bool = False,
    water: str = "",
) -> Site:
    """Assemble a campsite site."""
    del feature  # one kind today; kwarg kept for assembler-API parity
    return assemble_place(
        site_id, rng, kind="campsite", tag="campfire", scene=camp,
        room=5, theme="settlement", biome=biome, tier=tier, road=road,
        water=water)
