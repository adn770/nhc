"""Item — honeycomb."""

from nhc.entities.components import Consumable, Renderable, Throwable
from nhc.entities.registry import EntityRegistry, item_desc


@EntityRegistry.register_item("honeycomb")
def create_honeycomb() -> dict:
    return {
        "Renderable": Renderable(glyph="(", color="bright_yellow", render_order=1),
        "Description": item_desc("honeycomb"),
        "Consumable": Consumable(effect="satiate", dice="250"),
        "Throwable": Throwable(),
    }
