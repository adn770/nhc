"""Decks: floors given by curves instead of squares, and their fittings."""

from __future__ import annotations

import math

import pytest

from nhc.authoring import (
    PlaceError, compile_level, compile_place, parse_place,
)
from nhc.authoring.compile import MARGIN
from nhc.authoring.draw import draw_level
from nhc.authoring.shapes import parse_path, parse_shapes
from nhc.dungeon.model import Terrain, VectorShape
from nhc.dungeon.placing import PlacingError, parse_phrase

SHIP = """
place: nau
deck:
  hull: [ellipse 30x20 at 16:11, "cut torn polygon 26:0 40:0 40:24 26:24"]
  bulk: machinery
stairs: {"<": lift at 9:11}
rooms:
  1:
    shape: circle 9 at 16:11
    floor: radial-plate
    things:
      - reactor at centre size 2
      - cryo-pod x8 in ring 7 facing in
      - {thing: teleporter on 13.5:8.5, tag: A}
  2: {shape: ring 17 9 at 16:11 from 200 to 340, floor: hex-plate}
  hall: {shape: tube 2 through 18:11 24:11, floor: grating}
  3: {shape: polygon 22:7 30:7 30:15 22:15, things: [{thing: teleporter on 23:14, tag: A}]}
  4: {shape: rough circle 8 at 29:11, outside: yes}
ways: [1-2 iris, 1-hall sliding, hall-3, 3-4 open wide 2]
runs: [pipe 0.4 through 3:11 9:11, cable curved through 5:6 9:8 12:5]
"""


def build(text: str):
    return compile_level(parse_place(text, "t.yaml"))


def wrong(text: str) -> str:
    with pytest.raises(PlaceError) as e:
        build(text)
    return str(e.value)


# ── Shapes ─────────────────────────────────────────────────────


@pytest.mark.parametrize("text, area", [
    ("circle 4 at 5:5", math.pi * 4),
    ("ellipse 8x4 at 5:5", math.pi * 8),
    ("rect 6x3 at 5:5", 18),
    ("rect 6x3 at 5:5 turn 90", 18),
    ("hexagon 4 at 5:5", 4 * 2.598),
    ("ring 8 4 at 5:5", math.pi * 12),
    ("ring 8 4 at 5:5 from 0 to 90", math.pi * 3),
    ("wedge 8 at 5:5 from 270 to 90", math.pi * 8),
    ("polygon 0:0 4:0 0:4", 8),
    ("tube 2 through 0:0 6:0 6:6", 24 - 1 + math.pi / 4 + math.pi),
    ("rect 2x2 at 2:2 mirrored 5", 8),
    ("rect 2x2 at 2:2 flipped 5", 8),
    ("star 4 8 4 at 5:5", 8 * 4 * 2 * math.sin(math.pi / 4) / 2),
])
def test_the_area_of_a_shape(text, area):
    assert parse_shapes([text]).area == pytest.approx(area, rel=0.02)


def test_angles_go_as_on_a_compass():
    east = parse_shapes(["wedge 8 at 10:10 from 45 to 135"])
    assert east.centroid.x > 11 and east.centroid.y == pytest.approx(10, abs=0.1)
    turned = parse_shapes(["rect 6x1 at 5:5 turn 90"]).bounds
    assert turned == pytest.approx((4.5, 2, 5.5, 8))


def test_shapes_add_up_and_cut():
    both = parse_shapes(["rect 4x4 at 2:2", "cut circle 2 at 2:2"])
    assert both.area == pytest.approx(16 - math.pi, rel=0.01)
    assert len(both.interiors) == 1


def test_torn_edges_are_ragged_and_always_the_same():
    plain = parse_shapes(["rect 10x10 at 5:5"])
    torn = parse_shapes(["torn rect 10x10 at 5:5"])
    assert torn.equals(parse_shapes(["torn rect 10x10 at 5:5"]))
    assert len(torn.exterior.coords) > 30
    assert torn.area == pytest.approx(plain.area, rel=0.15)


def test_a_blob_goes_through_its_points():
    blob = parse_shapes(["blob 0:5 5:0 10:5 5:10"])
    assert blob.distance(parse_shapes(["circle 0.1 at 5:0.1"])) < 0.1
    assert blob.area > 55


def test_a_curved_path_is_smooth():
    straight = parse_path("0:0 5:0 5:5")
    curved = parse_path("curved through 0:0 5:0 5:5")
    assert len(straight.coords) == 3 and len(curved.coords) > 12
    assert curved.coords[0] == (0, 0) and curved.coords[-1] == (5, 5)


@pytest.mark.parametrize("text, says", [
    ("cicle 4 at 5:5", 'no shape is called "cicle" (did you mean "circle"?)'),
    ("circle at 5:5", "a circle is one number"),
    ("circle 4", "where is it?"),
    ("polygon 0:0 4:0", "three points or more"),
    ("ring 4 8 at 5:5", "the outer side of a ring comes first"),
    ("circle 4 at 5:5 big", 'what is "big"?'),
])
def test_what_is_wrong_with_a_shape(text, says):
    with pytest.raises(ValueError) as e:
        parse_shapes([text])
    assert says in str(e.value)


# ── Decks ──────────────────────────────────────────────────────


def test_rooms_have_smooth_walls_and_squares_to_walk_on():
    level = build(SHIP).level
    one = next(r for r in level.rooms if r.id == "1")
    assert isinstance(one.shape, VectorShape)
    assert one.shape.polygon.area == pytest.approx(math.pi * 4.5 ** 2, rel=0.01)
    assert len(one.floor_tiles()) == pytest.approx(64, abs=6)
    owners: dict = {}
    for room in level.rooms:
        for square in room.floor_tiles():
            assert square not in owners, "a square is of one room"
            owners[square] = room.id
            assert level.tile_at(*square).terrain is Terrain.FLOOR


def test_the_first_room_keeps_what_two_would_have():
    level = build(SHIP).level
    one, hall = (next(r for r in level.rooms if r.id == i).shape.polygon
                 for i in ("1", "hall"))
    assert one.intersection(hall).area < 1e-6
    assert one.distance(hall) < 1e-6, "and they share the wall"


def test_only_numbered_rooms_have_labels_and_tags_have_theirs():
    texts = sorted(l.text for l in build(SHIP).labels)
    assert texts == ["1", "2", "3", "4", "A", "A"]


def test_the_ways_of_a_deck():
    out = build(SHIP)
    assert set(out.exits["1"]) == {"2", "hall"}
    assert set(out.exits["2"]) == {"1", "<"}
    assert set(out.exits["3"]) == {"4", "hall"}
    styles = [c[4] for r in out.level.rooms for c in r.shape.cuts]
    assert sorted(styles) == ["", "iris", "sliding", "sliding"]
    (gap,) = out.level.hull.cuts
    assert gap[4] == "" and math.dist(gap[:2], gap[2:4]) == pytest.approx(
        2, abs=0.2)


def test_a_door_lies_along_a_curved_wall():
    level = build(SHIP).level
    one = next(r for r in level.rooms if r.id == "1")
    iris = next(c for r in level.rooms for c in r.shape.cuts if c[4] == "iris")
    centre = (16 + MARGIN, 11 + MARGIN)
    for end in (iris[:2], iris[2:4]):
        assert math.dist(end, centre) == pytest.approx(4.5, abs=0.02)
    assert one.shape.polygon.boundary.length > 25


def test_teleporters_of_a_tag_lead_to_each_other():
    pairs = build(SHIP).level.teleporter_pairs
    ((a, b), (c, d)) = pairs.items()
    assert (a, b) == (d, c)
    level = build(SHIP).level
    assert level.tile_at(*a).feature == "teleporter_pad"


def test_things_in_a_ring_look_at_its_middle():
    pods = [d for d in build(SHIP).level.decor if d.thing == "cryo-pod"]
    assert len(pods) == 8
    for pod in pods:
        x, y = (pod.x + 0.5 + pod.dx - MARGIN - 16,
                pod.y + 0.5 + pod.dy - MARGIN - 11)
        assert math.hypot(x, y) == pytest.approx(3.5, abs=0.05)
        a = math.radians(pod.turn)
        front = (-math.sin(a), math.cos(a))
        assert front[0] * x + front[1] * y == pytest.approx(-3.5, abs=0.05)


def test_what_is_at_the_centre_is_there_and_the_number_beside_it():
    out = build(SHIP)
    (core,) = [d for d in out.level.decor if d.thing == "reactor"]
    middle = (16 + MARGIN, 11 + MARGIN)
    assert (core.x + 0.5 + core.dx, core.y + 0.5 + core.dy) == (
        pytest.approx(middle))
    (number,) = [l for l in out.labels if l.text == "1"]
    assert math.dist((number.x, number.y), middle) > 1.3
    placed = SHIP.replace("shape: circle 9 at 16:11", (
        "shape: circle 9 at 16:11\n    number: 14:12.5"))
    (number,) = [l for l in build(placed).labels if l.text == "1"]
    assert (number.x - MARGIN, number.y - MARGIN) == pytest.approx((14, 12.5))


def test_things_along_an_arc_about_a_point():
    text = SHIP.replace(
        "floor: hex-plate}",
        "floor: hex-plate, things: "
        "[bunk x3 in ring 13 about 16:11 from 240 to 300 facing out]}")
    bunks = [d for d in build(text).level.decor if d.thing == "bunk"]
    spots = [(round(d.x + 0.5 + d.dx - MARGIN - 16, 2),
              round(d.y + 0.5 + d.dy - MARGIN - 11, 2)) for d in bunks]
    assert spots == [(-5.63, 3.25), (-6.5, 0.0), (-5.63, -3.25)]
    assert [round(d.turn) for d in bunks] == [60, 90, 120]


def test_stairs_can_stand_on_a_point():
    out = build(SHIP.replace("lift at 9:11", "lift on 9:11 size 2"))
    ((at, look),) = out.level.stair_looks.items()
    assert (at[0] + 0.5 + look.dx, at[1] + 0.5 + look.dy) == (
        9 + MARGIN, 11 + MARGIN)
    assert (look.style, look.size) == ("lift", 2)


def test_the_number_keeps_off_the_stairs():
    out = build(SHIP.replace("lift at 9:11", "lift on 10:11 size 2"))
    (number,) = [l for l in out.labels if l.text == "2"]
    assert math.dist((number.x, number.y), (10 + MARGIN, 11 + MARGIN)) > 1.4


def test_a_deck_is_drawn_for_both():
    out = build(SHIP)
    dm, ink = draw_level(out), draw_level(out, ink=True)
    assert dm.svg != ink.svg
    players = draw_level(out, audience="players")
    assert players.labels == []


def test_players_do_not_see_past_a_secret_wall():
    secret = SHIP.replace("1-hall sliding", "1-hall secret")
    out = build(secret)
    from nhc.authoring.draw import _what_players_see
    seen = {r.id for r in _what_players_see(out).rooms}
    assert seen == {"1", "2"}
    assert {r.id for r in _what_players_see(build(SHIP)).rooms} == {
        "1", "2", "hall", "3", "4"}


@pytest.mark.parametrize("old, new, says", [
    ("ellipse 30x20", "elipse 30x20", 'no shape is called "elipse"'),
    ("1-2 iris", "1-3 iris", "rooms 1 and 3 share no wall"),
    ("1-2 iris", "1-2 irs", 'no door is called "irs"'),
    ("1-2 iris", "1-9 iris", "there is no room 9"),
    ("bulk: machinery", "bulk: machin", 'no floor is called "machin"'),
    ("pipe 0.4", "pip 0.4", 'no run is called "pip"'),
    ("circle 9 at 16:11", "circle 9 at 60:11", "room 1 is not in the hull"),
    ("teleporter on 23:14, tag: A", "teleporter on 23:14, tag: B",
     'nothing else is tagged "A"'),
    ("ellipse 30x20 at 16:11", "ellipse 30x20 at 6:11",
     "starts at 0:0"),
    ("shape: circle 9 at 16:11", "floor: oak", "room 1 has no shape"),
])
def test_what_is_wrong_on_a_deck(old, new, says):
    assert old in SHIP
    text = SHIP.replace(old, new, 1)
    if new == "floor: oak":
        text = text.replace("    floor: radial-plate\n", "")
    assert says in wrong(text)


def test_rings_and_exact_places_in_words():
    phrase = parse_phrase("cryo-pod x6 in ring 7 from 30 facing in")
    assert (phrase.where, phrase.arg, phrase.count) == ("ring", "7,30,,,", 6)
    phrase = parse_phrase("console on 3.5:2 turned 45")
    assert (phrase.where, phrase.arg, phrase.turn) == ("on", "3.5,2", 45)
    with pytest.raises(PlacingError):
        parse_phrase("console x2 on 3:2")


CHAPEL = """
place: capella
deck: {hull: [rect 12x7 at 8:6, wedge 7 at 14:6 from 0 to 180], walls: stone}
floor: flagstone
rooms:
  1: {name: La nau, shape: rect 12x7 at 8:6, things: [bench x4 in rows 2x2]}
  2: {name: L'absis, shape: wedge 7 at 14:6 from 0 to 180, things: [altar at centre]}
ways: [1-2 archway wide 2, 1-out oak at 2:6, 1-out window wide 3 at 8:2.5,
       2-out window wide 4 at 17.5:6]
"""


def test_a_hull_of_stone_is_a_house():
    out = build(CHAPEL)
    level = out.level
    assert (level.hull.walls, level.hull.buried) == ("stone", False)
    one, two = level.rooms
    assert (one.walls, one.floor) == ("partition", "flagstone")
    covered = one.shape.polygon.area + two.shape.polygon.area
    assert covered == pytest.approx(level.hull.polygon.area, rel=0.01)
    drawn = draw_level(out).svg
    buried = build(CHAPEL.replace("walls: stone", "walls: stone, buried: yes"))
    assert len(draw_level(buried).svg) > len(drawn), "with rock about it"


def test_a_room_in_the_rock_is_drawn_as_a_cave():
    """Floor, broken grid, cracks and loose stones, as on a cave level;
    the rooms in the hull keep their plates, with no stones on them."""
    from nhc.rendering.emit.stamp import (
        BIT_CRACKS, BIT_GRID_LINES, BIT_SCRATCHES)
    from nhc.rendering.ir._fb.FixtureKind import FixtureKind
    from nhc.rendering.ir._fb.FixtureOp import FixtureOpT
    from nhc.rendering.ir._fb.FloorIR import FloorIRT
    from nhc.rendering.ir._fb.MaterialFamily import MaterialFamily
    from nhc.rendering.ir._fb.PaintOp import PaintOpT
    from nhc.rendering.ir._fb.StampOp import StampOpT
    from nhc.rendering.ir_emitter import build_floor_ir

    level = build(SHIP).level
    rock = next(r for r in level.rooms if r.id == "4")
    assert rock.floor == "cave"
    ops = [e.op for e in FloorIRT.InitFromPackedBuf(
        bytes(build_floor_ir(level))).ops]
    floors = {op.regionRef: op.material.family for op in ops
              if isinstance(op, PaintOpT)}
    assert floors[b"4"] == MaterialFamily.Cave
    assert floors[b"1"] == MaterialFamily.Metal
    wear = {op.regionRef: op.decoratorMask for op in ops
            if isinstance(op, StampOpT)}
    cave = BIT_GRID_LINES | BIT_CRACKS | BIT_SCRATCHES
    assert wear[b"4"] & cave == cave
    stones = [(a.x, a.y) for op in ops if isinstance(op, FixtureOpT)
              and op.kind == FixtureKind.LooseStone for a in op.anchors]
    assert stones, "loose stones lie in the cave"
    assert set(stones) <= rock.floor_tiles(), "and nowhere in the ship"


def test_windows_are_panes_along_the_wall_and_no_way_through():
    out = build(CHAPEL)
    panes = [c for c in out.level.hull.cuts if c[4] == "window"]
    assert len(panes) == 2 + 3
    for x0, y0, x1, y1, _ in panes:
        assert 1.2 < math.dist((x0, y0), (x1, y1)) < 1.6
    assert out.exits["2"] == ["1"] and set(out.exits["1"]) == {"2", ""}
    assert "a window looks out" in wrong(
        CHAPEL.replace("1-2 archway wide 2", "1-2 window"))


def test_teleporters_can_lead_to_another_level():
    place = parse_place("""
place: torre
levels:
  dalt:
    deck: {hull: circle 12 at 8:8}
    stairs: {">": hatch on 8:8}
    rooms: {1: {shape: circle 10 at 8:8, things: [{thing: teleporter on 5:8, tag: A}]}}
  baix:
    deck: {hull: circle 16 at 9:9}
    stairs: {"<": hatch on 9:9}
    rooms: {2: {shape: circle 14 at 9:9, things: [{thing: teleporter on 13:9, tag: A}]}}
""")
    top, low = (c.level for c in compile_place(place))
    ((a, depth),) = top.teleporter_depths.items()
    ((b, back),) = low.teleporter_depths.items()
    assert (depth, back) == (low.depth, top.depth)
    assert (top.stair_targets[a], low.stair_targets[b]) == (b, a)
    assert not top.teleporter_pairs


def test_a_number_keeps_off_the_letters():
    out = build(SHIP.replace("teleporter on 23:14", "teleporter on 25.6:11.8 size 2"))
    where = {l.text: (l.x, l.y) for l in out.labels if l.text == "3"}
    for letter in (l for l in out.labels if l.text == "A"):
        assert math.dist(where["3"], (letter.x, letter.y)) > 1

