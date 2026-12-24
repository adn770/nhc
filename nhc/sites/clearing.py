"""Clearing site assembler: natural curiosities.

Mushroom rings, herb patches, hollow logs and bone piles, in the
country round them; unknown features become ``mushrooms``. The tag on
the heart is what one searches (``core/actions/_nature.py``).
"""

from __future__ import annotations

import random

from nhc.hexcrawl.model import Biome, HexFeatureType, MinorFeatureType
from nhc.sites._site import Site
from nhc.sites._types import SiteTier
from nhc.sites.places import (
    assemble_place, bone_heap, fallen_trunk, herb_beds, mushroom_rings,
)


_CLEARING_TAGS: dict[MinorFeatureType, str] = {
    MinorFeatureType.MUSHROOM_RING: "mushrooms",
    MinorFeatureType.HERB_PATCH: "herbs",
    MinorFeatureType.HOLLOW_LOG: "hollow_log",
    MinorFeatureType.BONE_PILE: "bones",
}

_SCENES = {
    "mushrooms": mushroom_rings, "herbs": herb_beds,
    "hollow_log": fallen_trunk, "bones": bone_heap,
}


def assemble_clearing(
    site_id: str, rng: random.Random,
    *,
    feature: "HexFeatureType | MinorFeatureType",
    biome: Biome = Biome.GREENLANDS,
    tier: SiteTier = SiteTier.TINY,
    road: bool = False,
    water: str = "",
) -> Site:
    """Assemble a clearing site."""
    tag = _CLEARING_TAGS.get(feature, "mushrooms")
    return assemble_place(
        site_id, rng, kind="clearing", tag=tag, scene=_SCENES[tag],
        biome=biome, tier=tier, road=road, water=water)
