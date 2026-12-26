"""Item — egg."""

from nhc.entities.components import Consumable, Renderable, Throwable
from nhc.entities.registry import EntityRegistry, item_desc


@EntityRegistry.register_item("egg")
def create_egg() -> dict:
    return {
        "Renderable": Renderable(glyph="(", color="white", render_order=1),
        "Description": item_desc("egg"),
        "Consumable": Consumable(effect="satiate", dice="150"),
        "Throwable": Throwable(),
    }
