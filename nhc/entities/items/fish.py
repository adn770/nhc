"""Item — fresh fish."""

from nhc.entities.components import Consumable, Renderable, Throwable
from nhc.entities.registry import EntityRegistry, item_desc


@EntityRegistry.register_item("fish")
def create_fish() -> dict:
    return {
        "Renderable": Renderable(glyph="(", color="cyan", render_order=1),
        "Description": item_desc("fish"),
        "Consumable": Consumable(effect="satiate", dice="300"),
        "Throwable": Throwable(),
    }
