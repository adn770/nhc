"""Magic Bow +1 — enchanted bow."""

from nhc.entities.components import Enchanted, Renderable, Throwable, Weapon
from nhc.entities.registry import EntityRegistry, item_desc


@EntityRegistry.register_item("bow_plus_1")
def create_bow_plus_1() -> dict:
    return {
        "Renderable": Renderable(glyph=")", color="bright_cyan", render_order=1),
        "Description": item_desc("bow_plus_1"),
        "Weapon": Weapon(damage="1d6", type="ranged", slots=1, magic_bonus=1),
        "Throwable": Throwable(),
        "Enchanted": Enchanted(),
    }
