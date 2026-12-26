"""Sacred site assembler.

Shrines, standing stones, cairns, crystals, wonders and portals, each
with its own surroundings: paving, a ring of stones, offerings.
"""

from __future__ import annotations

import random

from nhc.hexcrawl.model import Biome, HexFeatureType, MinorFeatureType
from nhc.sites._holy_places import holy_ground
from nhc.sites._site import Site
from nhc.sites._types import SiteTier
from nhc.sites.places import assemble_place


_SACRED_MINOR_TAGS: dict[MinorFeatureType, str] = {
    MinorFeatureType.SHRINE: "shrine",
    MinorFeatureType.STANDING_STONE: "monolith",
    MinorFeatureType.CAIRN: "cairn",
}

_SACRED_MAJOR_TAGS: dict[HexFeatureType, str] = {
    HexFeatureType.CRYSTALS: "crystals",
    HexFeatureType.STONES: "monolith",
    HexFeatureType.WONDER: "wonder",
    HexFeatureType.PORTAL: "portal",
}


def assemble_sacred(
    site_id: str, rng: random.Random,
    *,
    feature: "HexFeatureType | MinorFeatureType",
    biome: Biome = Biome.GREENLANDS,
    tier: SiteTier = SiteTier.SMALL,
    road: bool = False,
    water: str = "",
) -> Site:
    """Assemble a sacred site."""
    return assemble_place(
        site_id, rng, kind="sacred", tag=_tag_for(feature),
        scene=holy_ground, room=4, theme="sacred",
        biome=biome, tier=tier, road=road, water=water)


def _tag_for(
    feature: "HexFeatureType | MinorFeatureType",
) -> str:
    if isinstance(feature, HexFeatureType):
        tag = _SACRED_MAJOR_TAGS.get(feature)
        if tag is not None:
            return tag
    if isinstance(feature, MinorFeatureType):
        return _SACRED_MINOR_TAGS.get(feature, "shrine")
    return "shrine"
