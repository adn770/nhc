"""What the animals do each turn (``nhc/entities/beasts.py``).

Every one looks no further than a few squares about it: herds keep
together and graze, fowl scatter from under one's feet, ducks and frogs
make for the water, wild ones run from the hero, a fox goes for the
hens, and a dog barks at what lies in wait. Whatever they like to eat
draws them, and a dog or a cat goes with whoever fed it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from nhc.core.actions._helpers import _msg
from nhc.core.events import Event, MessageEvent
from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.model import Level, Terrain
from nhc.dungeon.placing import covered
from nhc.entities.beasts import HABITS, MANY, Habit, at_home_on
from nhc.entities.components import Beast, Position
from nhc.rendering.things import THINGS
from nhc.utils.rng import get_rng
from nhc.utils.spatial import chebyshev

if TYPE_CHECKING:
    from nhc.core.ecs import World

Square = tuple[int, int]

REACH = 14          # squares from the hero where they are about at all
NOSE = 5            # how far they smell something to eat
WET = ("rain", "storm", "blizzard")     # what sends them under a tree
DREAD = 5           # how near a monster may come
PREY_SIGHT = 9      # how far a fox sees a hen
HEARING = 9         # how far a dog hears a monster
LOUD = 10           # and how far a goose is heard
STRAGGLING = 3      # squares from the rest of the herd
PETS = frozenset({"dog", "cat"})
DROWSY = 0.2        # of what it stirs by day, at night
THIRST = 0.12       # how often one thinks of drinking
WELLS = frozenset({"trough", "well"})
STEPS = tuple((i, j) for j in (-1, 0, 1) for i in (-1, 0, 1) if i or j)
# Which way each step looks, clockwise from the south.
_LOOKS = {(0, 1): 0.0, (-1, 1): 45.0, (-1, 0): 90.0, (-1, -1): 135.0,
          (0, -1): 180.0, (1, -1): 225.0, (1, 0): 270.0, (1, 1): 315.0}


def stir(world: "World", level: Level, player_id: int) -> list[Event]:
    """Give every animal near the hero its turn."""
    hero = world.get_component(player_id, "Position")
    if hero is None:
        return []
    _catch_up(world, level, hero)
    near = [eid for eid, _, at in world.query("Beast", "Position")
            if at.level_id == level.id
            and chebyshev(hero.x, hero.y, at.x, at.y) <= REACH]
    if not near:
        return []
    scene = _Scene(world, level, (hero.x, hero.y), player_id)
    for eid in near:
        beast = world.get_component(eid, "Beast")
        if beast is not None:       # a fox may have had it
            _Turn(scene, eid, beast).take()
    return scene.events


def _catch_up(world: "World", level: Level, hero: Position) -> None:
    """Those the hero has fed come along, wherever it goes."""
    late = [at for _, beast, at in world.query("Beast", "Position")
            if beast.fed and at.level_id != level.id]
    if not late:
        return
    busy = {(at.x, at.y) for _, _, at in world.query(
        "BlocksMovement", "Position") if at.level_id == level.id}
    for at in late:
        for i, j in STEPS:
            spot = hero.x + i, hero.y + j
            tile = level.tile_at(*spot)
            if (tile is None or not tile.walkable or tile.feature
                    or tile.terrain is Terrain.WATER or spot in busy
                    or edge_blocks_movement(
                        level, (hero.x, hero.y), spot)):
                continue
            at.x, at.y, at.level_id = *spot, level.id
            busy.add(spot)
            break


class _Scene:
    """What there is about, the same for all of them this turn."""

    def __init__(self, world: "World", level: Level, hero: Square,
                 player_id: int) -> None:
        self.world, self.level, self.hero = world, level, hero
        self.events: list[Event] = []
        here = level.id
        self.busy = {hero} | {
            (at.x, at.y) for _, _, at in world.query(
                "BlocksMovement", "Position") if at.level_id == here} | {
            (at.x, at.y) for _, _, at in world.query(
                "Henchman", "Position") if at.level_id == here}
        # A fence keeps them in, even where one could get over it.
        self.solid = {s for d in level.decor if THINGS[d.thing].solid
                      for s in covered(d)}
        self.water = {s for d in level.decor if d.thing in WELLS
                      for s in covered(d)}
        hour = getattr(world.time_of_day, "name", "")
        self.night, self.morning = hour == "NIGHT", hour == "MORNING"
        self.wet = getattr(world, "weather", "") in WET
        from nhc.ai.behavior import PEACEFUL_BEHAVIORS
        self.foes = [
            (eid, ai, (at.x, at.y))
            for eid, ai, at in world.query("AI", "Position")
            if at.level_id == here and ai.behavior != "henchman"
            and ai.behavior not in PEACEFUL_BEHAVIORS
            and not world.has_component(eid, "Henchman")]
        self.food = [
            (eid, item.item_id, (at.x, at.y))
            for eid, item, at in world.query("RegistryId", "Position")
            if at.level_id == here]

    def beasts(self) -> list[tuple[int, Beast, Square]]:
        return [(eid, b, (at.x, at.y)) for eid, b, at in self.world.query(
            "Beast", "Position") if at.level_id == self.level.id]

    def say(self, key: str, who: int, **words: object) -> None:
        """Tell of something, if the hero sees who did it."""
        beast = self.world.get_component(who, "Beast")
        at = self.world.get_component(who, "Position")
        tile = self.level.tile_at(at.x, at.y)
        if tile is not None and tile.visible and beast.thing not in MANY:
            self.events.append(MessageEvent(
                text=_msg(f"fauna.{key}", self.world, actor=who, **words)))

    def noise(self, at: Square) -> None:
        """Those who mean the hero ill come to see what it was."""
        for _, ai, there in self.foes:
            if chebyshev(*at, *there) <= LOUD:
                ai.heard = at


class _Turn:
    """One animal's turn."""

    def __init__(self, scene: _Scene, eid: int, beast: Beast) -> None:
        self.scene, self.eid, self.beast = scene, eid, beast
        self.habit: Habit = HABITS[beast.thing]
        self.pos: Position = scene.world.get_component(eid, "Position")
        self.rng = get_rng()

    @property
    def at(self) -> Square:
        return self.pos.x, self.pos.y

    def away(self, other: Square) -> int:
        return chebyshev(*self.at, *other)

    def take(self) -> None:
        if self.flees() or self.eats():
            return
        # The herd lies down at night, and the fowl roost.
        asleep = self.scene.night and self.habit.way in ("herd", "fowl")
        special = None if asleep else getattr(self, f"as_{self.habit.way}", None)
        if self.crows():
            return
        if self.shelters():
            return
        if special is not None and special():
            return
        if self.drinks():
            return
        drowsy = (DROWSY if self.scene.night and not self.habit.nocturnal
                  else 1.0)
        if self.rng.random() < self.habit.stir * drowsy:
            self.step(lambda s: 0.0)
        elif self.rng.random() < 0.08:
            self.beast.turn = self.rng.choice(tuple(_LOOKS.values()))

    # ── getting about ────────────────────────────────────────

    def _fits(self, to: Square, far: bool) -> bool:
        level, tile = self.scene.level, self.scene.level.tile_at(*to)
        if tile is None or not tile.walkable or tile.feature:
            return False
        if not at_home_on(self.habit, tile):
            return False
        if to in self.scene.solid or to in self.scene.busy:
            return False
        home = self.beast.home_x, self.beast.home_y
        # One that is too far already may come no further.
        if not far and chebyshev(*to, *home) > max(
                self.habit.roam, self.away(home) - 1):
            return False
        return not edge_blocks_movement(level, self.at, to)

    def steps(self, far: bool = False) -> list[Square]:
        x, y = self.at
        found = []
        for i, j in STEPS:
            if not self._fits((x + i, y + j), far):
                continue
            # Nothing slips out between two posts of a fence.
            if i and j and {(x + i, y), (x, y + j)} & self.scene.solid:
                continue
            found.append((x + i, y + j))
        return found

    def step(self, worth: Callable[[Square], float],
             far: bool = False) -> bool:
        """Go to the best square beside it, for how much each is worth."""
        ways = self.steps(far)
        if not ways:
            return False
        self.go(max(ways, key=lambda s: (worth(s), self.rng.random())))
        return True

    def go(self, to: Square) -> None:
        x, y = self.at
        self.beast.turn = _LOOKS[to[0] - x, to[1] - y]
        self.scene.busy.discard((x, y))
        self.scene.busy.add(to)
        self.pos.x, self.pos.y = to

    def towards(self, to: Square, far: bool = False) -> bool:
        """A step nearer, if there is one."""
        here = self.away(to)
        nearer = [s for s in self.steps(far) if chebyshev(*s, *to) < here]
        if not nearer:
            return False
        self.go(min(nearer, key=lambda s: (
            (s[0] - to[0]) ** 2 + (s[1] - to[1]) ** 2, s)))
        return True

    def vanish(self, key: str) -> None:
        self.scene.say(key, self.eid)
        self.scene.busy.discard(self.at)
        self.scene.world.destroy_entity(self.eid)

    # ── what any of them does ────────────────────────────────

    def scares(self) -> Square | None:
        """Where the nearest thing to run from is."""
        fears = [at for _, _, at in self.scene.foes if self.away(at) <= DREAD]
        habit, hero = self.habit, self.scene.hero
        if self.beast.fright > 0:
            self.beast.fright -= 1
            fears.append(hero)
        if habit.wary and not self.beast.fed and self.away(hero) <= habit.wary:
            # One can go gently among the fowl.
            if habit.way not in ("fowl", "pond") or self.rng.random() < 0.6:
                fears.append(hero)
        fears += [at for _, b, at in self.scene.beasts()
                  if self.beast.thing in HABITS[b.thing].hunts
                  and self.away(at) <= 3]
        if self.beast.thing == "fox":
            fears += [at for _, b, at in self.scene.beasts()
                      if b.thing == "dog" and self.away(at) <= DREAD]
        return min(fears, key=self.away, default=None)

    def flees(self) -> bool:
        fear = self.scares()
        if fear is None:
            return False
        habit = self.habit
        if habit.leaves == "wings":
            self.vanish("flies")
            return True
        if habit.leaves == "tree" and self.beside_a_tree():
            self.vanish("climbs")
            return True
        if habit.leaves == "hole" and self.beside_a_wall():
            self.vanish("hides")
            return True
        tame = not habit.leaves
        for _ in range(habit.stride):
            if habit.leaves == "edge" and self.at_the_edge():
                self.vanish("gone")
                return True

            def worth(s: Square) -> float:
                far = (s[0] - fear[0]) ** 2 + (s[1] - fear[1]) ** 2
                tile = self.scene.level.tile_at(*s)
                wet = habit.way == "pond" and tile.terrain is Terrain.WATER
                return far + (6 if wet else 0)
            if not self.step(worth, far=not tame):
                break
        return True

    def beside_a_tree(self) -> bool:
        x, y = self.at
        return any(
            (tile := self.scene.level.tile_at(x + i, y + j)) is not None
            and tile.feature == "tree" for i, j in STEPS)

    def beside_a_wall(self) -> bool:
        x, y = self.at
        level = self.scene.level
        return any(
            (tile := level.tile_at(x + i, y + j)) is None or not tile.walkable
            for i, j in STEPS)

    def at_the_edge(self) -> bool:
        x, y = self.at
        level = self.scene.level
        return any(level.tile_at(x + i, y + j) is None for i, j in STEPS)

    def eats(self) -> bool:
        """Go for food that lies about, and eat it."""
        meals = [(self.away(at), eid, at) for eid, item, at in self.scene.food
                 if item in self.habit.eats and self.away(at) <= NOSE]
        if not meals:
            return False
        far, meal, at = min(meals)
        if far > 1:
            return self.towards(at, far=True)
        what = self.scene.world.get_component(meal, "Description").name
        self.scene.say("eats", self.eid, item=what)
        self.scene.food = [f for f in self.scene.food if f[0] != meal]
        self.scene.world.destroy_entity(meal)
        if self.beast.thing in PETS and not self.beast.fed and (
                self.away(self.scene.hero) <= NOSE):
            self.beast.fed = True
            self.scene.say("befriended", self.eid)
        return True

    def crows(self) -> bool:
        """A cock, once every morning."""
        beast = self.beast
        if beast.thing != "rooster":
            return False
        if not self.scene.morning:
            beast.told = False
            return False
        if beast.told or self.rng.random() > 0.1:
            return False
        beast.told = True
        self.scene.say("crows", self.eid)
        return True

    def drinks(self) -> bool:
        """At a trough or by the water, now and then."""
        if self.habit.way != "herd" or self.scene.night or (
                self.rng.random() > THIRST):
            return False
        x, y = self.at
        water = self.scene.water | {
            (x + i, y + j) for i, j in STEPS
            if (t := self.scene.level.tile_at(x + i, y + j)) is not None
            and t.terrain is Terrain.WATER}
        near = min(water, key=self.away, default=None)
        if near is None or self.away(near) > NOSE:
            return False
        if self.away(near) > 1:
            return self.towards(near)
        self.beast.turn = _look(self.at, near)
        if not self.beast.told:
            self.beast.told = True
            self.scene.say("drinks", self.eid)
        return True

    def shelters(self) -> bool:
        """Under a tree, while it rains; the fowl of a pond like it."""
        if (not self.scene.wet or self.habit.way in ("pond", "bat")
                or self.beast.fed):
            return False
        if self.beside_a_tree():
            return self.rng.random() < 0.9
        x, y = self.at
        level = self.scene.level
        trees = [(x + i, y + j) for i in range(-NOSE, NOSE + 1)
                 for j in range(-NOSE, NOSE + 1)
                 if (t := level.tile_at(x + i, y + j)) is not None
                 and t.feature == "tree"]
        return bool(trees) and self.towards(min(trees, key=self.away))

    # ── and each in its way ──────────────────────────────────

    def as_herd(self) -> bool:
        kin = [at for eid, b, at in self.scene.beasts()
               if eid != self.eid and HABITS[b.thing].way == "herd"
               and self.away(at) <= 12]
        if not kin or self.rng.random() > 0.3:
            return False
        middle = (round(sum(x for x, _ in kin) / len(kin)),
                  round(sum(y for _, y in kin) / len(kin)))
        return self.away(middle) > STRAGGLING and self.towards(middle)

    def as_pond(self) -> bool:
        if self.beast.thing == "goose" and not self.beast.told and (
                self.away(self.scene.hero) <= 3):
            self.beast.told = True
            self.scene.say("honks", self.eid)
            self.scene.noise(self.at)
            return True
        x, y = self.at
        level = self.scene.level
        if level.tile_at(x, y).terrain is Terrain.WATER or (
                self.rng.random() > 0.2):
            return False
        water = [(x + i, y + j) for i in range(-6, 7) for j in range(-6, 7)
                 if (t := level.tile_at(x + i, y + j)) is not None
                 and t.terrain is Terrain.WATER]
        return bool(water) and self.towards(min(water, key=self.away))

    def warns(self, key: str) -> bool:
        """Once, of something that the hero does not see."""
        scene, beast = self.scene, self.beast
        hidden = [at for _, _, at in scene.foes if self.away(at) <= HEARING
                  and not scene.level.tile_at(*at).visible]
        if hidden and not beast.told and (
                self.away(scene.hero) <= HEARING):
            beast.told = True
            at = min(hidden, key=self.away)
            beast.turn = _look(self.at, at)
            scene.say(key, self.eid)
            return True
        return False

    def as_dog(self) -> bool:
        return self.warns("barks") or self.goes_along(
            1.0 if self.beast.fed else 0.35)

    def as_owl(self) -> bool:
        return self.warns("hoots") or self.hunts()

    def as_bat(self) -> bool:
        """Here and there, twice as fast as anybody walks."""
        for _ in range(self.habit.stride):
            self.step(lambda s: 0.0)
        return True

    def as_cat(self) -> bool:
        return self.hunts() or self.goes_along(
            0.8 if self.beast.fed else 0.05)

    def goes_along(self, keen: float) -> bool:
        """With the hero, but not under foot."""
        far = self.away(self.scene.hero)
        near = 2 if self.beast.fed else 6
        if far <= 1 or not self.beast.fed and far > near:
            return False
        if self.rng.random() > keen:
            return False
        for _ in range(2 if self.beast.fed and far > 3 else 1):
            if not self.towards(self.scene.hero, far=self.beast.fed):
                return False
        return True

    def as_fox(self) -> bool:
        return self.hunts()

    def hunts(self) -> bool:
        """Go for what it likes to catch; one is enough."""
        prey = [(self.away(at), eid, at) for eid, b, at in self.scene.beasts()
                if b.thing in self.habit.hunts and self.away(at) <= PREY_SIGHT]
        if not prey or self.beast.told:
            return False
        far, victim, at = min(prey)
        if far > 1:
            return self.towards(at, far=True)
        self.beast.told = True
        self.scene.say("snatches", self.eid, target=victim)
        self.scene.busy.discard(at)
        self.scene.world.destroy_entity(victim)
        return True


def _look(a: Square, b: Square) -> float:
    """The turn that faces ``b`` from ``a``."""
    def sign(n: int) -> int:
        return (n > 0) - (n < 0)
    return _LOOKS.get((sign(b[0] - a[0]), sign(b[1] - a[1])), 0.0)
