"""Bumping into an animal: stroke it, milk it, or get past it."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nhc.core.actions._base import Action
from nhc.core.actions._helpers import _msg
from nhc.core.actions._movement import MoveAction
from nhc.core.events import Event, MessageEvent
from nhc.rendering.things import THINGS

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
