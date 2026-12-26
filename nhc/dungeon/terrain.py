"""Cellular automata terrain generation for water and vegetation.

Applies organic water/grass patches to an already-carved dungeon level.
Adapted from Pixel Dungeon's Patch.java algorithm.
"""

from __future__ import annotations

import logging
import random

logger = logging.getLogger(__name__)

from nhc.dungeon.depths import open_up
from nhc.dungeon.model import Level, SurfaceType, Terrain

# Theme → (water_seed, water_iters, grass_seed, grass_iters,
#           lava_seed, lava_iters)
THEME_PARAMS: dict[str, tuple[float, int, float, int, float, int]] = {
    "crypt":            (0.35, 4, 0.20, 3, 0.0, 0),
    "cave":             (0.45, 6, 0.35, 3, 0.0, 0),
    "sewer":            (0.50, 5, 0.40, 4, 0.0, 0),
    "castle":           (0.25, 3, 0.15, 2, 0.0, 0),
    "forest":           (0.30, 4, 0.55, 5, 0.0, 0),
    "dungeon":          (0.35, 4, 0.25, 3, 0.0, 0),
    "abyss":            (0.38, 5, 0.05, 2, 0.42, 5),
    "tower":            (0.20, 3, 0.10, 2, 0.0, 0),
    "mine":             (0.30, 4, 0.10, 2, 0.0, 0),
    "settlement":       (0.15, 2, 0.20, 3, 0.0, 0),
    "fungal_cavern":    (0.35, 5, 0.55, 6, 0.0, 0),
    "lava_chamber":     (0.15, 3, 0.05, 2, 0.45, 5),
    "underground_lake": (0.60, 7, 0.10, 3, 0.0, 0),
}

# Theme → (chasm_seed, chasm_iters)
CHASMS: dict[str, tuple[float, int]] = {
    "abyss": (0.52, 5), "mine": (0.42, 4), "lava_chamber": (0.40, 4),
}

# Level feelings override seed probabilities
FEELINGS = ["normal", "flooded", "overgrown", "barren"]


def apply_terrain(level: Level, rng: random.Random) -> None:
    """Apply water patches to a level using cellular automata.

    Only places water on floor tiles that are NOT corridors, stairs,
    doors, or traps.
    """
    if level.metadata is not None:
        level.metadata.soft_shores = True
    theme = level.metadata.theme if level.metadata else "dungeon"
    params = THEME_PARAMS.get(theme, THEME_PARAMS["dungeon"])
    (water_seed, water_iters, grass_seed, grass_iters,
     lava_seed, lava_iters) = params

    # Roll for level feeling (10% chance on depth > 1)
    feeling = "normal"
    if level.depth > 1 and rng.random() < 0.10:
        feeling = rng.choice(FEELINGS)

    # Store feeling on level metadata
    if level.metadata:
        level.metadata.feeling = feeling

    if feeling == "flooded":
        water_seed = min(1.0, water_seed + 0.15)
    elif feeling == "overgrown":
        grass_seed = min(1.0, grass_seed + 0.15)
    elif feeling == "barren":
        return  # No terrain features

    # Generate water mask
    water = _cellular_automata(
        level.width, level.height, water_seed, water_iters, rng,
    )

    # Special rooms have the water and the plants they are to have.
    kept = {s for room in level.rooms if "special" in room.tags
            for s in room.floor_tiles()}

    # Apply water (only on bare floor tiles, skip corridors)
    for y in range(1, level.height - 1):
        for x in range(1, level.width - 1):
            tile = level.tile_at(x, y)
            if (tile.terrain == Terrain.FLOOR
                    and not tile.feature
                    and tile.surface_type != SurfaceType.CORRIDOR
                    and water[y][x]
                    and (x, y) not in kept):
                tile.terrain = Terrain.WATER

    # Generate grass mask
    if grass_seed > 0:
        grass = _cellular_automata(
            level.width, level.height, grass_seed, grass_iters, rng,
        )
        for y in range(1, level.height - 1):
            for x in range(1, level.width - 1):
                tile = level.tile_at(x, y)
                if (tile.terrain == Terrain.FLOOR
                        and not tile.feature
                        and tile.surface_type != SurfaceType.CORRIDOR
                        and grass[y][x]
                        and (x, y) not in kept):
                    tile.terrain = Terrain.GRASS

    # Generate lava mask (same cellular automata as water)
    if lava_seed > 0:
        lava = _cellular_automata(
            level.width, level.height, lava_seed, lava_iters, rng,
        )
        _open_rooms(level, lava, Terrain.LAVA)

    if theme in CHASMS:
        _open_rooms(level, _cellular_automata(
            level.width, level.height, *CHASMS[theme], rng), Terrain.CHASM)

    water_count = sum(
        1 for t in level.iter_tiles()
        if t.terrain == Terrain.WATER
    )
    grass_count = sum(
        1 for t in level.iter_tiles()
        if t.terrain == Terrain.GRASS
    )
    lava_count = sum(
        1 for t in level.iter_tiles()
        if t.terrain == Terrain.LAVA
    )
    logger.info(
        "Terrain: theme=%s feeling=%s water=%.2f grass=%.2f lava=%.2f"
        " → %d water, %d grass, %d lava tiles",
        theme, feeling, water_seed, grass_seed, lava_seed,
        water_count, grass_count, lava_count,
    )


def _open_rooms(level: Level, mask: list[list[bool]],
                terrain: Terrain) -> None:
    """Chasms or lava, where they cut nobody off."""
    for room in level.rooms:
        if "special" not in room.tags:
            open_up(level, room, mask, terrain)


def _cellular_automata(
    width: int,
    height: int,
    seed_prob: float,
    iterations: int,
    rng: random.Random,
) -> list[list[bool]]:
    """Run cellular automata and return a boolean grid.

    Algorithm:
    1. Seed: each cell ON with probability seed_prob
    2. N iterations: cell ON if (was OFF and ≥5 neighbors ON) or
       (was ON and ≥4 neighbors ON)
    """
    # Initialize
    grid = [
        [rng.random() < seed_prob for _ in range(width)]
        for _ in range(height)
    ]

    # Iterate. Cells are counted by columns of three, itself included,
    # so that five in the square of nine turn a cell on either way.
    for _ in range(iterations):
        new_grid = [[False] * width for _ in range(height)]
        for y in range(1, height - 1):
            columns = [a + b + c for a, b, c in zip(
                grid[y - 1], grid[y], grid[y + 1])]
            new_grid[y][1:-1] = [
                a + b + c >= 5 for a, b, c in zip(
                    columns, columns[1:], columns[2:])]
        grid = new_grid

    return grid
