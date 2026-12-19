"""Campsite site assembler.

Walled FIELD clearing with a single ``campfire`` centrepiece. No
buildings, no scatter -- sit-under-the-sky shape. The dispatcher
spawns a ``campsite_traveller`` NPC adjacent to the fire.

Replaces the CAMPSITE branch of the retired
``generate_inhabited_settlement_site``
(see ``nhc_sites_unification_plan.md`` milestone 4f).
"""

from __future__ import annotations

import random

from nhc.dungeon.model import Decor, Level, SurfaceType, Terrain
from nhc.hexcrawl.model import HexFeatureType, MinorFeatureType
from nhc.sites._ground import trample
from nhc.sites._scenery import scatter_wild
from nhc.sites._types import SITE_TIER_DIMS, SiteTier
from nhc.sites._site import Site


def assemble_campsite(
    site_id: str, rng: random.Random,
    *,
    feature: "HexFeatureType | MinorFeatureType" = (
        MinorFeatureType.CAMPSITE
    ),
    tier: SiteTier = SiteTier.SMALL,
) -> Site:
    """Assemble a campsite site."""
    del feature  # one shape today; kwarg kept for assembler-API parity
    width, height = SITE_TIER_DIMS[tier]
    surface = _build_clearing_surface(
        f"{site_id}_surface", width, height, theme="settlement",
    )
    fx, fy = _pick_feature_tile(width, height, rng)
    tile = surface.tile_at(fx, fy)
    if tile is not None:
        tile.terrain = Terrain.FLOOR
        tile.feature = "campfire"
        tile.surface_type = SurfaceType.FIELD

    _pitch_camp(surface, site_id, (fx, fy))
    trample(surface, site_id, (fx, fy), 5)
    scatter_wild(surface, site_id)

    return Site(
        id=site_id,
        kind="campsite",
        buildings=[],
        surface=surface,
        enclosure=None,
    )


def _build_clearing_surface(
    surface_id: str, width: int, height: int, *, theme: str,
) -> Level:
    surface = Level.create_empty(
        id=surface_id, name=surface_id, depth=0,
        width=width, height=height,
    )
    surface.metadata.theme = theme
    surface.metadata.prerevealed = True
    for x, y, tile in surface.iter_world():
        on_border = (
            x == 0 or y == 0
            or x == width - 1 or y == height - 1
        )
        if on_border:
            tile.terrain = Terrain.WALL
        else:
            tile.terrain = Terrain.FLOOR
            tile.surface_type = SurfaceType.FIELD
    return surface


def _pick_feature_tile(
    width: int, height: int, rng: random.Random,
) -> tuple[int, int]:
    cx, cy = width // 2, height // 2
    jx = rng.randint(-1, 1)
    jy = rng.randint(-1, 1)
    return (cx + jx, cy + jy)


def _pitch_camp(
    surface: Level, site_id: str, fire: tuple[int, int],
) -> None:
    """Tents and logs around the fire, open towards the entry.

    Draws from an rng of its own, so that the scenery moves nothing
    else that the caller's rng decides.
    """
    rng = random.Random(f"{site_id}:camp")
    fx, fy = fire
    spots = [
        Decor("tent", fx - 4, fy, facing="east", size=2.6),
        Decor("tent", fx, fy - 4, facing="south", size=2.6),
        Decor("tent", fx + 4, fy, facing="west", size=2.6),
        Decor("logs", fx - 2, fy + 1, size=1.4),
        Decor("stump", fx + 2, fy - 1),
        Decor("crate", fx + 3, fy + 3),
    ]
    for decor in spots:
        inside = (1 <= decor.x < surface.width - 1
                  and 1 <= decor.y < surface.height - 1)
        if inside and rng.random() < 0.8:
            surface.decor.append(decor)
