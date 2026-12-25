"""Wayside site assembler.

A well, a signpost or a landmark beside a road. The dispatcher spawns
the companion entity (``well_drink``, ``rumor_sign``) onto its tile.
"""

from __future__ import annotations

import random

from nhc.hexcrawl.model import Biome, HexFeatureType, MinorFeatureType
from nhc.sites._site import Site
from nhc.sites._types import SiteTier
from nhc.sites.places import (
    assemble_place, landmark, signpost, well_side,
)


_WAYSIDE_TAGS: dict[MinorFeatureType, str] = {
    MinorFeatureType.WELL: "well",
    MinorFeatureType.SIGNPOST: "signpost",
}

_SCENES = {
    "well": well_side, "signpost": signpost, "landmark": landmark,
}


def assemble_wayside(
    site_id: str, rng: random.Random,
    *,
    feature: "HexFeatureType | MinorFeatureType",
    biome: Biome = Biome.GREENLANDS,
    tier: SiteTier = SiteTier.TINY,
    road: bool = False,
    water: str = "",
) -> Site:
    """Assemble a wayside site; there is always a road."""
    del road
    tag = _WAYSIDE_TAGS.get(feature, "landmark")
    return assemble_place(
        site_id, rng, kind="wayside", tag=tag, scene=_SCENES[tag],
        room=2, theme="wayside", beside="road", biome=biome, tier=tier, road=True,
        water=water)
