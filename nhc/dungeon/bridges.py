"""Which bridge goes over what.

Bridges are things like others (``rendering/things.py``); here is only
which of them suits a place. The choice hangs on the place's own name, so
that it moves nothing else that a generator decides.
"""

from __future__ import annotations

import random

STONE_BRIDGES = ("stone-bridge", "humpback-bridge", "pier-bridge",
                 "slab-bridge", "ruined-bridge", "statue-bridge")
BRIDGES = ("bridge", *STONE_BRIDGES)
# Without parapets: these can meet at a corner.
OPEN_BRIDGES = ("bridge", "slab-bridge")
# As long as a thing can be. A longer way is made of several, and only
# these can be laid one after another.
LONGEST = 8
_IN_PARTS = ("bridge", "stone-bridge", "slab-bridge", "ruined-bridge")

# What was built over each kind of pool. Wood would burn over lava.
_INDOORS = {
    "water": ("bridge", "stone-bridge", "slab-bridge", "pier-bridge",
              "humpback-bridge", "ruined-bridge", "statue-bridge"),
    "lava": ("stone-bridge", "slab-bridge", "ruined-bridge",
             "statue-bridge"),
    "chasm": ("bridge", "stone-bridge", "ruined-bridge", "statue-bridge"),
}


def over_river(name: str, long: int) -> str:
    """The bridge of a road, ``long`` squares from bank to bank."""
    kinds = _IN_PARTS if long > LONGEST else BRIDGES
    return random.Random(f"{name}:bridge").choice(kinds)


def over_pool(name: str, pool: str, meet: bool) -> str:
    """The bridges of a room; ``meet`` if one runs into another."""
    kinds = _INDOORS.get(pool, _INDOORS["water"])
    if meet:
        kinds = tuple(k for k in kinds if k in OPEN_BRIDGES)
    return random.Random(f"{name}:bridge").choice(kinds)
