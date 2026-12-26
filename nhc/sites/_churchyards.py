"""How a people lays its dead to rest: in rows, about a tomb, by
families, or under mounds of turf."""

from __future__ import annotations

import math

from nhc.dungeon.model import Decor, Rect
from nhc.hexcrawl.model import Biome
from nhc.sites._ground import fence_round, lay_path
from nhc.sites.places import ROUND, strewn
from nhc.sites.wild import Country, Square


def graves(c: Country, plot: Rect) -> Square:
    """A churchyard; returns the square of the open tomb."""
    fallen = c.rng.random() < 0.35
    gate = plot.x + plot.width // 2
    tomb = (gate + c.rng.randint(-2, 2),
            plot.y + plot.height // 2 - c.rng.randint(0, 1))
    c.taken.add(tomb)
    c.surface.tile_at(*tomb).feature = "tomb_entrance"
    way = {(gate, y) for y in range(tomb[1] + 2, plot.y2)}
    way |= {(x, tomb[1] + 2) for x in range(min(gate, tomb[0]),
                                            max(gate, tomb[0]) + 1)}
    lay_path(c.surface, way)
    c.taken |= way
    c.taken |= {(tomb[0] + i, tomb[1] + j) for i, j in ROUND}
    planted = "snowy-fir" if c.biome is Biome.ICELANDS else c.rng.choice(
        ("dead-tree", "dead-tree", "fir"))
    if planted != "dead-tree" and c.rng.random() < 0.6:
        # Two rows of them lead to the tomb.
        for y in range(tomb[1] + 3, plot.y2 - 1, 2):
            for x in (gate - 1, gate + 1):
                c.put(planted, x, y, size=1.5)
    for x in (plot.x + 1, plot.x2 - 2):
        for y in (plot.y + 1, plot.y2 - 2):
            if c.rng.random() < 0.5:
                c.put(planted, x, y, size=2.0)
    c.rng.choice((_rows, _rows, _rounds, _families, _mounds))(c, plot, tomb)
    before = len(c.surface.decor)
    fence_round(c.surface, plot, gap="south", gap_at=gate,
                thing=c.rng.choice(("stone-wall", "stone-wall", "stone-wall",
                                    "fence", "hedge")))
    if fallen:
        walls = c.surface.decor[before:]
        lost = c.rng.choice(walls)
        c.surface.decor.remove(lost)
        strewn(c, (lost.x, lost.y), ("rubble", "small-boulder"), 5)
    return tomb


def _inside(plot: Rect, x: int, y: int) -> bool:
    return (plot.x + 1 <= x < plot.x2 - 1 and plot.y + 1 <= y < plot.y2 - 1)


def _headstone(c: Country, crosses: float) -> str:
    return "grave-cross" if c.rng.random() < crosses else "gravestone"


def _rows(c: Country, plot: Rect, tomb: Square) -> None:
    apart, wear = c.rng.choice((2, 3)), c.rng.uniform(0.1, 0.3)
    crosses = c.rng.choice((0.1, 0.35, 0.8))
    for y in range(plot.y + 1, plot.y2 - 1, apart):
        for x in range(plot.x + 1, plot.x2 - 1, 2):
            if c.rng.random() >= wear:
                c.put(_headstone(c, crosses), x, y)


def _rounds(c: Country, plot: Rect, tomb: Square) -> None:
    """All of them look to the tomb in the middle."""
    crosses = c.rng.choice((0.1, 0.5))
    for reach in (3.2, 5.4, 7.6, 9.8):
        for n in range(round(math.tau * reach / 2.2)):
            a = math.tau * n / round(math.tau * reach / 2.2)
            x = round(tomb[0] + reach * math.cos(a))
            y = round(tomb[1] + reach * 0.8 * math.sin(a))
            if _inside(plot, x, y) and c.rng.random() < 0.85:
                c.put(_headstone(c, crosses), x, y,
                      turn=math.degrees(a) + 90)


def _families(c: Country, plot: Rect, tomb: Square) -> None:
    """Each behind its own low hedge, with somebody of stone to watch."""
    # Wherever there is room, from the back of the plot.
    for y in range(plot.y + 1, plot.y2 - 3):
        for x in range(plot.x + 1, plot.x2 - 4):
            own = {(x + i, y + j) for i in range(4) for j in range(3)}
            if own & c.taken:
                continue
            c.surface.decor.append(Decor(
                "hedge", x + 1, y, long=4, dx=0.5, facing="south"))
            c.taken |= {(x + i, y) for i in range(4)}
            for i in range(4):
                if c.rng.random() < 0.8:
                    c.put(_headstone(c, 0.3), x + i, y + 1)
            if c.rng.random() < 0.4:
                c.put(c.rng.choice(("stone-figure", "urn")),
                      x + c.rng.randint(0, 3), y + 2)
            # And a way round it.
            c.taken |= {(x + i, y + j) for i in range(-1, 5)
                        for j in range(3)}


def _mounds(c: Country, plot: Rect, tomb: Square) -> None:
    """No names on them, but for a few."""
    for y in range(plot.y + 1, plot.y2 - 2, 3):
        for x in range(plot.x + 1 + (y % 2), plot.x2 - 1, 2):
            if c.rng.random() < 0.8:
                c.put("grave-mound", x, y, jitter=0.15)
                if c.rng.random() < 0.2:
                    c.put("cairn", x, y + 1, size=0.7)
