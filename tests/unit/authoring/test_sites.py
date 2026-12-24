"""Outdoor plans and the floors of buildings."""

from __future__ import annotations

import pytest

from nhc.authoring import PlaceError, compile_level, parse_place
from nhc.authoring.compile import MARGIN
from nhc.authoring.draw import draw_level
from nhc.dungeon.model import (
    CircleShape, LShape, PolygonShape, RectShape, SurfaceType, Terrain,
)
from nhc.dungeon.placing import covered, spread

VILLAGE = """
place: poble
outdoors: {ground: grass, road: brick, enclosure: {is: palisade, gates: [south]}}
plan: |
  ======   =====
  ==1===   ==2==   T
  ======#  ===
        ####==   ~~~
        #   ==  ~~~~
        #        ~~
        #  12
marks: {T: tree}
things: [tree x4, bush x5]
buildings:
  1: {name: Hostal, roof: "slate gable #334455", walls: brick}
  2: Ferreria
  12: {name: Plaça}
"""

HOUSE = """
place: casa
start: baixa
levels:
  alta:
    footprint: circle 11
    stairs: {">": at west wall}
    rooms: {1: {name: Biblioteca, floor: oak}}
  baixa:
    footprint: rect 15x11
    interior: tavern
    entrance: south
    stairs: {"<": in corner ne}
    rooms: {1: {name: Sala, dress: tavern}}
"""


def build(text: str, level: str = ""):
    return compile_level(parse_place(text, "t.yaml"), level)


def wrong(text: str) -> str:
    with pytest.raises(PlaceError) as e:
        build(text)
    return str(e.value)


def test_roofs_are_buildings():
    out = build(VILLAGE)
    one, two = out.site.buildings
    assert (one.id, type(one.base_shape)) == ("1", RectShape)
    assert (one.roof_material, one.roof_style, one.roof_tint,
            one.wall_material) == ("slate", "gable", "#334455", "brick")
    assert isinstance(two.base_shape, (PolygonShape, LShape))
    assert two.wall_material == "stone"
    assert [(l.text, l.name.in_language()) for l in out.labels] == [
        ("1", "Hostal"), ("2", "Ferreria"), ("12", "Plaça")]


def test_the_ground_of_a_village():
    level = build(VILLAGE).level
    kinds = [(t.terrain, t.surface_type) for _, _, t in level.iter_world()]
    # The road and the pond at the rim go on to the edge of the map.
    assert kinds.count((Terrain.FLOOR, SurfaceType.STREET)) == 8 + MARGIN
    assert kinds.count((Terrain.WATER, SurfaceType.NONE)) == 9 + 2 * MARGIN
    assert kinds.count((Terrain.GRASS, SurfaceType.FIELD)) > 100
    trees = [(x, y) for x, y, t in level.iter_world()
             if t.feature == "tree"]
    assert len(trees) == 5


def test_a_gate_opens_where_the_road_leaves():
    enclosure = build(VILLAGE).site.enclosure
    ((edge, along, half),) = enclosure.gates
    width = enclosure.polygon[1][0] - enclosure.polygon[0][0]
    assert edge == 2, "south"
    assert (1 - along) * width == pytest.approx(6.5), "under the road"


def test_an_outdoor_map_is_drawn():
    out = build(VILLAGE)
    assert len({draw_level(out).svg, draw_level(out, ink=True).svg,
                draw_level(out, audience="players").svg}) == 3


def test_what_is_wrong_outdoors():
    assert 'unknown mark "Z" outdoors' in wrong(
        VILLAGE.replace("~~~~", "~~Z~"))
    assert 'a roof is not "slat" (did you mean "slate"?)' in wrong(
        VILLAGE.replace("slate", "slat"))
    assert "buildings stand outdoors" in wrong(
        "place: x\nplan: |\n  1\nbuildings: {1: Casa}\n")
    assert "7 is not on the plan" in wrong(VILLAGE.replace("  2: F", "  7: F"))
    assert "buildings 1 and 2 touch" in wrong(
        "place: x\noutdoors: grass\nplan: |\n  =1==2=\n")


def test_a_floor_by_its_footprint():
    out = build(HOUSE)
    (room,) = out.level.rooms
    assert isinstance(room.shape, CircleShape)
    assert (room.name, room.floor) == ("Biblioteca", "oak")
    assert out.exits == {"1": [">"]} and len(out.stairs[">"]) == 1
    assert out.site.buildings[0].wall_material == "stone"


def test_an_interior_is_divided_as_the_generator_would():
    out = build(HOUSE, "baixa")
    level = out.level
    assert len(level.rooms) >= 2 and level.interior_edges
    assert [r.id for r in level.rooms] == [
        str(i + 1) for i in range(len(level.rooms))]
    assert sum(ways.count("") for ways in out.exits.values()) == 1, (
        "one way out")
    reached, todo = {"1"}, ["1"]
    while todo:
        for near in out.exits[todo.pop()]:
            if near.isdigit() and near not in reached:
                reached.add(near)
                todo.append(near)
    assert len(reached) == len(level.rooms), "every room can be reached"
    assert {d.thing for d in level.decor} >= {"round-table"}
    again = build(HOUSE, "baixa").level
    assert again.interior_edges == level.interior_edges


INN = """
place: fonda
footprint: rect 9x7
walls: brick
interior: |
  111111222
  111111222
  111111222
  555555555
  333334aaa
  333334aaa
  333334aaa
ways: [1-2, 1-5, 3-5 at 2:5, 4-5, 10-5, 1-north, 10-east at 9:7]
rooms: {1: Menjador, 10: {things: [bed at south wall]}}
"""


def test_an_interior_can_be_drawn():
    out = build(INN)
    level = out.level
    assert {r.id: (r.rect.width, r.rect.height) for r in level.rooms} == {
        "1": (6, 3), "2": (3, 3), "5": (9, 1), "3": (5, 3), "4": (1, 3),
        "10": (3, 3)}
    assert out.exits == {
        "1": ["2", "5", ""], "2": ["1"], "3": ["5"], "4": ["5"],
        "5": ["1", "3", "4", "10"], "10": ["5", ""]}
    # The wall between two rooms runs all along them, door and all.
    assert sum(side == "west" and x == MARGIN + 6 and y < MARGIN + 3
               for x, y, side in level.interior_edges) == 3
    # In the middle of the wall they share, unless it says where.
    doors = {(x - MARGIN, y - MARGIN, t.door_side)
             for x, y, t in level.iter_world() if t.feature == "door_closed"}
    assert {(6, 1, "west"), (1, 4, "north"), (2, 0, "north"),
            (8, 6, "east")} <= doors
    assert len(doors) == 7
    assert sorted(l.text for l in out.labels) == [
        "1", "10", "2", "3", "4", "5"]
    assert out.site.buildings[0].wall_material == "brick"
    assert out.site.buildings[0].interior_wall_material == "wood"
    draw_level(out, ink=True)


def test_a_drawn_interior_of_one_room_keeps_its_number():
    out = build("place: x\nfootprint: rect 4x3\ninterior: |\n"
                "  4444\n  4444\n  4444\nways: [4-south]\n")
    assert [l.text for l in out.labels] == ["4"]


def test_a_drawn_interior_has_windows():
    text = INN.replace("ways: [", "ways: [2-north window, 2-east window at 9:3, ")
    out = build(text)
    assert [(x - MARGIN, y - MARGIN, side) for x, y, side
            in out.level.windows] == [(7, 0, "north"), (8, 2, "east")]
    assert out.exits == build(INN).exits, "nobody goes through them"
    assert draw_level(out).svg != draw_level(build(INN)).svg
    assert "a window looks out by a side" in wrong(
        INN.replace("[1-2", "[1-2 window"))


def test_what_is_wrong_in_a_drawn_interior():
    assert "does not fill its footprint" in wrong(
        INN.replace("rect 9x7", "rect 9x8"))
    assert "room 3 is not a rectangle" in wrong(
        INN.replace("  333334aaa\nways", "  333344aaa\nways"))
    assert "rooms 2 and 4 share no wall" in wrong(
        INN.replace("[1-2", "[2-4"))
    assert "there is no room 7" in wrong(INN.replace("[1-2", "[1-7"))
    assert "room 4 has no outer wall to the north" in wrong(
        INN.replace("1-north", "4-north"))
    assert "no wall between rooms 3 and 5 at 5:1" in wrong(
        INN.replace("2:5", "5:1"))
    assert 'a way joins two rooms, like "1-2"' in wrong(
        INN.replace("[1-2", "[1+2"))
    assert '"ways" goes with a drawn interior' in wrong(
        HOUSE.replace("    entrance: south", "    ways: [1-2]"))
    assert "room 8 is not in the interior" in wrong(
        INN.replace("{1: Menjador", "{8: Menjador"))


def test_what_is_wrong_indoors():
    assert "a footprint is a shape and a size" in wrong(
        HOUSE.replace("circle 11", "round 11"))
    assert 'no interior is called "taver"' in wrong(
        HOUSE.replace("interior: tavern", "interior: taver"))
    assert '"entrance" goes with a footprint' in wrong(
        "place: x\nentrance: south\nplan: |\n  1\n")
    text = HOUSE.replace("rooms: {1: {name: Sala", "rooms: {9: {name: Sala")
    with pytest.raises(PlaceError, match="this interior has rooms 1 to"):
        build(text, "baixa")


def test_the_entrance_and_inner_doors_are_drawn():
    out = build(HOUSE, "baixa")
    with_doors = draw_level(out).svg
    for _, _, tile in out.level.iter_world():
        if tile.feature and "door" in tile.feature:
            tile.door_side = ""
    assert draw_level(out).svg != with_doors


def test_fields_and_grounds_in_any_language():
    level = build("""
place: mas
outdoors: {ground: herba seca, road: terra}
plan: |
  bbbb#.mmm
  bbbb#.mmm
  ......mmm
  vv...hhhh
  vv...hhhh
  vv...hhhh
marks: {b: blat, m: mud, v: vineyard, h: {thing: huerto, facing: north}}
""").level
    assert level.metadata.ground == "dry-grass"
    by_kind = {p.kind: p for p in level.patches}
    assert set(by_kind) == {"wheat", "mud", "vineyard", "vegetables"}
    assert by_kind["vineyard"].upright, "rows run along the field"
    assert by_kind["vegetables"].upright, "or as told"
    assert not by_kind["wheat"].upright
    assert by_kind["mud"].soft and not by_kind["wheat"].soft
    assert not level.decor
    assert 'mean "wheat"' in wrong(
        'place: t\noutdoors: wheet\nplan: "..."')


def test_a_room_may_have_a_patch_of_ground():
    level = build('place: t\nplan: |\n  1...\n  .ff.\n'
                  'marks: {f: fang}').level
    (patch,) = level.patches
    assert patch.kind == "mud" and len(patch.squares) == 2


def test_a_wrong_mark_is_told_of_once():
    said = wrong('place: t\nplan: |\n  1qqq\n  qqqq')
    assert said.count('unknown mark "q"') == 1
    said = wrong('place: t\noutdoors: grass\nplan: |\n  qqq\n  qqq')
    assert said.count('unknown mark "q"') == 1
    said = wrong('place: t\nplan: |\n  1qqq\nmarks: {q: nonsense}')
    assert "unknown mark" not in said and "nonsense" in said


def test_letters_that_mean_nothing_outdoors_are_free_there():
    level = build('place: t\noutdoors: grass\nplan: |\n  sss\n  sss\n'
                  'marks: {s: stubble}').level
    assert level.patches[0].kind == "stubble"
    assert "secret door" in wrong(
        'place: t\nplan: "1ss"\nmarks: {s: stubble}')


def test_scattered_things_keep_off_the_crops():
    level = build('place: t\noutdoors: grass\nplan: |\n'
                  + '  wwwwww......\n' * 8
                  + 'marks: {w: wheat}\nthings: [hayrick x9, bush x6]').level
    (field,) = level.patches
    assert len(level.decor) >= 9
    assert not field.squares & {(d.x, d.y) for d in level.decor}
    assert not any(level.tile_at(*s).feature for s in field.squares)


def test_a_building_has_walls_to_stop_at():
    """Not only drawn: the game goes by the squares."""
    for level_id in ("alta", "baixa"):
        level = build(HOUSE, level_id).level
        floor = {(x, y) for x, y, t in level.iter_world()
                 if t.terrain is Terrain.FLOOR}
        for x, y in floor:
            for i in (-1, 0, 1):
                for j in (-1, 0, 1):
                    near = (x + i, y + j)
                    assert near in floor or (
                        level.tile_at(*near).terrain is Terrain.WALL)


WALLED = """
place: vila
outdoors:
  ground: grass
  road: cobblestone
  enclosure:
    - {is: fortification, corners: round, around: [3:3, 12:3, 12:9, 3:9]}
    - {is: palisade, around: [5:4, 9:4, 10:6, 5:7]}
plan: |
  ..............
  ..............
  ..............
  ....==........
  ....==........
  ....##########
  ......#.......
  ......#.......
  ......#.......
  ......#...====
"""


def test_walls_go_around_what_the_author_says():
    """Several, one inside another, with houses left outside them all."""
    site = build(WALLED).site
    outer, (inner,) = site.enclosure, site.inner_walls
    assert (outer.kind, inner.kind) == ("fortification", "palisade")
    assert len(inner.polygon) == 4
    xs = [x for x, _ in outer.polygon]
    assert max(xs) - min(xs) == 9
    assert draw_level(build(WALLED)).svg != draw_level(
        build(WALLED.replace("    - {is: palisade, around: "
                             "[5:4, 9:4, 10:6, 5:7]}\n", ""))).svg


def test_a_gate_opens_wherever_a_road_goes_through_a_wall():
    outer = build(WALLED).site.enclosure
    assert sorted(edge for edge, *_ in outer.gates) == [1, 2], "east, south"


def test_what_is_wrong_with_a_wall():
    assert "three corners" in wrong(
        WALLED.replace("around: [5:4, 9:4, 10:6, 5:7]", "around: [5:4, 9:4]"))
    assert "two numbers" in wrong(WALLED.replace("[3:3,", "[here,"))
    assert "by itself" in wrong(WALLED.replace(
        ", around: [5:4, 9:4, 10:6, 5:7]", ", gates: [south]"))


HARBOUR = """
place: port
outdoors: {ground: grass, road: cobblestone}
plan: |
  ......~~~~..====
  ......~~~~..====
  ......~~~~......
  ######~~~~######
  ......~~~~......
  ......~~~~~~~~~~
  ......~~~~~~~~~~
things: [bridge at 7:4 long 4 facing south, jetty at 13:6 deep 2, boat at 15:7]
"""


def test_an_exact_square_outdoors_may_be_water_or_road():
    """Counted on the plan itself, so that rivers get bridges and ports, boats."""
    level = build(HARBOUR).level
    at = {d.thing: (d.x - MARGIN, d.y - MARGIN) for d in level.decor}
    assert set(at) == {"bridge", "jetty", "boat"}
    assert at["boat"] == (14, 6)
    bridge = next(d for d in level.decor if d.thing == "bridge")
    assert {(x - MARGIN, y - MARGIN) for x, y in covered(bridge) | spread(
        bridge)} == {(6, 3), (7, 3), (8, 3), (9, 3)}


def test_no_thing_stands_on_a_roof():
    assert "outside" in wrong(HARBOUR.replace("15:7", "15:1"))
