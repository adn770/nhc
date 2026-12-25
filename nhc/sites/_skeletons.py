"""The bones of great beasts, laid where there is room for them."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from nhc.dungeon.model import Decor
from nhc.hexcrawl.model import Biome

if TYPE_CHECKING:
    from nhc.sites.wild import Country, Square

# From the middle of a skeleton to its head, for one a square long
# (``skeletons.rs``).
HEAD = 0.40
_WIDE = 0.30            # how far to each side its bones are thick

_KINDS: dict[Biome, tuple[str, ...]] = {
    # Where the sea was once.
    Biome.SANDLANDS: ("whale", "whale", "serpent", "dragon", "beast"),
    Biome.DRYLANDS: ("whale", "serpent", "beast", "beast"),
    Biome.ICELANDS: ("whale", "beast", "beast", "dragon"),
    Biome.DEADLANDS: ("dragon", "dragon", "serpent", "beast"),
}
_ELSEWHERE = ("beast", "beast", "serpent", "dragon")


def lay_bones(
    c: Country, head: Square, sizes: tuple[float, ...],
) -> list[Square]:
    """A whole skeleton with its skull on the square ``head``, turned to
    where there is room, and as large as goes in. The squares it lies on,
    or none if there is no room for any."""
    kind = c.rng.choice(_KINDS.get(c.biome, _ELSEWHERE)) + "-skeleton"
    turns = c.rng.sample(range(0, 360, 15), 24)
    for size in sizes:
        for turn in turns:
            own = _squares(head, size, turn)
            if not all(c.inside(s) and s not in c.water and s not in c.way
                       and (s == head or s not in c.taken) for s in own):
                continue
            a = math.radians(turn)
            mx = head[0] + HEAD * size * math.cos(a)
            my = head[1] + HEAD * size * math.sin(a)
            x, y = round(mx), round(my)
            c.surface.decor.append(Decor(
                kind, x, y, size=size, turn=float(turn),
                dx=mx - x, dy=my - y))
            c.taken |= set(own)
            return own
    return []


def _squares(head: Square, size: float, turn: float) -> list[Square]:
    a = math.radians(turn)
    ux, uy = math.cos(a), math.sin(a)
    reach = math.ceil(size)
    out = []
    for i in range(-reach, reach + 1):
        for j in range(-reach, reach + 1):
            along, across = i * ux + j * uy, j * ux - i * uy
            if (-0.12 * size <= along <= 0.88 * size
                    and abs(across) <= _WIDE * size):
                out.append((head[0] + i, head[1] + j))
    return sorted(out)
