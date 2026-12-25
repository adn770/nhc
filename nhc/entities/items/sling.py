"""Item — sling."""

from nhc.entities.components import Renderable, Throwable, Weapon
from nhc.entities.registry import EntityRegistry, item_desc


@EntityRegistry.register_item("sling")
def create_sling() -> dict:
    return {
        "Renderable": Renderable(glyph=")", color="yellow", render_order=1),
        "Description": item_desc("sling"),
        "Weapon": Weapon(damage="1d4", type="ranged", slots=1),
        "Throwable": Throwable(),
    }
