"""What only happens at night: falling stars, lights that lead whoever
follows them to something, or into the mire, and those who sleep by
day."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING

from nhc.dungeon.model import Terrain
from nhc.entities.beasts import parts_of
from nhc.entities.components import LootTable, Position, StatusEffect
from nhc.hexcrawl.model import Biome
from nhc.hexcrawl.weather import Sky, Weather
from nhc.i18n import t
from nhc.rules.combat import heal
from nhc.rules.loot import generate_loot
from nhc.sites._lights import lamps_in
from nhc.utils.rng import d20, get_rng
from nhc.utils.spatial import DIRECTIONS, chebyshev

if TYPE_CHECKING:
    from nhc.core.game import Game
    from nhc.dungeon.model import Level

Square = tuple[int, int]

#: One turn in so many, on a clear night, a star falls.
STARS = 45
WISH_TURNS = 20
#: And in one turn of so many a light comes, where there are any.
WISPS = 10
WISP_LANDS = frozenset({Biome.MARSH, Biome.SWAMP, Biome.DEADLANDS})
#: It waits till one is this near, and then goes on by two squares.
SHY = 3
STRIDE = 2
#: Turns that it burns without anybody coming nearer.
PATIENCE = 40
WAY = range(8, 19)
STUCK = 4
#: One light in three means ill.
MIRE = 3
HOARD = [("gold", 1.0, "4d6"), ("gem_sapphire", 0.3), ("gem_opal", 0.2),
         ("potion_healing", 0.3), ("ring_elements", 0.05)]


#: These come when it gets dark, and are gone by the morning.
VISITORS = frozenset({"owl", "pipistrelle"})
BARREN = frozenset({Biome.ICELANDS, Biome.DEADLANDS, Biome.SANDLANDS})
BAD_NIGHTS = frozenset({Weather.RAIN, Weather.STORM, Weather.SNOW,
                        Weather.BLIZZARD})
NOT_IN_ONES_FACE = 4


@dataclass
class Wisp:
    """A light over the bog, on its way to somewhere."""

    level: str
    way: list[Square]           # what is left of it, where it is first
    ill: bool
    patience: int = PATIENCE

    @property
    def at(self) -> Square:
        return self.way[0]


def tick_night(game: "Game") -> None:
    sky = game.sky()
    if sky is None or not sky.dark:
        game.wisp = game.wish = None
        if sky is not None:
            _to_bed(game)
        return
    _visitors(game, sky)
    _stars(game, sky)
    _lights(game, sky)


def _here(game: "Game") -> Square:
    pos = game.world.get_component(game.player_id, "Position")
    return pos.x, pos.y


def _status(game: "Game") -> StatusEffect:
    status = game.world.get_component(game.player_id, "StatusEffect")
    if status is None:
        status = StatusEffect()
        game.world.add_component(game.player_id, "StatusEffect", status)
    return status


# ── the stars ────────────────────────────────────────────────

def _stars(game: "Game", sky: Sky) -> None:
    """Who stands still the turn after a star falls has made a wish."""
    seen_from = getattr(game, "wish", None)
    game.wish = None
    if seen_from is not None:
        if seen_from != (game.level.id, *_here(game)):
            return
        health = game.world.get_component(game.player_id, "Health")
        if health.current < health.maximum:
            heal(health, health.maximum)
            game.renderer.add_message(t("sky.wish_healed"))
        else:
            status = _status(game)
            status.blessed = max(status.blessed, WISH_TURNS)
            game.renderer.add_message(t("sky.wish_blessed"))
    elif sky.weather is Weather.CLEAR and not get_rng().randrange(STARS):
        game.wish = game.level.id, *_here(game)
        game.renderer.add_message(t("sky.star_falls"))


# ── the lights ───────────────────────────────────────────────

def _lights(game: "Game", sky: Sky) -> None:
    wisp = getattr(game, "wisp", None)
    if wisp is not None and wisp.level != game.level.id:
        wisp = game.wisp = None
    if wisp is None:
        _kindle(game, sky)
        return
    hero = _here(game)
    if chebyshev(*wisp.at, *hero) > SHY:
        wisp.patience -= 1
        if wisp.patience <= 0:
            _out(game, "sky.wisp_goes")
        return
    wisp.patience = PATIENCE
    if len(wisp.way) > 1:
        del wisp.way[:min(STRIDE, len(wisp.way) - 1)]
        return
    # At the end of its way it lets one come up to it.
    if chebyshev(*wisp.at, *hero) > 1:
        return
    if wisp.ill:
        status = _status(game)
        status.webbed = max(status.webbed, STUCK)
        _out(game, "sky.wisp_mire")
        return
    generate_loot(game.world, LootTable(entries=HOARD), *hero,
                  game.level.id)
    _out(game, "sky.wisp_hoard")


def _out(game: "Game", key: str) -> None:
    game.wisp = None
    game.renderer.add_message(t(key))


def _kindle(game: "Game", sky: Sky) -> None:
    """One light a night at each place, some steps away."""
    if sky.biome not in WISP_LANDS or sky.weather is Weather.STORM:
        return
    night = game.level.id, game.hex_world.day
    if getattr(game, "wisp_night", None) == night:
        return
    if get_rng().randrange(WISPS):
        return
    game.wisp_night = night
    hero = _here(game)
    ways = _ways(game.level, hero)
    ends = sorted(s for s, way in ways.items() if len(way) - 1 in WAY)
    if not ends:
        return
    # It is first seen a little ahead on the way.
    way = ways[get_rng().choice(ends)][SHY + 2:]
    game.wisp = Wisp(game.level.id, way, d20() % MIRE == 0)
    game.renderer.add_message(t("sky.wisp_comes"))


# ── those who sleep by day ───────────────────────────────────

def _of_the_night(game: "Game") -> list[int]:
    return [eid for eid, beast, at in game.world.query("Beast", "Position")
            if beast.thing in VISITORS and at.level_id == game.level.id]


def _to_bed(game: "Game") -> None:
    for eid in _of_the_night(game):
        game.world.destroy_entity(eid)


def _visitors(game: "Game", sky: Sky) -> None:
    """Once a night at each place: bats, about a lamp if there is one,
    and an owl by a tree."""
    night = game.level.id, game.hex_world.day
    if getattr(game, "visited_night", None) == night:
        return
    game.visited_night = night
    if (sky.biome in BARREN or sky.weather in BAD_NIGHTS
            or _of_the_night(game)):
        return
    hero, rng = _here(game), get_rng()
    ways = sorted(s for s, way in _ways(game.level, hero).items()
                  if len(way) - 1 >= NOT_IN_ONES_FACE)
    busy = {(at.x, at.y) for _, _, at in game.world.query(
        "BlocksMovement", "Position") if at.level_id == game.level.id}
    free = [s for s in ways if s not in busy and game.level.tile_at(
        *s).terrain is not Terrain.WATER]
    if free and rng.randrange(3):
        lamps = [(x, y) for x, y, _ in lamps_in(game.level)]
        middle = min(lamps, key=lambda s: chebyshev(*s, *hero), default=None)
        if middle is None or chebyshev(*middle, *hero) > WAY[-1]:
            middle = rng.choice(free)
        near = [s for s in free if chebyshev(*s, *middle) <= 3]
        for at in rng.sample(near, min(len(near), rng.randint(2, 4))):
            _arrive(game, "pipistrelle", at)
            free.remove(at)
    trees = [s for s in free if any(
        (tile := game.level.tile_at(s[0] + i, s[1] + j)) is not None
        and tile.feature == "tree" for i, j in DIRECTIONS.values())]
    if trees and rng.randrange(2):
        _arrive(game, "owl", rng.choice(trees))


def _arrive(game: "Game", thing: str, at: Square) -> None:
    game.world.create_entity({
        **parts_of(thing, turn=get_rng().choice((0.0, 45.0, 315.0)), at=at),
        "Position": Position(*at, game.level.id)})


def _ways(level: "Level", start: Square) -> dict[Square, list[Square]]:
    """The way from a square to each that is not too far from it."""
    from nhc.dungeon.placing import covered
    from nhc.rendering.things import THINGS
    solid = {s for d in level.decor if THINGS[d.thing].solid
             for s in covered(d)}
    ways: dict[Square, list[Square]] = {start: [start]}
    queue = deque([start])
    while queue:
        at = queue.popleft()
        if len(ways[at]) > WAY[-1]:
            continue
        for i, j in DIRECTIONS.values():
            to = at[0] + i, at[1] + j
            tile = level.tile_at(*to)
            if (to in ways or to in solid or tile is None
                    or not tile.walkable or tile.feature):
                continue
            ways[to] = [*ways[at], to]
            queue.append(to)
    return ways
