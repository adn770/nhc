"""Names for floors, walls and wear, and the materials behind them.

Rooms say what they are made of by name (``Room.floor``, ``Room.walls``,
``Room.wear``); this module turns the names into IR materials and
decorator bits.
"""

from __future__ import annotations

from typing import Any, Callable

from nhc.rendering.emit import materials as m
from nhc.rendering.ir._fb.MaterialFamily import MaterialFamily
from nhc.rendering.ir._fb.WallTreatment import WallTreatment


def _stone(style: int, sub: int = 0) -> Callable[[int], Any]:
    return lambda seed: m.material_stone(
        style=style, sub_pattern=sub, seed=seed)


def _wood(species: int, layout: int = m.WOOD_PLANK,
          tone: int = m.WOOD_MEDIUM) -> Callable[[int], Any]:
    return lambda seed: m.material_wood(
        species=species, layout=layout, tone=tone, seed=seed)


def _earth(style: int) -> Callable[[int], Any]:
    return lambda seed: m.material_earth(style=style, seed=seed)


def _metal(style: int, sub: int = 0) -> Callable[[int], Any]:
    return lambda seed: m.material_metal(
        style=style, sub_pattern=sub, seed=seed)


# Every floor takes the seed its pattern is drawn with.
FLOORS: dict[str, Callable[[int], Any]] = {
    "plain": lambda seed: m.material_plain(seed=0),
    "cobblestone": _stone(m.STONE_COBBLESTONE, m.STONE_COBBLE_RUBBLE),
    "setts": _stone(m.STONE_COBBLESTONE, m.STONE_COBBLE_HERRINGBONE),
    "mosaic": _stone(m.STONE_COBBLESTONE, m.STONE_COBBLE_MOSAIC),
    "brick": _stone(m.STONE_BRICK, m.STONE_BRICK_RUNNING_BOND),
    "flagstone": _stone(m.STONE_FLAGSTONE),
    "opus-romano": _stone(m.STONE_OPUS_ROMANO),
    "fieldstone": _stone(m.STONE_FIELDSTONE),
    "pinwheel": _stone(m.STONE_PINWHEEL),
    "hopscotch": _stone(m.STONE_HOPSCOTCH),
    "crazy-paving": _stone(m.STONE_CRAZY_PAVING),
    "ashlar": _stone(m.STONE_ASHLAR, m.STONE_ASHLAR_STAGGERED_JOINT),
    "opus-reticulatum": _stone(m.STONE_OPUS_RETICULATUM),
    "opus-spicatum": _stone(m.STONE_OPUS_SPICATUM),
    "oak": _wood(m.WOOD_OAK),
    "pine": _wood(m.WOOD_PINE, tone=m.WOOD_LIGHT),
    "walnut": _wood(m.WOOD_WALNUT, tone=m.WOOD_DARK),
    "weathered-wood": _wood(m.WOOD_WEATHERED, tone=m.WOOD_AGED),
    "parquet": _wood(m.WOOD_OAK, m.WOOD_PARQUET),
    "herringbone": _wood(m.WOOD_OAK, m.WOOD_HERRINGBONE),
    "dirt": _earth(m.EARTH_DIRT),
    "grass": _earth(m.EARTH_GRASS),
    "sand": _earth(m.EARTH_SAND),
    "mud": _earth(m.EARTH_MUD),
    "snow": _earth(m.EARTH_SNOW),
    "gravel": _earth(m.EARTH_GRAVEL),
    "cobbled-dirt": _earth(m.EARTH_COBBLE_DIRT),
    "dry-grass": _earth(m.EARTH_DRY_GRASS),
    "meadow": _earth(m.EARTH_MEADOW),
    "heath": _earth(m.EARTH_HEATH),
    "forest-floor": _earth(m.EARTH_FOREST_FLOOR),
    "marsh": _earth(m.EARTH_MARSH),
    "ash": _earth(m.EARTH_ASH),
    "chalk": _earth(m.EARTH_CHALK),
    "old-snow": _earth(m.EARTH_OLD_SNOW),
    "basalt": _earth(m.EARTH_BASALT),
    "sulphur": _earth(m.EARTH_SULPHUR),
    # The rock of a cave, as a cave level has it (``walls: cave``)
    "cave": lambda seed: m.material_cave(seed=0),
    # Cultivated
    "ploughed": _earth(m.EARTH_CROP_FIELD),
    "wheat": _earth(m.EARTH_WHEAT),
    "stubble": _earth(m.EARTH_STUBBLE),
    "vegetables": _earth(m.EARTH_VEGETABLES),
    "vineyard": _earth(m.EARTH_VINEYARD),
    # Decks
    "deck-plate": _metal(m.METAL_DECK_PLATE),
    "hex-plate": _metal(m.METAL_HEX_PLATE),
    "radial-plate": _metal(m.METAL_RADIAL),
    "grating": _metal(m.METAL_GRATING),
    "tread-plate": _metal(m.METAL_TREAD),
    "ribbed-plate": _metal(m.METAL_RIBBED),
    "ribbed-plate-upright": _metal(m.METAL_RIBBED, 1),
    "black-glass": _metal(m.METAL_BLACK_GLASS),
    "circuit": _metal(m.METAL_CIRCUIT),
    "scales": _metal(m.METAL_SCALES),
    "membrane": _metal(m.METAL_MEMBRANE),
    "machinery": _metal(m.METAL_MACHINERY),
}

# Open ground, with its names in Catalan and Spanish.
GROUNDS: dict[str, tuple[str, str]] = {
    "grass": ("herba", "hierba"), "dry-grass": ("herba seca", "hierba seca"),
    "meadow": ("prat", "prado"), "heath": ("landa", "brezal"),
    "forest-floor": ("sotabosc", "sotobosque"),
    "marsh": ("aiguamoll", "marisma"), "mud": ("fang", "barro"),
    "dirt": ("terra", "tierra"), "sand": ("sorra", "arena"),
    "gravel": ("grava", "gravilla"),
    "cobbled-dirt": ("terra empedrada", "tierra empedrada"),
    "snow": ("neu", "nieve"), "ash": ("cendra", "ceniza"),
    "chalk": ("creta", "creta"),
    "old-snow": ("neu vella", "nieve vieja"),
    "basalt": ("basalt", "basalto"), "sulphur": ("sofre", "azufre"),
    "ploughed": ("llaurat", "labrado"), "wheat": ("blat", "trigo"),
    "stubble": ("rostoll", "rastrojo"), "vegetables": ("hort", "huerto"),
    "vineyard": ("vinya", "viña"),
}
# Wild ground has no straight edges.
WILD = frozenset({"meadow", "heath", "forest-floor", "marsh", "mud", "sand",
                  "snow", "old-snow", "ash", "chalk", "dry-grass", "dirt",
                  "basalt", "sulphur"})


def find_ground(word: str) -> str:
    """Ground for a word in any of the languages, or ``""``."""
    key = word.strip().lower()
    slug = key.replace(" ", "-").replace("_", "-")
    if slug in GROUNDS:
        return slug
    return next((g for g, names in GROUNDS.items() if key in names), "")


WALLS: dict[str, Callable[[int], Any]] = {
    "plain": lambda seed: m.wall_material_plain_stroke(),
    "stone": lambda seed: m.wall_material_masonry(
        family=MaterialFamily.Stone, style=m.STONE_ASHLAR, seed=seed),
    "brick": lambda seed: m.wall_material_masonry(
        family=MaterialFamily.Stone, style=m.STONE_BRICK, seed=seed),
    "drystone": lambda seed: m.wall_material_drystone(seed=seed),
    "adobe": lambda seed: m.wall_material_adobe(seed=seed),
    "iron": lambda seed: m.wall_material_iron(seed=seed),
    "bulkhead": lambda seed: m.wall_material_deck(WallTreatment.Bulkhead),
    "hull": lambda seed: m.wall_material_deck(WallTreatment.Hull),
    "partition": lambda seed: m.wall_material_partition(
        family=MaterialFamily.Wood, style=m.WOOD_OAK, seed=seed),
    "stone-partition": lambda seed: m.wall_material_partition(
        family=MaterialFamily.Stone, style=m.STONE_ASHLAR, seed=seed),
}

# What runs along a line (``Level.runs``).
RUNS: dict[str, int] = {
    "pipe": WallTreatment.Pipe, "cable": WallTreatment.Cable,
    "duct": WallTreatment.Duct, "stripe": WallTreatment.Stripe,
    "track": WallTreatment.Track,
    "chain": WallTreatment.Chain, "root": WallTreatment.Root,
    "fissure": WallTreatment.Fissure, "groove": WallTreatment.Groove,
    "braid": WallTreatment.Braid, "runes": WallTreatment.Runes,
    "kerb": WallTreatment.Kerb,
    "clipped-hedge": WallTreatment.ClippedHedge,
}

# Decorator bits (``emit/stamp.py``), by name.
WEAR: dict[str, int] = {
    name: 1 << bit for bit, name in enumerate((
        "grid", "cracks", "scratches", "ripples", "lava-cracks", "moss",
        "blood", "ash", "puddles", "frost", "mold", "leaves", "snow",
        "sand", "pollen", "stains", "inscriptions", "footprints",
    ))
}


def usual_wear(room: Any) -> tuple[str, ...]:
    """What a floor has if nothing is said of it.

    Left to itself a plain floor, or the rock of a cave, has the broken
    grid with its cracks and scratches; a paved or boarded one draws its
    own joints, so it keeps only the cracks and scratches, and metal has
    neither.
    """
    plain = getattr(room, "floor", "") in ("", "plain", "cave")
    metal = not plain and FLOORS[room.floor](0).family == (
        MaterialFamily.Metal)
    return (("grid", "cracks", "scratches") if plain
            else () if metal else ("cracks", "scratches"))


def wear_mask(room: Any) -> int:
    """Decorator bits of a room."""
    wear = getattr(room, "wear", None)
    if wear is None:
        wear = usual_wear(room)
    mask = 0
    for name in wear:
        mask |= WEAR[name]
    return mask


def has_finishes(level: Any) -> bool:
    """True when some room of the level says what it is made of."""
    return any(
        getattr(r, "floor", "") or getattr(r, "wear", None) is not None
        for r in level.rooms
    )
