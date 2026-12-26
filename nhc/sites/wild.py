"""Open country: the sub-hexes with nothing marked on them.

A wood, a moor or a river bank that nobody has put on the map can be
walked like any other place. Each is made of a few *landforms* of its
biome (a glade, a pond, an outcrop), what the hex map says goes through
it (a road, a river, a lake), and one to three *finds*: little scenes
that somebody or something left behind.

A form or a find is a function of a :class:`Country`. To add one, write
it and name it in :data:`LANDFORMS_OF` or :data:`FINDS_OF`.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable

from nhc.dungeon.bridges import over_river
from nhc.dungeon.model import (
    Decor, GroundPatch, Level, Rect, SurfaceType, Terrain,
)
from nhc.dungeon.placing import covered
from nhc.hexcrawl.encounter import DEFAULT_BIOME_POOLS
from nhc.hexcrawl.encounter_pipeline import rate_for_biome
from nhc.hexcrawl.model import Biome
from nhc.sites._finds import (
    ant_city, carcass, duel, fallen_giant, game_trail, ice_fishing, lookout,
    old_homestead, old_wall, picnic, struck_tree, trail_of_goods,
)
from nhc.sites._lakes import wild_lake
from nhc.sites._rivers import wild_river
from nhc.sites._site import Site
from nhc.sites._skeletons import lay_bones
from nhc.sites._tracks import wild_road
from nhc.sites._types import SiteTier
from nhc.sites._webs import hang_webs, web_wood

Square = tuple[int, int]
Holds = tuple[tuple[str, str], ...]

# Widths and heights, by the size of the site.
EXTENTS: dict[SiteTier, tuple[tuple[int, int], tuple[int, int]]] = {
    SiteTier.TINY: ((26, 34), (20, 26)),
    SiteTier.SMALL: ((32, 46), (24, 32)),
    SiteTier.MEDIUM: ((40, 54), (30, 38)),
}
# How near to the way in a wild beast may be at first.
WARY = 9


def assemble_wild(
    site_id: str, rng: random.Random, *,
    biome: Biome, road: bool = False, water: str = "",
    tier: SiteTier = SiteTier.SMALL,
) -> Site:
    """Lay out a piece of country. ``water`` is "river", "lake" or ""."""
    land = Country(site_id, rng, biome, tier)
    if water == "river":
        wild_river(land, road)
    elif water == "lake":
        wild_lake(land, road)
    if road and water:
        land.road()
    elif road:
        wild_road(land)
    forms = LANDFORMS_OF.get(biome, LANDFORMS_OF[Biome.GREENLANDS])
    # A river or a lake is already most of what there is to see.
    for form in rng.sample(forms, 1 if water else 2):
        form(land)
    finds = FINDS_OF.get(biome, FINDS_OF[Biome.GREENLANDS])
    for find in rng.sample(finds, rng.choice((1, 2, 2, 3))):
        find(land)
    if water and rng.random() < 0.5:
        landing(land)
    land.undergrowth()
    land.small_life()
    land.wild_life()
    return Site(id=site_id, kind="wild", buildings=[], surface=land.surface,
                enclosure=None, open_country=True)


def wild_beasts(
    surface: Level, rng: random.Random, biome: Biome,
) -> list[tuple[str, Square]]:
    """What lives there, if it is at home, well away from the way in."""
    pool = DEFAULT_BIOME_POOLS.get(biome) or ()
    if not pool or rng.random() > 0.25 + rate_for_biome(biome):
        return []
    ex, ey = surface.width // 2, surface.height - 2
    solid = {(d.x, d.y) for d in surface.decor}
    spots = [(x, y) for x, y, t in surface.iter_world()
             if t.walkable and t.terrain is not Terrain.WATER
             and (x, y) not in solid
             and max(abs(x - ex), abs(y - ey)) >= WARY]
    kind = rng.choice(pool)     # a pack is of one kind
    count = min(rng.choice((1, 1, 2, 2, 3)), len(spots))
    if not count:
        return []
    x, y = rng.choice(spots)
    spots.sort(key=lambda s: (s[0] - x) ** 2 + (s[1] - y) ** 2)
    return [(kind, at) for at in spots[:count * 3:3]]


_TOO_COLD = frozenset({Biome.ICELANDS, Biome.DEADLANDS})
# What lives in each land and harms nobody: the first of the band, the
# rest of it, how likely it is, and how many go together at most.
_ROAMING: dict[Biome, tuple[tuple[str, str, float, int], ...]] = {
    Biome.GREENLANDS: (("rabbit", "rabbit", 0.5, 4), ("stag", "doe", 0.25, 4),
                       ("fox", "", 0.15, 1), ("crow", "crow", 0.3, 4),
                       ("swan", "swan", 0.35, 3), ("hedgehog", "", 0.25, 1)),
    Biome.FOREST: (("stag", "doe", 0.45, 4), ("squirrel", "squirrel", 0.6, 3),
                   ("boar", "boar", 0.3, 3), ("fox", "", 0.25, 1),
                   ("rabbit", "rabbit", 0.3, 2), ("hedgehog", "", 0.3, 1)),
    Biome.HILLS: (("rabbit", "rabbit", 0.5, 4), ("goat", "goat", 0.3, 4),
                  ("crow", "crow", 0.35, 4), ("fox", "", 0.15, 1)),
    Biome.MOUNTAIN: (("goat", "goat", 0.5, 5), ("crow", "crow", 0.4, 3)),
    Biome.MARSH: (("heron", "heron", 0.6, 2), ("duck", "duck", 0.5, 4),
                  ("crow", "crow", 0.2, 3)),
    Biome.SWAMP: (("heron", "", 0.45, 1), ("crow", "crow", 0.3, 3),
                  ("boar", "boar", 0.2, 2)),
    Biome.DRYLANDS: (("rabbit", "rabbit", 0.35, 2),
                     ("crow", "crow", 0.35, 4)),
    Biome.SANDLANDS: (("crow", "crow", 0.3, 3),),
    Biome.ICELANDS: (("fox", "", 0.3, 1), ("crow", "crow", 0.25, 2)),
    Biome.DEADLANDS: (("crow", "crow", 0.6, 5),),
}
_SIZES = {"stag": 1.6, "doe": 1.5, "boar": 1.3, "goat": 1.25, "fox": 1.2,
          "heron": 1.2, "duck": 1.0, "crow": 0.9, "rabbit": 0.9,
          "squirrel": 0.85, "swan": 1.4, "hedgehog": 0.75, "gull": 1.0}
# Where no grass grows, what lies upon the things that wear it.
_COVERS = {Biome.ICELANDS: "snowy-", Biome.DEADLANDS: "ashen-"}
_GRASSY = ("grave-mound", "barrow-mound", "fallen-barrow", "turf-door")


class Country:
    """A surface being laid out, and which squares are spoken for."""

    def __init__(self, site_id: str, rng: random.Random,
                 biome: Biome, tier: SiteTier = SiteTier.SMALL) -> None:
        self.rng = rng
        self.biome = biome
        widths, heights = EXTENTS.get(tier, EXTENTS[SiteTier.MEDIUM])
        w, h = rng.randint(*widths), rng.randint(*heights)
        self.surface = Level.create_empty(
            id=f"{site_id}_surface", name=f"{site_id}_surface", depth=0,
            width=w, height=h)
        self.surface.metadata.theme = "wilderness"
        self.surface.metadata.prerevealed = True
        for _, _, tile in self.surface.iter_world():
            tile.terrain = Terrain.GRASS
            tile.surface_type = SurfaceType.FIELD
        self.w, self.h = w, h
        self.water: set[Square] = set()
        self.way: set[Square] = set()
        self.bridge: set[Square] = set()    # with its two ends
        self.high: set[Square] = set()      # knolls and crags
        self.slopes: set[Square] = set()    # the edges of high ground
        # The way in, and room to look about.
        self.taken: set[Square] = {
            (x, y) for x in range(w // 2 - 2, w // 2 + 3)
            for y in range(h - 5, h)}

    # ── squares ──

    def inside(self, at: Square, margin: int = 0) -> bool:
        return (margin <= at[0] < self.w - margin
                and margin <= at[1] < self.h - margin)

    def blob(self, centre: Square, reach: float,
             flat: float = 0.8) -> set[Square]:
        """An uneven round of ground, about ``reach`` squares each way."""
        rng = self.rng
        waves = [(n, rng.uniform(0, math.tau), rng.uniform(0.05, 0.3 / n))
                 for n in (1, 2, 3, 5)]
        cx, cy = centre
        out = set()
        far = int(reach * 1.7) + 1
        for x in range(cx - far, cx + far + 1):
            for y in range(cy - far, cy + far + 1):
                dx, dy = x - cx, (y - cy) / flat
                angle = math.atan2(dy, dx)
                edge = reach * (1 + sum(
                    a * math.sin(n * angle + p) for n, p, a in waves))
                if dx * dx + dy * dy <= edge * edge and self.inside((x, y)):
                    out.add((x, y))
        return out

    def spot(self, reach: int = 1, margin: int = 2) -> Square | None:
        """The middle of a free square of ground, or None."""
        for _ in range(80):
            x = self.rng.randint(margin + reach, self.w - 1 - margin - reach)
            y = self.rng.randint(margin + reach, self.h - 1 - margin - reach)
            if self.is_free(x, y, reach):
                return x, y
        return None

    def is_free(self, x: int, y: int, reach: int = 0) -> bool:
        return not any((x + i, y + j) in self.taken
                       for i in range(-reach, reach + 1)
                       for j in range(-reach, reach + 1))

    def ashore(self) -> set[Square]:
        """The dry land on this side of the water."""
        seen: set[Square] = set()
        todo = [(self.w // 2, self.h - 1)]
        while todo:
            x, y = at = todo.pop()
            if at in seen or at in self.water or not self.inside(at):
                continue
            seen.add(at)
            todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        return seen

    def room_for(self, reach: int,
                 beside: set[Square] | None = None) -> Square:
        """The middle of ``reach`` free squares each way; of fewer if
        there is no such place, and made if there is none at all. With
        some of the squares ``beside`` them, if there are any. Where one
        can walk to, without going over the water."""
        near_side = self.ashore()
        for near in range(reach, 0, -1):
            free = [(x, y) for x in range(near + 1, self.w - near - 1)
                    for y in range(near + 1, self.h - near - 1)
                    if (x, y) in near_side and self.is_free(x, y, near)]
            if beside:
                free = [(x, y) for x, y in free if any(
                    (x + i, y + j) in beside
                    for i, j in ((0, near + 1), (0, -near - 1),
                                 (near + 1, 0), (-near - 1, 0)))]
            if free:
                return self.rng.choice(free)
        at = (self.w // 2, self.h - 7)
        self.drain({(at[0] + i, at[1] + j)
                    for i in (-1, 0, 1) for j in (-1, 0, 1)})
        return at

    def plot_for(self, width: int, height: int) -> Rect:
        """A free piece of ground of that size, or as near as can be."""
        while True:
            free = [
                Rect(x, y, width, height)
                for x in range(1, self.w - width)
                for y in range(1, self.h - height - 1)
                if not any((x + i, y + j) in self.taken
                           for i in range(width) for j in range(height))]
            if free:
                return self.rng.choice(free)
            if width <= 9 and height <= 7:
                break
            width, height = max(9, width - 2), max(7, height - 1)
        plot = Rect((self.w - width) // 2, self.h - 6 - height,
                    width, height)
        self.drain({(x, y) for x in range(plot.x, plot.x2)
                    for y in range(plot.y, plot.y2)})
        return plot

    def drain(self, squares: set[Square]) -> None:
        """Take back squares from the water and from the road."""
        for at in squares:
            tile = self.surface.tile_at(*at)
            tile.terrain, tile.feature = Terrain.GRASS, None
            tile.surface_type = SurfaceType.FIELD
        for some in (self.water, self.way, self.taken,
                     *(p.squares for p in self.surface.patches)):
            some -= squares
        self.surface.decor = [d for d in self.surface.decor
                              if (d.x, d.y) not in squares]

    def anywhere(self, margin: int = 4) -> Square:
        return (self.rng.randint(margin, self.w - 1 - margin),
                self.rng.randint(margin, self.h - 1 - margin))

    # ── what to put on them ──

    def put(self, thing: str, x: int, y: int, *, jitter: float = 0.0,
            **how: object) -> bool:
        """Stand a thing on a free square."""
        if not self.inside((x, y)) or (x, y) in self.taken:
            return False
        if jitter:
            how["dx"] = self.rng.uniform(-jitter, jitter)
            how["dy"] = self.rng.uniform(-jitter, jitter)
        self.surface.decor.append(Decor(self.covered(thing), x, y, **how))
        self.taken.add((x, y))
        return True

    def covered(self, thing: str) -> str:
        """The thing as it looks under the snow or the ash of the land."""
        return (_COVERS.get(self.biome, "") + thing if thing in _GRASSY
                else thing)

    def grow(self, squares: Iterable[Square], density: float,
             trees: float = 0.6) -> None:
        """Trees and bushes over part of some ground."""
        for at in sorted(squares):
            if self.rng.random() < density and at not in self.taken:
                self.surface.tile_at(*at).feature = (
                    "tree" if self.rng.random() < trees else "bush")
                self.taken.add(at)

    def ground(self, kind: str, squares: set[Square]) -> None:
        dry = squares - self.water - self.way - self.slopes
        # No scraps cut off by the water or a road.
        dry = {(x, y) for x, y in dry if sum(
            s in dry for s in ((x + 1, y), (x - 1, y), (x, y + 1),
                               (x, y - 1))) > 1}
        if dry:
            self.surface.patches.append(GroundPatch(kind, dry, soft=True))

    def raise_ground(self, relief: str, at: Square, reach: float,
                     kind: str = "") -> None:
        """Ground that stands out of the land, or a hollow in it. What is
        high enough has another step on it."""
        from nhc.sites._ground import BIOME_GROUND
        kind = kind or BIOME_GROUND.get(self.biome, "grass")

        def wider(squares: set[Square]) -> set[Square]:
            return {(x + i, y + j) for x, y in squares
                    for i in (-1, 0, 1) for j in (-1, 0, 1)}

        off = wider(self.way | self.water | self.high)
        below: set[Square] | None = None
        while reach > 2:
            squares = self.blob(at, reach, 0.75)
            if below is None:
                squares -= off
            else:
                # A step in from the edge, and two over a cliff's face.
                squares = {(x, y) for x, y in squares if all(
                    (x + i, y + j) in below
                    for i in (-1, 0, 1) for j in (-1, 0, 1, 2))}
            squares = self.whole(squares)
            if len(squares) < 12:
                return
            self.surface.patches.append(GroundPatch(
                kind, squares, soft=True, relief=relief))
            slopes = {(x, y) for x, y in squares if any(
                s not in squares for s in (
                    (x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))}
            self.high |= squares
            self.slopes |= slopes
            if relief == "crag":
                # Nothing stands on the face of a cliff.
                self.taken |= slopes
            if relief in ("hollow", "crater") or self.rng.random() < 0.3:
                return
            below = squares
            at = (at[0] + self.rng.choice((-1, 0, 0)),
                  at[1] - self.rng.choice((0, 1)))
            reach *= self.rng.uniform(0.45, 0.6)

    @staticmethod
    def whole(squares: set[Square]) -> set[Square]:
        """The largest piece of some ground, without its thin ends."""
        broad = {(x, y) for x, y in squares if any(
            all((x + a + i, y + b + j) in squares
                for i in (0, 1) for j in (0, 1))
            for a in (-1, 0) for b in (-1, 0))}
        best: set[Square] = set()
        while broad:
            piece, todo = set(), [min(broad)]
            while todo:
                x, y = at = todo.pop()
                if at in broad:
                    broad.discard(at)
                    piece.add(at)
                    todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
            best = max(best, piece, key=len)
        return best

    def flood(self, squares: Iterable[Square]) -> set[Square]:
        """Water over what is still free."""
        wet = {s for s in squares
               if s not in self.taken and s not in self.high}
        for at in wet:
            tile = self.surface.tile_at(*at)
            tile.terrain, tile.feature = Terrain.WATER, None
            tile.surface_type = SurfaceType.NONE
        self.water |= wet
        self.taken |= wet
        return wet

    def shore(self) -> list[Square]:
        """Dry squares beside the water."""
        return sorted({
            (x + i, y + j) for x, y in self.water
            for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))
            if self.inside((x + i, y + j))
            and (x + i, y + j) not in self.taken})

    def reeds(self, share: float = 0.25) -> None:
        for x, y in self.shore():
            if self.rng.random() < share:
                self.put("reeds", x, y, jitter=0.2)

    def lotus(self, share: float) -> None:
        """Leaves of lotus upon the water, some with a flower or a frog."""
        busy = {s for d in self.surface.decor for s in covered(d)}
        for x, y in sorted(self.water - busy - self.bridge):
            if self.rng.random() >= share:
                continue
            how = {"dx": self.rng.uniform(-0.2, 0.2),
                   "dy": self.rng.uniform(-0.2, 0.2),
                   "turn": self.rng.uniform(0, 90)}
            thing = self.rng.choice(("lotus-leaves", "lotus-leaves",
                                     "lotus-flower"))
            self.surface.decor.append(Decor(
                thing, x, y, size=self.rng.uniform(1.0, 1.5), **how))
            if thing == "lotus-leaves" and self.rng.random() < 0.15:
                self.surface.decor.append(Decor(
                    "frog", x, y, size=0.55, **how))

    def small_life(self) -> None:
        """Frogs by the water, and lizards on the warm stones. It has an
        rng of its own, so that it moves nothing else."""
        if self.biome in _TOO_COLD:
            return
        rng = random.Random(f"{self.surface.id}:small-life")
        busy = {s for d in self.surface.decor for s in covered(d)}
        for x, y in self.shore():
            if (x, y) not in busy and rng.random() < 0.05:
                self.surface.decor.append(Decor(
                    rng.choice(("frog", "frog", "toad")), x, y, size=0.7,
                    turn=rng.uniform(0, 360)))
        for x, y in sorted(self.water):
            if (x, y) not in busy and rng.random() < 0.03:
                self.surface.decor.append(Decor(
                    "fish-shoal", x, y, turn=rng.uniform(0, 360)))
        stones = [d for d in self.surface.decor
                  if d.thing in ("boulder", "small-boulder", "rubble")]
        for stone in stones:
            at = (stone.x + rng.choice((-1, 1)), stone.y)
            if rng.random() < 0.06 and at not in busy | self.taken and (
                    self.inside(at)):
                busy.add(at)
                self.surface.decor.append(Decor(
                    "lizard", *at, size=0.8, turn=rng.uniform(0, 360)))

    def wild_life(self) -> None:
        """Bands of beasts that harm nobody, away from the way in. They
        have an rng of their own too."""
        rng = random.Random(f"{self.surface.id}:wild-life")
        ex, ey = self.surface.width // 2, self.surface.height - 2
        busy = {s for d in self.surface.decor for s in covered(d)} | self.taken
        shore = set(self.shore())
        free = {(x, y) for x, y, tile in self.surface.iter_world()
                if (x, y) not in busy and self.inside((x, y))
                and tile.walkable and not tile.feature
                and max(abs(x - ex), abs(y - ey)) >= WARY}
        # Under the crown of a tree nobody would see them.
        shade = {(x + i, y + j) for x, y, tile in self.surface.iter_world()
                 if tile.feature == "tree"
                 for i in (-1, 0, 1) for j in (-1, 0, 1)}
        for first, rest, chance, most in _ROAMING.get(self.biome, ()):
            wet = first in ("heron", "duck", "swan")
            homes = sorted(free & shore if wet else {
                s for s in free
                if self.surface.tile_at(*s).terrain is not Terrain.WATER
                and (first == "squirrel" or s not in shade)})
            if rng.random() > chance or not homes:
                continue
            x, y = rng.choice(homes)
            near = [s for s in homes
                    if max(abs(s[0] - x), abs(s[1] - y)) <= 3]
            band = rng.sample(near, min(len(near), rng.randint(1, most)))
            for i, at in enumerate(band):
                kind = first if i == 0 else rest
                free.discard(at)
                self.surface.decor.append(Decor(
                    kind, *at, size=_SIZES[kind],
                    turn=rng.uniform(0, 360)))

    # ── what the hex map says ──

    def _wander(self, line: float, low: float, high: float) -> list[float]:
        """A height for every column, never jumping."""
        out, lean = [], self.rng.uniform(-0.3, 0.3)
        for _ in range(self.w):
            lean = max(-0.7, min(0.7, lean + self.rng.uniform(-0.25, 0.25)))
            line += lean
            if not low <= line <= high:
                line = max(low, min(high, line))
                lean = -lean / 2
            out.append(line)
        return out

    def river(self) -> None:
        wide = self.rng.choice((2, 3, 3, 4))
        course = self._wander(self.rng.uniform(self.h * 0.25, self.h * 0.55),
                              3, self.h - 9 - wide)
        bed = {(x, round(y) + j) for x, y in enumerate(course)
               for j in range(wide)}
        # No column may touch the next by a corner only.
        for x in range(1, self.w):
            a, b = round(course[x - 1]), round(course[x])
            bed |= {(x, y) for y in range(min(a, b), max(a, b) + wide)}
        self.flood(bed)
        self.reeds(0.15)
        if self.rng.random() < 0.6:
            self.cross(self.rng.randint(4, self.w - 5), "stepping-stones")

    def cross(self, x: int, thing: str, wide: int = 1) -> None:
        """Something to walk on over the water of a column, or of the
        two columns of a road: a bridge if it is not said what."""
        column = sorted(y for i, y in self.water if x <= i < x + wide)
        if not column:
            return
        top, bottom = column[0], column[-1]
        long = bottom - top + 3
        thing = thing or over_river(self.surface.id, long)
        if thing == "stepping-stones":      # a row of them
            # Over one arm of the water, if it turns back on itself.
            top = next(y for y in reversed(column) if y - 1 not in column)
            middle, long = (top + bottom) / 2, bottom - top + 3
            self.surface.decor.append(Decor(
                thing, x, int(middle), facing="east", long=min(8, long),
                dy=middle - int(middle)))
            return
        self.bridge = {(x + i, y) for i in range(wide)
                       for y in range(top - 1, bottom + 2)}
        # Nothing grows on it, and nobody needs stones beside it.
        self.surface.decor = [
            d for d in self.surface.decor
            if not self.by_bridge(d.x, d.y, 5 if d.thing == "stepping-stones"
                                  else 1)]
        self.taken |= {(x + i, y + j) for x, y in self.bridge
                       for i in (-1, 0, 1) for j in (-1, 0, 1)}
        # The way over it goes along it, between its rails.
        # A thing is eight squares long at the most.
        at = top - 1
        while long:
            part = long if long <= 8 else (long + 1) // 2 if long <= 16 else 8
            middle = at + (part - 1) / 2
            self.surface.decor.append(Decor(
                thing, x, int(middle), facing="east", long=part, deep=wide,
                dx=(wide - 1) / 2, dy=middle - int(middle)))
            at, long = at + part, long - part

    def by_bridge(self, x: int, y: int, within: int) -> bool:
        return any(abs(x - i) <= within and abs(y - j) <= within
                   for i, j in self.bridge)

    def lake(self) -> None:
        side = self.rng.choice((0.15, 0.5, 0.85))
        centre = (round(self.w * side), self.rng.randint(4, self.h // 3))
        self.flood(self.blob(centre, self.w * 0.33, flat=0.8))
        self.reeds(0.3)
        for x, y in sorted(self.water):
            near = sum((x + i, y + j) not in self.water
                       for i in (-1, 0, 1) for j in (-1, 0, 1))
            if near >= 2 and self.rng.random() < 0.12:
                self.surface.decor.append(Decor("lily-pads", x, y))

    def road(self) -> None:
        """A track from below that goes off by a side or by the top."""
        if self.water and self.rng.random() < 0.7:
            # Over the river: straight up, near enough.
            x, squares = self.w // 2, set()
            for y in range(self.h - 1, -1, -1):
                squares |= {(x, y), (x + 1, y)}
                # It comes to a bridge straight on.
                wet = any((i, y + j) in self.water
                          for i in range(x - 1, x + 3) for j in range(-3, 4))
                if y % 4 == 0 and not wet:
                    x += self.rng.choice((-1, 0, 1))
        else:
            course = self._wander(self.h - 6.0, self.h - 8, self.h - 4)
            squares = {(x, round(y) + j) for x, y in enumerate(course)
                       for j in (0, 1)}
        dry = squares - self.water
        self.surface.patches.append(GroundPatch("dirt", dry, soft=True))
        self.way |= dry
        self.taken |= dry
        if self.water:
            if over := sorted(squares & self.water):
                self.cross(over[0][0], "", wide=2)
            else:
                self.cross(self.w // 3, "stepping-stones")
        for x, y in sorted(dry):
            tile = self.surface.tile_at(x, y)
            tile.feature = None

    def undergrowth(self) -> None:
        """What grows here and there on whatever is left."""
        some = _SCRUB.get(self.biome, (0.05, ("bush",)))
        for x, y, _ in list(self.surface.iter_world()):
            if self.rng.random() >= some[0] or (x, y) in self.taken:
                continue
            thing = self.rng.choice(some[1])
            if thing in ("bush", "tree", "flower"):
                self.surface.tile_at(x, y).feature = thing
                self.taken.add((x, y))
            else:
                self.put(thing, x, y, jitter=0.25)


_SCRUB: dict[Biome, tuple[float, tuple[str, ...]]] = {
    Biome.GREENLANDS: (0.04, ("flower", "flower", "bush", "tree",
                              "anthill")),
    Biome.FOREST: (0.10, ("tree", "bush", "fern", "fern", "stump",
                          "mushroom", "berry-bush")),
    Biome.HILLS: (0.05, ("bush", "small-boulder", "tree", "berry-bush")),
    Biome.MOUNTAIN: (0.06, ("small-boulder", "small-boulder", "bush",
                            "boulder", "tree")),
    Biome.MARSH: (0.08, ("reeds", "reeds", "bush", "puddle")),
    Biome.SWAMP: (0.09, ("reeds", "puddle", "dead-tree", "tree", "bush")),
    Biome.DRYLANDS: (0.04, ("bush", "small-boulder", "bones", "cactus",
                             "anthill")),
    Biome.SANDLANDS: (0.02, ("small-boulder", "bones", "bush", "cactus",
                              "cactus")),
    Biome.ICELANDS: (0.03, ("small-boulder", "tree", "boulder")),
    Biome.DEADLANDS: (0.05, ("tree", "bones", "small-boulder", "skull")),
}


# ── landforms ────────────────────────────────────────────────

def deep_wood(c: Country) -> None:
    """Trees all over but for a glade or two."""
    open_ = set()
    for _ in range(c.rng.choice((1, 2, 2))):
        open_ |= c.blob(c.anywhere(7), c.rng.uniform(4, 6.5))
    # And a thin way through, up from the entry.
    x = c.w // 2
    for y in range(c.h - 1, 2, -1):
        open_ |= {(x + i, y) for i in (-1, 0, 1)}
        x += c.rng.choice((-1, 0, 0, 1))
    everywhere = {(i, j) for i in range(c.w) for j in range(c.h)}
    c.ground("forest-floor", everywhere)
    c.grow(everywhere - open_, 0.24, trees=0.7)


def copses(c: Country) -> None:
    for _ in range(c.rng.randint(3, 6)):
        c.grow(c.blob(c.anywhere(2), c.rng.uniform(2, 4.5)), 0.55)


def wood_edge(c: Country) -> None:
    """Trees down one side, thinning out."""
    side = c.rng.choice(("west", "east", "north"))
    deep = c.rng.uniform(0.25, 0.45)
    for x in range(c.w):
        for y in range(c.h):
            t = {"west": x / c.w, "east": 1 - x / c.w,
                 "north": y / c.h}[side]
            if t < deep:
                c.grow({(x, y)}, 0.55 * (1 - t / deep) + 0.08, trees=0.7)


def pond(c: Country) -> None:
    centre = c.spot(4)
    if centre is None:
        return
    c.flood(c.blob(centre, c.rng.uniform(2.5, 4.5)))
    c.reeds(0.3 if c.biome is not Biome.ICELANDS else 0)


def pools(c: Country) -> None:
    for _ in range(c.rng.randint(4, 7)):
        c.flood(c.blob(c.anywhere(2), c.rng.uniform(1.5, 3.5)))
    c.ground("mud", c.blob(c.anywhere(6), c.rng.uniform(3, 5)))
    c.reeds(0.35)


def creeks(c: Country) -> None:
    """A slow stream that parts and comes together among the reeds."""
    top, low = 3, c.h - 8
    start = c.h * c.rng.uniform(0.25, 0.6)
    for n in range(c.rng.randint(2, 3)):
        course = [round(y) for y in c._wander(start, top, low)]
        # The first goes from side to side; the others leave it midway.
        first = 0 if not n else c.rng.randint(3, c.w // 2)
        squares = set()
        for x in range(first, c.w):
            before = course[max(first, x - 1)]
            squares |= {(x, y) for y in range(
                min(before, course[x]), max(before, course[x]) + 2 - (n > 0))}
        c.flood(squares)
        start = course[-1] if n else c.h * c.rng.uniform(0.25, 0.6)
    c.reeds(0.4)


def hummocks(c: Country) -> None:
    """Dry islets in the wet, each with a tree that likes it there."""
    tree = "mangrove" if c.biome is Biome.SWAMP else "willow"
    for _ in range(c.rng.randint(5, 8)):
        x, y = c.anywhere(4)
        c.raise_ground("knoll", (x, y), c.rng.uniform(2.1, 3.2), "grass")
        for _ in range(c.rng.randint(1, 3)):
            c.put(tree, x + c.rng.randint(-2, 2), y + c.rng.randint(-1, 1),
                  size=c.rng.uniform(1.7, 2.8), jitter=0.2)


def stilt_hut(c: Country) -> None:
    """Somebody's hut above the wet, and boards that lead to it."""
    x, y = c.w // 2, c.h - 3
    hut = (c.rng.randint(5, c.w - 6), c.rng.randint(4, max(5, c.h // 3)))
    way: list[Square] = []
    while (x, y) != (hut[0], hut[1] + 2):
        up = y - hut[1] - 2
        side = hut[0] - x
        # By stages, each up and then across.
        if way and up:
            legs = ((0, -min(up, c.rng.randint(3, 6))),
                    (side if up < 7 else max(-5, min(5, side)), 0))
        else:
            legs = ((0, -min(up, 2)), (side if not up else 0, 0))
        for dx, dy in legs:
            for _ in range(abs(dx) + abs(dy)):
                x += (dx > 0) - (dx < 0)
                y += (dy > 0) - (dy < 0)
                way.append((x, y))
    c.surface.decor.append(Decor("stilt-hut", *hut, size=3.0))
    c.taken |= {(hut[0] + i, hut[1] + j)
                for i in (-1, 0, 1) for j in (-1, 0, 1)}
    # Whatever grew there made room.
    boards = {(bx + i, by) for bx, by in way for i in (-1, 0, 1)}
    c.surface.decor = [d for d in c.surface.decor
                       if (d.x, d.y) not in boards or d.thing == "stilt-hut"]
    # One thing for each straight piece of the way.
    while way:
        run = [way.pop(0)]
        for axis in (0, 1):
            if way and way[0][axis] == run[0][axis]:
                while way and way[0][axis] == run[0][axis] and len(run) < 8:
                    run.append(way.pop(0))
                break
        else:
            axis = 1
        run.sort()
        at = run[(len(run) - 1) // 2]
        off = 0.0 if len(run) % 2 else 0.5
        c.surface.decor.append(Decor(
            "duckboard", *at, facing="south" if axis else "east",
            dx=off if axis else 0.0, dy=0.0 if axis else off,
            long=len(run)))
        c.taken |= set(run)
        for wx, wy in run:
            c.surface.tile_at(wx, wy).feature = None


def outcrop(c: Country) -> None:
    """Rocks breaking out of the ground, the biggest in the middle."""
    for _ in range(c.rng.randint(2, 4)):
        cx, cy = c.anywhere(3)
        reach = c.rng.uniform(1.8, 3.4)
        c.ground("gravel", c.blob((cx, cy), reach + 1))
        for x, y in sorted(c.blob((cx, cy), reach)):
            near = 1 - math.dist((x, y), (cx, cy)) / (reach * 1.7)
            if c.rng.random() < 0.35 + 0.4 * near:
                c.put("boulder" if c.rng.random() < 0.3 + near / 2
                      else "small-boulder", x, y, jitter=0.2,
                      size=c.rng.uniform(1.0, 1.2 + 0.9 * max(near, 0)))


def knolls(c: Country) -> None:
    """Rounded hills, or dunes where there is only sand."""
    for _ in range(c.rng.randint(2, 4)):
        c.raise_ground("knoll", c.anywhere(4), c.rng.uniform(3.5, 7.5))


def crags(c: Country) -> None:
    """Rock that stands up from the land, with stones fallen from it."""
    for _ in range(c.rng.randint(2, 3)):
        x, y = c.anywhere(4)
        reach = c.rng.uniform(3.0, 6.5)
        c.raise_ground("crag", (x, y), reach)
        for _ in range(int(reach)):
            c.put(c.rng.choice(("small-boulder", "small-boulder", "rubble",
                                "boulder")),
                  x + round(c.rng.gauss(0, reach / 2)),
                  y + round(reach * 0.75 + c.rng.uniform(0.5, 2)),
                  jitter=0.25)


def dell(c: Country) -> None:
    """A hollow in the land, with bushes in it."""
    at = c.anywhere(5)
    reach = c.rng.uniform(4.0, 6.5)
    c.raise_ground("hollow", at, reach)
    c.grow(c.blob(at, reach * 0.55), 0.14, trees=0.3)


def scree(c: Country) -> None:
    """A slide of stones down the map."""
    x = c.rng.randint(6, c.w - 7)
    squares: set[Square] = set()
    for y in range(c.h - 6):
        half = 1.5 + 3 * y / c.h
        squares |= {(x + i, y) for i in range(-int(half), int(half) + 1)
                    if c.inside((x + i, y))}
        if y % 3 == 0:
            x += c.rng.choice((-1, 0, 1))
    c.ground("gravel", squares)
    for at in sorted(squares):
        if c.rng.random() < 0.16:
            c.put(c.rng.choice(("small-boulder", "small-boulder", "boulder",
                                "rubble")), *at, jitter=0.25)


def dry_bed(c: Country) -> None:
    """Where a stream ran."""
    course = c._wander(c.h * c.rng.uniform(0.3, 0.6), 3, c.h - 9)
    squares = {(x, round(y) + j) for x, y in enumerate(course)
               for j in (-1, 0, 1)}
    c.ground("gravel" if c.biome is Biome.SANDLANDS else "sand", squares)
    for at in sorted(squares):
        if c.rng.random() < 0.10:
            c.put("small-boulder", *at, jitter=0.3)


def meadow(c: Country) -> None:
    c.ground("meadow", c.blob(c.anywhere(6), c.rng.uniform(6, 9)))
    for at in sorted(c.blob(c.anywhere(6), 5)):
        if c.rng.random() < 0.25 and at not in c.taken:
            c.surface.tile_at(*at).feature = "flower"
            c.taken.add(at)


def patchy(*kinds: str) -> Callable[[Country], None]:
    """Ground of other kinds here and there."""
    def form(c: Country) -> None:
        for _ in range(c.rng.randint(2, 4)):
            c.ground(c.rng.choice(kinds),
                     c.blob(c.anywhere(3), c.rng.uniform(3, 6)))
    return form


def oasis(c: Country) -> None:
    centre = c.spot(5, margin=1)
    if centre is None:
        return
    c.ground("grass", c.blob(centre, 6.5))
    c.flood(c.blob(centre, c.rng.uniform(2, 3.5)))
    c.grow(set(c.shore()), 0.45, trees=0.75)
    c.reeds(0.3)


def hedgerows(c: Country) -> None:
    """The hedges of fields nobody ploughs any more."""
    for _ in range(c.rng.randint(2, 3)):
        x, y = c.anywhere(5)
        flat = c.rng.random() < 0.5
        for i in range(c.rng.randint(6, 12)):
            if c.rng.random() < 0.8:
                c.grow({(x + i, y) if flat else (x, y + i)}
                       & {(a, b) for a in range(c.w) for b in range(c.h)},
                       1.0, trees=0.15)


# ── finds ────────────────────────────────────────────────────

def _holds(c: Country, *some: tuple[str, str]) -> Holds:
    return (c.rng.choice(some),)


def cold_camp(c: Country) -> None:
    at = c.spot(2)
    if at is None:
        return
    x, y = at
    c.ground("dirt", c.blob(at, 2.4))
    c.put("cold-campfire", x, y, size=1.6)
    c.put("logs", x - 2, y, facing="east")
    c.put("stump", x + 1, y - 2)
    c.put("sack", x + 2, y + 1, holds=_holds(
        c, ("rations", ""), ("rope", ""), ("lamp_oil", ""), ("gold", "2d6")))


def lost_traveller(c: Country) -> None:
    at = c.spot(1)
    if at is None:
        return
    x, y = at
    c.put("bones", x, y, holds=_holds(
        c, ("gold", "3d6"), ("dagger", ""), ("potion_healing", ""),
        ("holy_symbol", "")))
    c.put("skull", x + 1, y, jitter=0.2)
    if c.rng.random() < 0.5:
        c.put("sack", x - 1, y + 1, holds=_holds(
            c, ("rations", ""), ("rope", ""), ("chalk", "")))


def lone_grave(c: Country) -> None:
    at = c.spot(1)
    if at is None:
        return
    x, y = at
    for i in range(c.rng.choice((1, 1, 2, 3))):
        c.put("grave-mound", x + 2 * i, y)
        c.put(c.rng.choice(("grave-cross", "gravestone")), x + 2 * i, y - 1)
    c.surface.tile_at(x, y).buried = [c.rng.choice(
        ("gold", "ring_protection", "holy_symbol", "gem_garnet"))]


def broken_cart(c: Country) -> None:
    at = c.spot(2)
    if at is None:
        return
    x, y = at
    c.put("cart", x, y, size=1.8, turn=c.rng.randint(-35, 35),
          facing=c.rng.choice(("east", "west")))
    c.put("crate", x + 2, y + 1, holds=_holds(
        c, ("rations", ""), ("gold", "2d8"), ("bread", "")))
    c.put("barrel", x - 2, y)
    if c.rng.random() < 0.5:
        c.put("bones", x + 1, y + 2, jitter=0.2)


def wild_bees(c: Country) -> None:
    at = c.spot(1)
    if at is None:
        return
    c.put("beehive", *at)
    c.grow(c.blob(at, 2), 0.3, trees=0.8)
    for near in sorted(c.blob(at, 3)):
        if c.rng.random() < 0.3:
            c.put("flowers", *near, jitter=0.25)


def patch_of(thing: str, count: int) -> Callable[[Country], None]:
    def find(c: Country) -> None:
        at = c.spot(1)
        if at is None:
            return
        for near in c.rng.sample(squares := sorted(c.blob(at, 2.4)),
                                 min(count, len(squares))):
            c.put(thing, *near, jitter=0.25)
    return find


def old_stones(c: Country) -> None:
    """A ring of stones, older than any road."""
    at = c.spot(3)
    if at is None:
        return
    x, y = at
    c.put(c.rng.choice(("rune-stone", "monolith", "cairn", "obelisk")),
          x, y, size=1.3)
    for i, j in ((-3, 0), (-2, -2), (0, -3), (2, -2), (3, 0), (2, 2),
                 (-2, 2)):
        if c.rng.random() < 0.75:
            c.put("boulder", x + i, y + j, jitter=0.15, size=1.1)


def fallen_shrine(c: Country) -> None:
    at = c.spot(2)
    if at is None:
        return
    x, y = at
    c.ground("cobbled-dirt", c.blob(at, 2.8))
    c.put(c.rng.choice(("idol", "altar", "statue")), x, y - 1)
    for i, j in ((-2, -1), (2, -1), (-2, 1), (2, 1)):
        c.put(c.rng.choice(("pillar", "rubble", "rubble")), x + i, y + j)


def big_nest(c: Country) -> None:
    at = c.spot(1)
    if at is None:
        return
    x, y = at
    c.put("nest", x, y, size=2.0)
    c.put("eggs", x + 1, y + 1)
    for near in sorted(c.blob(at, 2.6)):
        if c.rng.random() < 0.15:
            c.put("bones", *near, jitter=0.25)


def woodcutters(c: Country) -> None:
    at = c.spot(2)
    if at is None:
        return
    x, y = at
    c.put("woodpile", x, y, long=2, dx=0.5)
    c.put("logs", x - 2, y + 1, size=1.4)
    for near in sorted(c.blob(at, 4)):
        if c.rng.random() < 0.18:
            c.put("stump", *near, jitter=0.2)


def sheepfold(c: Country) -> None:
    at = c.spot(4, margin=1)
    if at is None:
        return
    x, y = at
    wide = c.rng.choice((5, 6))
    for thing, dx, dy, facing, long in (
        ("stone-wall", 0, -3, "", wide), ("stone-wall", -3, 0, "east", 5),
        ("stone-wall", 3, 0, "east", 5),
    ):
        even = long % 2 == 0
        c.surface.decor.append(Decor(
            thing, x + dx, y + dy, facing=facing, long=long,
            dx=-0.5 if even and not facing else 0.0))
    c.taken |= {(x + i, y + j) for i in range(-3, 4) for j in (-3,)} | {
        (x + i, y + j) for i in (-3, 3) for j in range(-3, 4)}
    for _ in range(c.rng.randint(0, 4)):
        c.put(c.rng.choice(("sheep", "sheep", "sheep", "lamb", "black-sheep")),
              x + c.rng.randint(-2, 2), y + c.rng.randint(-2, 2),
              facing=c.rng.choice(("east", "west", "south")))
    c.put("trough", x, y - 2, long=2, dx=0.5)


def old_battle(c: Country) -> None:
    at = c.spot(2)
    if at is None:
        return
    for near in sorted(c.blob(at, 5)):
        if c.rng.random() < 0.16:
            c.put(c.rng.choice(("bones", "bones", "skull", "stakes")),
                  *near, jitter=0.25)
    c.put("banner", at[0], at[1], turn=c.rng.randint(-30, 30))
    c.surface.tile_at(*at).buried = [c.rng.choice(
        ("shield", "sword", "gold", "helmet"))]


def pit_trap(c: Country) -> None:
    """A hunter's pit, found because something fell in it."""
    at = c.spot(1)
    if at is None:
        return
    c.put("spiked-pit", *at)
    c.put("bones", at[0] + 1, at[1], jitter=0.2)


def standing_ice(c: Country) -> None:
    for _ in range(2):
        at = c.spot(1)
        if at is None:
            return
        for near in sorted(c.blob(at, 1.8)):
            if c.rng.random() < 0.4:
                c.put("crystal", *near, jitter=0.2,
                      size=c.rng.uniform(0.9, 1.5))


def giant_ribs(c: Country) -> None:
    """The skeleton of something that was very big."""
    at = c.spot(1)
    if at is not None:
        lay_bones(c, at, (8.0, 7.0, 6.0, 5.0))


def webbed_hollow(c: Country) -> None:
    """A few trees that nobody goes near."""
    at = c.spot(3)
    if at is None:
        return
    c.taken.add(at)
    web_wood(c, at, 4, c.rng.randint(3, 5))
    hang_webs(c, at, c.rng.randint(2, 4), 2)
    if c.rng.random() < 0.6:
        c.put("cocoon", at[0], at[1] + 1, turn=c.rng.uniform(-50, 50))


def landing(c: Country) -> None:
    """Somebody fishes here."""
    shore = [(x, y) for x, y in c.shore() if (x, y - 1) in c.water
             and (x, y - 2) in c.water and c.inside((x, y), 2)
             and not c.by_bridge(x, y, 3)]
    if not shore:
        return
    x, y = c.rng.choice(shore)
    c.surface.decor.append(Decor("jetty", x, y - 1, facing="south", deep=3))
    c.taken |= {(x, y), (x, y + 1)}
    if (x + 1, y - 1) in c.water:
        c.surface.decor.append(Decor("boat", x + 1, y - 1, size=1.8))
    c.put("fishing-net", x + 1, y + 1)
    c.put("basket", x - 1, y + 1)


def brambles(c: Country) -> None:
    """Bushes with berries on them."""
    at = c.spot(1)
    if at is None:
        return
    for near in sorted(c.blob(at, 2.6)):
        if c.rng.random() < 0.55:
            c.put("berry-bush", *near, jitter=0.2, size=1.2)


def great_figure(kind: str, pressed: bool = False, share: float = 1.0,
                 ) -> Callable[[Country], None]:
    """A horse or a giant with the turf cut away to ``kind``; or rings
    pressed into the grass."""
    def find(c: Country) -> None:
        from nhc.sites.figures import CUT, PRESSED, turf
        if c.rng.random() < share:
            turf(kind, PRESSED if pressed else CUT)(c)
    return find


mushrooms = patch_of("mushroom", 8)
herbs = patch_of("flowers", 9)

LANDFORMS_OF: dict[Biome, tuple[Callable[[Country], None], ...]] = {
    Biome.GREENLANDS: (copses, meadow, hedgerows, pond, wood_edge, knolls,
                       dell),
    Biome.FOREST: (deep_wood, deep_wood, copses, wood_edge, pond, outcrop,
                   dell, crags),
    Biome.HILLS: (knolls, knolls, crags, dell, outcrop, copses,
                  patchy("heath", "meadow"), pond, wood_edge, scree),
    Biome.MOUNTAIN: (crags, crags, crags, scree, outcrop, pond,
                     patchy("gravel", "old-snow"), copses),
    Biome.MARSH: (creeks, creeks, hummocks, hummocks, pools, copses, patchy("mud", "grass"), pond),
    Biome.SWAMP: (creeks, hummocks, hummocks, pools, deep_wood, patchy("mud", "forest-floor"), copses),
    Biome.DRYLANDS: (crags, knolls, dry_bed, outcrop, patchy("dirt", "sand"),
                     copses),
    Biome.SANDLANDS: (knolls, knolls, oasis, dry_bed, outcrop, patchy("dirt",
                      "gravel")),
    Biome.ICELANDS: (crags, knolls, outcrop, pond, copses, patchy("heath",
                     "gravel"), wood_edge),
    Biome.DEADLANDS: (crags, dell, copses, patchy("mud", "gravel"), outcrop,
                      dry_bed),
}

FINDS_OF: dict[Biome, tuple[Callable[[Country], None], ...]] = {
    Biome.GREENLANDS: (brambles, cold_camp, wild_bees, herbs, lone_grave,
                       broken_cart, sheepfold, old_stones,
                       great_figure("wheat", pressed=True),
                       old_homestead, picnic, struck_tree, old_wall, ant_city,
                       game_trail, trail_of_goods),
    Biome.FOREST: (brambles, cold_camp, wild_bees, mushrooms, herbs,
                   woodcutters, old_stones, pit_trap, lost_traveller,
                   fallen_shrine, webbed_hollow,
                   fallen_giant, struck_tree, game_trail, carcass,
                   trail_of_goods, old_homestead),
    Biome.HILLS: (brambles, sheepfold, cold_camp, old_stones, lone_grave,
                  herbs, lost_traveller, big_nest, great_figure("chalk"),
                  lookout, old_wall, old_homestead, carcass, game_trail,
                  picnic, duel),
    Biome.MOUNTAIN: (big_nest, lost_traveller, old_stones, cold_camp,
                     fallen_shrine,
                     lookout, carcass, old_wall, trail_of_goods, duel),
    Biome.MARSH: (stilt_hut, lost_traveller, herbs, mushrooms, fallen_shrine,
                  broken_cart, lone_grave,
                  fallen_giant, trail_of_goods, carcass, old_wall),
    Biome.SWAMP: (stilt_hut, lost_traveller, mushrooms, lone_grave,
                  fallen_shrine, pit_trap, webbed_hollow,
                  fallen_giant, struck_tree, carcass, trail_of_goods),
    Biome.DRYLANDS: (broken_cart, cold_camp, lost_traveller, giant_ribs,
                     old_stones, great_figure("sand", share=0.5),
                     ant_city, carcass, duel, old_homestead, lookout,
                     trail_of_goods),
    Biome.SANDLANDS: (giant_ribs, lost_traveller, fallen_shrine, broken_cart,
                      lone_grave, great_figure("gravel", share=0.4),
                      carcass, old_wall, trail_of_goods, duel),
    Biome.ICELANDS: (standing_ice, lost_traveller, cold_camp, giant_ribs,
                     old_stones,
                     ice_fishing, carcass, trail_of_goods, lookout),
    Biome.DEADLANDS: (old_battle, lone_grave, giant_ribs, fallen_shrine,
                      lost_traveller,
                      duel, struck_tree, old_wall, carcass, old_homestead),
}
