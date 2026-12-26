"""Canals through towns and cities."""

from __future__ import annotations

import random

import pytest

from nhc.dungeon.bridges import BRIDGES
from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.model import SurfaceType, Terrain
from nhc.dungeon.placing import covered
from nhc.hexcrawl.model import Biome
from nhc.sites import _canal
from nhc.sites._canal import WIDE, _course, _spans, dig_canal
from nhc.sites._walls import close_walls
from nhc.sites.town import assemble_town


def _dug(monkeypatch, size: str, seeds=range(6), biome=None):
    monkeypatch.setattr(_canal, "CHANCE", {"town": 1.0, "city": 1.0})
    for seed in seeds:
        site = assemble_town(f"c{seed}", random.Random(seed),
                             size_class=size, biome=biome)
        if site.surface.pools:
            yield site


def _wet(site) -> set[tuple[int, int]]:
    return {(x, y) for x, y, tile in site.surface.iter_world()
            if tile.terrain is Terrain.WATER}


@pytest.mark.parametrize("size", ["town", "city"])
def test_most_settlements_have_room_for_one(monkeypatch, size):
    assert len(list(_dug(monkeypatch, size))) >= 4


def test_it_goes_from_edge_to_edge_and_under_no_house(monkeypatch):
    for site in _dug(monkeypatch, "city"):
        wet = _wet(site)
        w, h = site.surface.width, site.surface.height
        edges = [any(x == 0 for x, _ in wet) and any(
                     x == w - 1 for x, _ in wet),
                 any(y == 0 for _, y in wet) and any(
                     y == h - 1 for _, y in wet)]
        assert any(edges)
        for b in site.buildings:
            assert not wet & set(b.base_shape.floor_tiles(b.base_rect))
        assert not wet & set(site.building_doors)


def test_every_door_can_be_reached_with_dry_feet(monkeypatch):
    for site in [*_dug(monkeypatch, "city"), *_dug(monkeypatch, "town")]:
        surface, wet = site.surface, _wet(site)
        over = {s for d in surface.decor if d.thing in BRIDGES
                for s in covered(d)}
        assert over & wet
        doors = sorted(site.building_doors)
        seen, todo = set(), [doors[0]]
        while todo:
            at = todo.pop()
            tile = surface.tile_at(*at)
            if at in seen or tile is None or not tile.walkable or (
                    at in wet and at not in over):
                continue
            seen.add(at)
            todo += [(at[0] + 1, at[1]), (at[0] - 1, at[1]),
                     (at[0], at[1] + 1), (at[0], at[1] - 1)]
        assert set(doors) <= seen


def test_there_is_none_where_the_land_is_dry(monkeypatch):
    site = assemble_town("dry", random.Random(1), size_class="city",
                         biome=Biome.SANDLANDS)
    assert not site.surface.pools
    assert not _wet(site)


def test_villages_have_none():
    for seed in range(4):
        site = assemble_town(f"v{seed}", random.Random(seed),
                             size_class="village")
        assert not site.surface.pools


def test_nobody_begins_in_the_water(monkeypatch):
    for site in _dug(monkeypatch, "city"):
        wet = _wet(site)
        assert not wet & {(e.x, e.y) for e in site.surface.entities}


def test_a_course_goes_round_what_is_in_the_way():
    free = {(x, y) for x in range(20) for y in range(20)}
    free -= {(x, 10) for x in range(4, 14)}
    way = _course(free, set(), 20, 20, 0.5)
    assert way and way[0][1] == 0 and way[-1][1] == 20 - WIDE
    assert all((x + i, y + j) in free for x, y in way
               for i in range(WIDE) for j in range(WIDE))
    assert _course(free - {(x, 5) for x in range(20)}, set(), 20, 20,
                   0.5) is None


def test_no_bridge_at_a_bend():
    wet = {(x, y) for x in (5, 6) for y in range(0, 7)}
    wet |= {(x, y) for x in (6, 7) for y in range(5, 12)}
    land = {(x, y) for x in range(12) for y in range(12)} - wet
    rows = {span[0][1] for span in _spans(wet, land)
            if span[0][1] == span[-1][1]}
    assert rows and not rows & {5, 6}


def test_the_paving_ends_at_the_water(monkeypatch):
    site = next(_dug(monkeypatch, "city"))
    assert all(site.surface.tile_at(*at).surface_type is SurfaceType.NONE
               for at in _wet(site))
    assert sum(r.kind == "kerb" and r.points[0] != r.points[-1]
               for r in site.surface.runs) == 2


def test_it_is_dug_only_once_in_a_while(monkeypatch):
    site = assemble_town("n", random.Random(3), size_class="village")
    assert not dig_canal(site, "village", None, set())


def test_it_goes_under_the_wall_behind_a_grille(monkeypatch):
    for site in _dug(monkeypatch, "city"):
        wet, corners = _wet(site), site.enclosure.polygon
        grilles = site.enclosure.water_gates
        assert len(grilles) >= 2, "one where it comes in, one where it goes"
        for edge, at, half in grilles:
            a, b = corners[edge], corners[(edge + 1) % len(corners)]
            x, y = (a[i] + (b[i] - a[i]) * at for i in (0, 1))
            for side in (-0.5, 0.5):
                on = (x, y + side) if a[1] == b[1] else (x + side, y)
                assert (int(on[0]), int(on[1])) in wet
            assert WIDE / 2 <= half < WIDE
        # And nobody walks through.
        close_walls(site)
        surface = site.surface
        for x, y in wet:
            for near in ((x + 1, y), (x, y + 1)):
                if near in wet and _is_wall_between(corners, (x, y), near):
                    assert edge_blocks_movement(surface, (x, y), near)


def _is_wall_between(corners, a, b) -> bool:
    (x0, y0), (x1, y1) = corners[0], corners[2]

    def inside(s):
        return x0 <= s[0] < x1 and y0 <= s[1] < y1
    return inside(a) != inside(b)


def test_the_grille_is_drawn(monkeypatch):
    from nhc.rendering.ir._fb.CutStyle import CutStyle
    from nhc.rendering.ir._fb.FloorIR import FloorIR, FloorIRT
    from nhc.rendering.ir_emitter import build_floor_ir

    site = next(_dug(monkeypatch, "town"))
    ir = FloorIRT.InitFromObj(FloorIR.GetRootAs(bytes(
        build_floor_ir(site.surface, seed=1, site=site)), 0))
    styles = [cut.style for entry in ir.ops
              for cut in getattr(entry.op, "cuts", None) or ()]
    assert styles.count(CutStyle.PortcullisGate) == len(
        site.enclosure.water_gates)
