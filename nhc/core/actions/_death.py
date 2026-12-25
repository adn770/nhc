"""How a creature leaves the world, whatever killed it."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nhc.core.actions._helpers import (
    _emit_henchman_died, _entity_name, _msg,
)
from nhc.core.events import CreatureDied, Event, MessageEvent
from nhc.entities.components import Description, Position, Renderable
from nhc.i18n import t
from nhc.rules.loot import generate_loot

if TYPE_CHECKING:
    from nhc.core.ecs import World


def _drop_henchman_inventory(
    world: "World",
    target: int,
    tpos: "Position",
    events: list[Event],
) -> None:
    """Drop all inventory items of a dead henchman on the ground."""
    inv = world.get_component(target, "Inventory")
    if not inv:
        return
    dropped_names: list[str] = []
    for item_id in list(inv.slots):
        desc = world.get_component(item_id, "Description")
        if desc:
            dropped_names.append(desc.name)
        # Place item on the ground
        item_pos = world.get_component(item_id, "Position")
        if item_pos:
            item_pos.x = tpos.x
            item_pos.y = tpos.y
            item_pos.level_id = tpos.level_id
        else:
            world.add_component(item_id, "Position", Position(
                x=tpos.x, y=tpos.y, level_id=tpos.level_id,
            ))
    inv.slots.clear()
    # Clear equipment references
    equip = world.get_component(target, "Equipment")
    if equip:
        equip.weapon = None
        equip.armor = None
        equip.shield = None
        equip.helmet = None
        equip.ring_left = None
        equip.ring_right = None
    if dropped_names:
        events.append(MessageEvent(
            text=_msg("combat.drops", world,
                      target=target,
                      items=", ".join(dropped_names)),
        ))


def strike_dead(
    world: "World", entity: int, killer: int | None, events: list[Event],
    said: str = "combat.slain", trace: bool = True,
) -> None:
    """Tell of a death, leave the loot and a corpse (unless there is no
    ``trace`` of it), and take the creature out of the world."""
    health = world.get_component(entity, "Health")
    name = _entity_name(world, entity)
    events.append(CreatureDied(
        entity=entity, killer=killer,
        # There is nothing to learn from killing a prisoner.
        max_hp=0 if getattr(world.get_component(entity, "AI"),
                            "bound", False) else health.maximum))
    events.append(MessageEvent(text=_msg(
        said, world, actor=killer, target=entity)))
    _emit_henchman_died(world, entity, events)
    at = world.get_component(entity, "Position")
    if at is not None and trace:
        # Henchmen drop their inventory, and creatures by their table.
        loot = world.get_component(entity, "LootTable")
        if world.has_component(entity, "Henchman"):
            _drop_henchman_inventory(world, entity, at, events)
        elif loot:
            names = [
                desc.name for did in generate_loot(
                    world, loot, at.x, at.y, at.level_id)
                if (desc := world.get_component(did, "Description"))]
            if names:
                events.append(MessageEvent(text=_msg(
                    "combat.drops", world, target=entity,
                    items=", ".join(names))))
        corpse = t("combat.corpse", name=name)
        world.create_entity({
            "Position": Position(x=at.x, y=at.y, level_id=at.level_id),
            "Renderable": Renderable(
                glyph="%", color="bright_red", render_order=0),
            "Description": Description(
                name=corpse, short=corpse,
                plural=t("combat.corpse_plural", name=name)),
        })
    world.destroy_entity(entity)
