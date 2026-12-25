"""Item — wild berries."""

from nhc.entities.components import Consumable, Renderable, Throwable
from nhc.entities.registry import EntityRegistry, item_desc


@EntityRegistry.register_item("berries")
def create_berries() -> dict:
    return {
        "Renderable": Renderable(glyph="(", color="magenta", render_order=1),
        "Description": item_desc("berries"),
        "Consumable": Consumable(effect="satiate", dice="100"),
        "Throwable": Throwable(),
    }
