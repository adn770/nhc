"""Item — the meat of what one has hunted."""

from nhc.entities.components import Consumable, Renderable, Throwable
from nhc.entities.registry import EntityRegistry, item_desc


@EntityRegistry.register_item("game_meat")
def create_game_meat() -> dict:
    return {
        "Renderable": Renderable(glyph="(", color="bright_red",
                                 render_order=1),
        "Description": item_desc("game_meat"),
        "Consumable": Consumable(effect="satiate", dice="150"),
        "Throwable": Throwable(),
    }
