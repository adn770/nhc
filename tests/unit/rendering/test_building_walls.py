"""Every wall material of a building is drawn, and so are ponds."""

from __future__ import annotations

import random

import nhc_render
import pytest

from nhc.rendering.ir_emitter import build_floor_ir
from nhc.sites.mansion import assemble_mansion


@pytest.mark.parametrize("material", ["brick", "stone", "adobe", "wood"])
def test_a_building_has_outer_walls(material):
    site = assemble_mansion("m", random.Random(3))
    building = site.buildings[0]

    def drawn(walls: str) -> str:
        building.wall_material = walls
        return nhc_render.ir_to_svg(bytes(build_floor_ir(
            building.ground, seed=3, site=site)))

    assert drawn(material) != drawn("none")
