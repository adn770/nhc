"""Houses stand on the ground: their shade, and their chimneys."""

from __future__ import annotations

import random

import pytest

from nhc.rendering.emit.rooftops import chimneys as _chimneys
from nhc.rendering.emit.rooftops import on_the_roofs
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


def _of(building, items):
    r = building.base_rect
    return [i for i in items if r.x <= i.x < r.x2 and r.y <= i.y < r.y2]


def test_a_small_house_has_one_chimney():
    for n in range(4):
        site = assemble_town(f"t{n}", random.Random(n), size_class="city")
        every = _chimneys(site)
        for b in site.buildings:
            inside = b.base_shape.floor_tiles(b.base_rect)
            assert len(_of(b, every)) <= (2 if len(inside) >= 90 else 1)


def test_roofs_are_not_all_alike():
    seen = set()
    for n in range(8):
        site = assemble_town(f"t{n}", random.Random(n), size_class="city")
        things = on_the_roofs(site)
        seen |= {t.thing for t in things}
        for b in site.buildings:
            own = _of(b, things)
            for i, one in enumerate(own):
                for other in own[:i]:
                    assert max(abs(one.x - other.x),
                               abs(one.y - other.y)) >= 2
            if b.roof_material == "thatch":
                assert "skylight" not in {t.thing for t in own}
    assert {"skylight", "weathervane", "stork-nest", "cat"} <= seen


def test_the_top_of_a_roof_is_at_its_middle():
    found = 0
    for n in range(4):
        site = assemble_town(f"t{n}", random.Random(n), size_class="city")
        for t in on_the_roofs(site):
            if t.thing not in ("weathervane", "stork-nest"):
                continue
            found += 1
            assert any(
                t.x + 0.5 + t.dx == b.base_rect.x + b.base_rect.width / 2
                and t.y + 0.5 + t.dy == b.base_rect.y + b.base_rect.height / 2
                for b in site.buildings)
    assert found
