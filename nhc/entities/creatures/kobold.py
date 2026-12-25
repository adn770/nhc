"""Kobold — tiny, cunning trap-builder. (BEB: Kobold)"""

from nhc.entities.components import (
    AI, Health, LootTable, Renderable, Shoots, Stats,
)
from nhc.entities.registry import EntityRegistry, creature_desc


@EntityRegistry.register_creature("kobold")
def create_kobold() -> dict:
    return {
        "Stats": Stats(strength=-1, dexterity=2, constitution=0),
        "Health": Health(current=2, maximum=2),
        "Renderable": Renderable(glyph="k", color="yellow", render_order=2),
        "Shoots": Shoots(damage="1d3", shots=3, reach=5, what="stone"),
        "AI": AI(behavior="aggressive_melee", morale=6, faction="goblinoid"),
        "LootTable": LootTable(entries=[("gold", 0.5, "1d4"),
                                        ("dagger", 0.15)]),
        "Description": creature_desc("kobold"),
    }
