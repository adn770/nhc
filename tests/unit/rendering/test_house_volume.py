"""Houses stand on the ground: their shade, and their chimneys."""

from __future__ import annotations

import random

import pytest

from nhc.rendering.emit.fixture import _chimneys
from nhc.rendering.ir._fb.FloorIR import FloorIR, FloorIRT
from nhc.rendering.ir._fb.Op import Op
from nhc.rendering.ir_emitter import build_floor_ir
from nhc.sites.town import assemble_town


@pytest.fixture(scope="module")
def town():
    return assemble_town("t", random.Random(3))


def _ops(site):
    buf = bytes(build_floor_ir(site.surface, seed=3, site=site))
    return FloorIRT.InitFromObj(FloorIR.GetRootAs(buf, 0)).ops


def test_every_roof_has_its_shade_and_none_falls_on_a_roof(town):
    ops = _ops(town)
    roofs = [i for i, o in enumerate(ops) if o.opType == Op.RoofOp]
    shades = [i for i, o in enumerate(ops) if o.opType == Op.ShadowOp
              and (o.op.regionRef or b"").startswith(b"building.")]
    assert len(roofs) == len(shades) == len(town.buildings)
    assert max(shades) < min(roofs)
    for i in shades:
        assert ops[i].op.dx == ops[i].op.dy >= 7


def test_there_is_a_chimney_over_a_fire_and_nowhere_else(town):
    fires = {(d.x, d.y) for b in town.buildings for d in b.ground.decor
             if d.thing in ("hearth", "oven", "stove")}
    chimneys = _chimneys(town)
    assert chimneys
    for item in chimneys:
        assert (item.x, item.y) in fires
        assert item.thing in ("chimney", "smoking-chimney")
    assert chimneys == _chimneys(town), "the same each time"


def test_not_all_chimneys_smoke():
    seen = {c.thing for n in range(12) for c in _chimneys(
        assemble_town(f"t{n}", random.Random(n)))}
    assert seen == {"chimney", "smoking-chimney"}
