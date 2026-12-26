"""Animals: stroke one, milk it, get past it, feed it or hunt it."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nhc.core.actions._base import Action
from nhc.core.actions._helpers import _entity_name, _msg
from nhc.core.actions._movement import MoveAction
from nhc.core.events import Event, MessageEvent
from nhc.entities.beasts import HABITS
from nhc.entities.components import Position
from nhc.entities.registry import EntityRegistry
from nhc.rendering.things import THINGS
from nhc.utils.spatial import chebyshev

if TYPE_CHECKING:
    from nhc.core.ecs import World
    from nhc.dungeon.model import Level
    from nhc.hexcrawl.model import HexWorld


class BeastAction(Action):
    """What one does with an animal in the way. No blow is struck."""

    def __init__(self, actor: int, beast: int, dx: int, dy: int,
                 edge_doors: bool = False,
                 hex_world: "HexWorld | None" = None) -> None:
        super().__init__(actor)
        self.beast, self.dx, self.dy = beast, dx, dy
        self.edge_doors = edge_doors
        self.hex_world = hex_world

    async def validate(self, world: "World", level: "Level") -> bool:
        return world.has_component(self.beast, "Beast")

    async def execute(self, world: "World", level: "Level") -> list[Event]:
        from nhc.core.actions._household import is_ready
        from nhc.core.actions._nature import WORKS
        from nhc.core.actions._spot import Spot

        beast = world.get_component(self.beast, "Beast")
        at = world.get_component(self.beast, "Position")
        spot = Spot(world, level, self.actor, beast.thing, at.x, at.y,
                    hex_world=self.hex_world)
        use = THINGS[beast.thing].use
        if use in WORKS and not beast.spent and is_ready(spot):
            said, _ = WORKS[use](spot)
            beast.spent = use != "milk"     # there is more tomorrow
            return [MessageEvent(text=line) for line in said] + spot.events
        # They change places, so that none ever closes a way.
        here = world.get_component(self.actor, "Position")
        at.x, at.y = here.x, here.y
        moved = await MoveAction(
            self.actor, self.dx, self.dy,
            edge_doors=self.edge_doors).execute(world, level)
        if (here.x, here.y) == (at.x, at.y):
            at.x, at.y = here.x + self.dx, here.y + self.dy
            return moved
        return moved + [MessageEvent(text=_msg(
            "fauna.aside", world, actor=self.beast))]


ALARM = 10      # squares from which they hear that one is hunted
FRIGHT = 6      # turns that they run for


def in_sight(world: "World", level: "Level",
             item: int) -> list[tuple[int, str]]:
    """The animals that an item can be shot or thrown at: food at those
    that would eat it, and what does harm at those that are hunted."""
    known = world.get_component(item, "RegistryId")
    food = world.has_component(item, "Consumable")
    out = []
    for eid, beast, at in world.query("Beast", "Position"):
        tile = level.tile_at(at.x, at.y)
        if at.level_id != level.id or tile is None or not tile.visible:
            continue
        habit = HABITS[beast.thing]
        if (known is not None and known.item_id in habit.eats
                if food else habit.meat):
            out.append((eid, _entity_name(world, eid)))
    return out


def toss(world: "World", actor: int, item: int, target: int) -> list[Event]:
    """Throw food down by an animal, which will do the rest."""
    at = world.get_component(target, "Position")
    world.get_component(actor, "Inventory").slots.remove(item)
    world.add_component(item, "Position", Position(at.x, at.y, at.level_id))
    return [MessageEvent(text=_msg(
        "fauna.tossed", world, target=target,
        item=_entity_name(world, item)))]


def fell(world: "World", target: int, hit: bool) -> list[Event]:
    """What comes of a shot at a wild animal. Those about hear it."""
    at = world.get_component(target, "Position")
    for _, beast, near in world.query("Beast", "Position"):
        if (near.level_id == at.level_id and HABITS[beast.thing].leaves
                and chebyshev(at.x, at.y, near.x, near.y) <= ALARM):
            beast.fright = FRIGHT
    if not hit:
        return [MessageEvent(text=_msg("fauna.missed", world, target=target))]
    many = HABITS[world.get_component(target, "Beast").thing].meat
    said = _msg("fauna.felled", world, target=target, many=many)
    # The large ones leave their hide too.
    for item in ["game_meat"] * many + ["hide"] * (many > 1):
        world.create_entity({
            **EntityRegistry.get_item(item),
            "Position": Position(at.x, at.y, at.level_id)})
    world.destroy_entity(target)
    return [MessageEvent(text=said)]
