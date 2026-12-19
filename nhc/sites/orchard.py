"""Orchard site assembler.

Fenced meadow planted with rows of trees, the central one tagged as
the site's feature. The dispatcher spawns an ``orchardist`` NPC adjacent to
the central tree.

Replaces the ORCHARD branch of the retired
``generate_inhabited_settlement_site``
(see ``nhc_sites_unification_plan.md`` milestone 4f).
"""

from __future__ import annotations

import random

from nhc.dungeon.model import Decor, Level, Rect, SurfaceType, Terrain
from nhc.hexcrawl.model import HexFeatureType, MinorFeatureType
from nhc.sites._ground import fence_round
from nhc.sites._types import SITE_TIER_DIMS, SiteTier
from nhc.sites._site import Site


# Squares from one tree of a row to the next.
_TREE_STRIDE = 3


def assemble_orchard(
    site_id: str, rng: random.Random,
    *,
    feature: "HexFeatureType | MinorFeatureType" = (
        MinorFeatureType.ORCHARD
    ),
    tier: SiteTier = SiteTier.SMALL,
) -> Site:
    """Assemble an orchard site."""
    del feature  # one shape today; kwarg kept for assembler-API parity
    width, height = SITE_TIER_DIMS[tier]
    surface = _build_orchard_surface(
        f"{site_id}_surface", width, height,
    )
    cx, cy = _pick_feature_tile(width, height, rng)
    center = surface.tile_at(cx, cy)
    if center is not None:
        # Phase 3b: FIELD tiles render on Terrain.GRASS so the
        # theme grass tint paints under the scattered-stone overlay.
        center.terrain = Terrain.GRASS
        center.feature = "tree"
        center.surface_type = SurfaceType.FIELD
    _plant_orchard(surface, site_id, (cx, cy))

    return Site(
        id=site_id,
        kind="orchard",
        buildings=[],
        surface=surface,
        enclosure=None,
    )


def _build_orchard_surface(
    surface_id: str, width: int, height: int,
) -> Level:
    surface = Level.create_empty(
        id=surface_id, name=surface_id, depth=0,
        width=width, height=height,
    )
    surface.metadata.theme = "settlement"
    surface.metadata.prerevealed = True
    for x, y, tile in surface.iter_world():
        on_border = (
            x == 0 or y == 0
            or x == width - 1 or y == height - 1
        )
        if on_border:
            tile.terrain = Terrain.WALL
        else:
            # FIELD -> GRASS terrain (Phase 3b).
            tile.terrain = Terrain.GRASS
            tile.surface_type = SurfaceType.FIELD
    return surface


def _pick_feature_tile(
    width: int, height: int, rng: random.Random,
) -> tuple[int, int]:
    cx, cy = width // 2, height // 2
    jx = rng.randint(-1, 1)
    jy = rng.randint(-1, 1)
    return (cx + jx, cy + jy)


def _plant_orchard(
    surface: Level, site_id: str, center: tuple[int, int],
) -> None:
    """Trees in rows over the whole plot, in step with the first one,
    inside a fence that opens where the visitor comes in.

    A few trees have died; the pickers' things lie in between.
    """
    rng = random.Random(f"{site_id}:orchard")
    surface.metadata.ground = "meadow"
    plot = Rect(2, 2, surface.width - 4, surface.height - 4)
    stride = _TREE_STRIDE
    cx, cy = center
    for y in range(plot.y + 1 + (cy - plot.y - 1) % stride, plot.y2 - 1,
                   stride):
        for x in range(plot.x + 1 + (cx - plot.x - 1) % stride,
                       plot.x2 - 1, stride):
            if (x, y) != center and rng.random() < 0.9:
                surface.tile_at(x, y).feature = "tree"
    # Between the rows no square has a tree on it or beside it.
    x = cx + 1
    for i, thing in enumerate(("ladder", "basket", "basket", "cart")):
        surface.decor.append(Decor(
            thing, x + stride * (i - 2), cy + 1 + stride * (i % 2),
            facing=rng.choice(("north", "south"))))
    for i in range(3):
        surface.decor.append(Decor("beehive", plot.x + 2 * i, plot.y))
    fence_round(surface, plot, gap="south", gap_at=surface.width // 2)
