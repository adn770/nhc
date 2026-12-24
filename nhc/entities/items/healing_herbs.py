"""Item — healing herbs."""

from nhc.entities.components import Consumable, Renderable
from nhc.entities.registry import EntityRegistry, item_desc


@EntityRegistry.register_item("healing_herbs")
def create_healing_herbs() -> dict:
    return {
        "Renderable": Renderable(glyph="(", color="bright_green", render_order=1),
        "Description": item_desc("healing_herbs"),
        "Consumable": Consumable(effect="heal", dice="1d4"),
    }
