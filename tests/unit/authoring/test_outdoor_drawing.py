"""How an outdoor plan is drawn: trails, ponds, wild ground."""

from __future__ import annotations

import copy

from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from nhc.authoring import compile_level, parse_place
from nhc.authoring.compile import MARGIN
from nhc.authoring.draw import _shape
from nhc.dungeon.model import SurfaceType, Terrain
from nhc.rendering._ir_helpers import CELL
from nhc.rendering.ir._fb.FloorIR import FloorIRT
from nhc.rendering.ir._fb.MaterialFamily import MaterialFamily
from nhc.rendering.ir._fb.Op import Op
from nhc.rendering.ir_emitter import build_floor_ir

TRAIL = 2   # the Earth sub-pattern of a trail
SHORE = 1   # the Liquid sub-pattern of open water


def build(text: str):
    return compile_level(parse_place(text, "t.yaml"), "")


def floor_ir(out, seed: int = 1) -> FloorIRT:
    site = copy.copy(out.site)
    site.surface = out.level
    return FloorIRT.InitFromPackedBuf(bytes(build_floor_ir(
        out.level, seed=seed, reveal_secrets=True, site=site)))


def regions(fir: FloorIRT, prefix: str) -> dict:
    found = {}
    for region in fir.regions:
        name = region.id.decode()
        if name.startswith(prefix + "."):
            found[name] = _shape(region.outline)
    return found


def paints(fir: FloorIRT, prefix: str) -> list:
    return [e.op.material for e in fir.ops if e.opType == Op.PaintOp
            and e.op.regionRef.decode().startswith(prefix + ".")]


def square(x: int, y: int):
    """A square of the plan, in the pixels of the drawing."""
    x, y = x + MARGIN, y + MARGIN
    return box(x * CELL, y * CELL, (x + 1) * CELL, (y + 1) * CELL)


def straight_share(geom, level=None) -> float:
    """How much of an outline runs along the squares' axes; with
    ``level``, leaving out where it is cut by the edge of the map."""
    edge = geom.boundary
    if level is not None:
        edge = edge.intersection(
            box(0, 0, level.width * CELL, level.height * CELL).buffer(-1))
    total = straight = 0.0
    for line in getattr(edge, "geoms", [edge]):
        pts = list(line.coords)
        for a, b in zip(pts, pts[1:]):
            long = Point(a).distance(Point(b))
            total += long
            if abs(a[0] - b[0]) < 1e-6 or abs(a[1] - b[1]) < 1e-6:
                straight += long
    return straight / total


# ── Water ─────────────────────────────────────────────────────


POND = """
place: t
outdoors: {ground: grass, road: dirt}
plan: |
  ..........
  ...~~~~...
  ..~~3~~~..
  ...~~~~...
  ..........
buildings: {}
"""


def test_a_number_on_water_is_in_the_pond():
    out = build(POND)
    assert out.level.tile_at(4 + MARGIN, 2 + MARGIN).terrain is Terrain.WATER
    assert [l.text for l in out.labels] == ["3"]
    (pond,) = regions(floor_ir(out), "water").values()
    assert not pond.interiors, "no island under the number"


def test_open_water_has_a_shore():
    (material,) = paints(floor_ir(build(POND)), "water")
    assert material.subPattern == SHORE


# ── Running off the map ───────────────────────────────────────


EDGES = """
place: t
outdoors: {ground: grass, road: dirt}
plan: |
  nnn.#....
  nnn.#..ww
  ....#..ww
marks: {n: snow, w: wheat}
"""


def test_roads_and_wild_ground_run_off_the_map():
    out = build(EDGES)
    level = out.level
    road = [y for y in range(MARGIN)
            if level.tile_at(4 + MARGIN, y).surface_type
            is SurfaceType.STREET]
    assert road == list(range(MARGIN)), "the road leaves northwards"
    snow, wheat = sorted(level.patches, key=lambda p: p.kind)
    assert (0, 0) in snow.squares, "snow runs to the corner of the map"
    assert all(MARGIN <= x and MARGIN <= y for x, y in wheat.squares), (
        "a field ends where it is sown")


def test_water_at_the_edge_runs_off_the_map():
    out = build("place: t\noutdoors: grass\nplan: |\n"
                "  ..~~..\n  ..~~..\n  ......\n")
    assert out.level.tile_at(2 + MARGIN, 0).terrain is Terrain.WATER


# ── Wild ground ───────────────────────────────────────────────


RING = """
place: t
seed: 3
outdoors: {ground: forest-floor, road: dirt}
plan: |
  nnnnnnnnnnnnnnnn
  nnnn......nnnnnn
  nnn..........nnn
  nn............nn
  nnn....r......nn
  nnnn.........nnn
  nnnnnnn....nnnnn
  nnnnnnnnn.nnnnnn
marks: {n: snow, r: boulder}
"""


def test_wild_ground_has_a_flowing_edge():
    out = build(RING)
    (snow,) = regions(floor_ir(out), "ground").values()
    assert straight_share(snow, out.level) < 0.35, "no stair-steps"


CIRQUE = """
place: t
outdoors: {ground: forest-floor, road: dirt}
plan: |
  nnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnn
  nnnnnnnnnnrrnnnnnnnnnnnnnnnnnnnnnnnrrrnnnnnn
  nnnnnnnn...T....T......T.....T....r10rnnnnnn
  nnnnnn..T.....T....T.......T.......rr.nnnnnn
  nnnnn...T..2.....T....k.k.k.....T....nnnnnnn
  nnnn..T.....T.......k..5..k..T.......nnnnnnn
  nnnn....T......T.....k.k.k.......M7...nnnnnn
  nnn..T.....~~~.............T.....#.....nnnnn
  nnn......~~3~~......T.........###......nnnnn
  nn...T....~~~....T......####........T..nnnnn
  nn.........#######.....#....r9r.......nnnnnn
  nn..===....#......#####.....rAr..T....nnnnnn
  nnn.=4=####.......8...........T......nnnnnnn
  nnn.===...T.....T.....T...T.......nnnnnnnnnn
  nnnn......6r.........T.....T....nnnnnnnnnnnn
  nnnnn....rr.......T.......nnnnnnnnnnnnnnnnnn
  nnnnnnn...........#.....nnnnnnnnnnnnnnnnnnnn
  nnnnnnnnnn1.......#..nnnnnnnnnnnnnnnnnnnnnnn
  nnnnnnnnnnnnnnnnnn#nnnnnnnnnnnnnnnnnnnnnnnnn
marks: {n: snow, T: tree, r: boulder, k: skull, M: monolith, A: altar}
"""


def test_a_cirque_of_snow_has_a_flowing_edge():
    """Its smoothed outline crosses itself in a narrow place."""
    out = build(CIRQUE)
    snow = unary_union(list(regions(floor_ir(out), "ground").values()))
    assert straight_share(snow, out.level) < 0.35


def test_a_flowing_edge_goes_by_the_seed():
    out = build(RING)
    a = regions(floor_ir(out, seed=1), "ground")
    b = regions(floor_ir(out, seed=1), "ground")
    c = regions(floor_ir(out, seed=2), "ground")
    assert a["ground.0.0"].equals(b["ground.0.0"])
    assert not a["ground.0.0"].equals(c["ground.0.0"])


def test_two_wild_grounds_meet_without_a_gap():
    out = build("""
place: t
outdoors: {ground: grass}
plan: |
  hhhhhhmmmmmm
  hhhhhhmmmmmm
  hhhhmmmmmmmm
  hhhhmmmmmmmm
  hhhhhhhmmmmm
  hhhhhhhmmmmm
marks: {h: heath, m: marsh}
""")
    grounds = regions(floor_ir(out), "ground")
    laid = unary_union(list(grounds.values()))
    # Between the two grounds, away from the plan's own edge.
    seam = unary_union([square(x, y) for x, y in (
        (5, 1), (6, 1), (3, 2), (4, 2), (3, 3), (4, 3),
        (6, 4), (7, 4))]).buffer(-2)
    assert seam.difference(laid).area < 0.02 * seam.area
    # The one drawn last makes the seam.
    assert straight_share(grounds["ground.1.0"], out.level) < 0.35


# ── Trails and streets ────────────────────────────────────────


PATH = """
place: t
outdoors: {ground: grass, road: %s}
plan: |
  ...........
  ........#..
  .....###...
  ....#......
  ..##.......
  ..#........
  ...........
"""


def test_a_dirt_road_is_a_winding_trail():
    fir = floor_ir(build(PATH % "dirt"))
    trail = unary_union(list(regions(fir, "paved").values()))
    assert trail.geom_type == "Polygon", "one trail, corners and all"
    road = [(8, 1), (5, 2), (6, 2), (7, 2), (4, 3), (2, 4), (3, 4), (2, 5)]
    for x, y in road:
        assert trail.contains(square(x, y).centroid)
    assert straight_share(trail) < 0.3
    # About a square wide, all along.
    middle = LineString([square(*s).centroid for s in road])
    assert 0.6 < trail.area / (middle.length * CELL) < 1.5
    assert {m.subPattern for m in paints(fir, "paved")} == {TRAIL}


def test_a_paved_street_keeps_to_its_squares():
    fir = floor_ir(build(PATH % "cobblestone"))
    streets = unary_union(list(regions(fir, "paved").values()))
    assert straight_share(streets) == 1.0
    assert {m.family for m in paints(fir, "paved")} == {
        MaterialFamily.Stone}


def test_the_ground_lies_under_the_trail_and_the_pond():
    """Their flowing edges keep inside their squares here and there:
    what shows there is the ground, not bare paper."""
    out = build(EDGES.replace("..ww", "..~~"))
    ground = unary_union(list(regions(floor_ir(out), "grass").values()))
    whole = box(0, 0, out.level.width * CELL, out.level.height * CELL)
    assert whole.difference(ground).area < 1


def test_a_trail_stops_at_the_water():
    out = build(PATH.replace("...........\n  ........#..",
                             "........~~~\n  ........#~~") % "dirt")
    fir = floor_ir(out)
    (trail,) = [e.op for e in fir.ops if e.opType == Op.PaintOp
                and e.op.regionRef.decode() == "paved.0"]
    assert [r.decode() for r in trail.subtractRegionRefs] == ["water.0"]


def test_a_trail_runs_up_to_the_door():
    out = build("""
place: t
outdoors: {ground: grass, road: dirt}
plan: |
  ........
  .===....
  .=1=###.
  .===....
""")
    (trail,) = regions(floor_ir(out), "paved").values()
    # The foot of the wall between the house and the trail.
    door = square(3, 2).union(square(4, 2)).centroid
    assert trail.contains(door)
