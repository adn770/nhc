"""From a place file to a level, and from a level to a map."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from PIL import Image

from nhc.authoring import (
    PlaceError, compile_level, compile_place, load_place, parse_place,
)
from nhc.authoring.__main__ import main
from nhc.authoring.bestiary import find_creature
from nhc.authoring.draw import _what_players_see, draw_level, to_png
from nhc.dungeon.generators.cellular import CaveShape
from nhc.rendering.ir._fb.FloorIR import FloorIRT
from nhc.rendering.ir_emitter import build_floor_ir
from nhc.dungeon.model import (
    CircleShape, OctagonShape, PolygonShape, RectShape, SurfaceType,
    Terrain,
)

PLACE = """
place: celler
name: {ca: El celler, en: The cellar}
seed: 4
plan: |
   .......     .....
   .<.1...+###+..2..
   .......     ..A..
   .......       +
                 s
               .....
               ..3..
               ..~~.
rooms:
  1:
    name: Rebost
    dress: kitchen
    creatures: [esquelet x2]
    treasure: [{gold: 2d6}]
  2: {name: Capella, floor: flagstone, read: Fa fred., things: [brazier in corners]}
marks: {A: altar}
doors:
  default: oak
  1-2: {is: iron, state: locked}
"""


def build(text: str = PLACE, level: str = ""):
    return compile_level(parse_place(text, "t.yaml"), level)


def wrong(text: str) -> str:
    with pytest.raises(PlaceError) as e:
        build(text)
    return str(e.value)


def test_a_level_is_built_from_the_plan():
    out = build(PLACE)
    level = out.level
    assert [r.id for r in level.rooms] == ["1", "2", "3"]
    assert {t.feature for _, _, t in level.iter_world()} >= {
        "stairs_up", "door_closed", "door_locked"}
    assert out.exits["1"] == ["2", "<"]
    assert level.rooms[0].tags[0] == "entry"
    two = level.rooms[1]
    assert (two.floor, two.description) == ("flagstone", "Fa fred.")
    things = {d.thing for d in level.decor}
    assert {"altar", "brazier", "hearth"} <= things
    skeletons = [e for e in level.entities if e.entity_id == "skeleton"]
    assert len(skeletons) == 2
    assert all((e.x, e.y) in level.rooms[0].floor_tiles()
               for e in skeletons)
    gold = next(e for e in level.entities if e.entity_id == "gold")
    assert gold.extra["gold_dice"] == "2d6"


def test_doors_by_the_rooms_they_join():
    level = build(PLACE).level
    doors = {(t.feature, t.door_style, t.door_side)
             for _, _, t in level.iter_world()
             if t.feature and "door" in t.feature}
    assert doors == {("door_locked", "iron", "west"),
                     ("door_locked", "iron", "east"),
                     ("door_closed", "oak", "north"),
                     ("door_secret", "oak", "south")}


def test_water_is_water_and_passages_are_passages():
    level = build(PLACE).level
    kinds = [(t.terrain, t.surface_type) for _, _, t in level.iter_world()]
    assert kinds.count((Terrain.WATER, SurfaceType.NONE)) == 2
    assert kinds.count((Terrain.FLOOR, SurfaceType.CORRIDOR)) == 7


@pytest.mark.parametrize("rows, shape", [
    ("...\n.1.\n...", RectShape),
    (" ..... \n.......\n.......\n...1...\n.......\n.......\n ..... ",
     PolygonShape),
    ("   .   \n ..... \n ..... \n...1...\n ..... \n ..... \n   .   ",
     CircleShape),
])
def test_shapes_are_recognised(rows, shape):
    text = "place: x\nplan: |\n" + "\n".join(
        "  " + r for r in rows.split("\n"))
    assert type(build(text).level.rooms[0].shape) is shape


def test_an_octagon_is_recognised():
    squares = OctagonShape().floor_tiles(
        build("place: x\nplan: |\n  1").level.rooms[0].rect.__class__(
            0, 0, 9, 9))
    rows = ["".join("." if (x, y) in squares else " " for x in range(9))
            for y in range(9)]
    rows[4] = "....1...."
    text = "place: x\nplan: |\n" + "\n".join("  " + r for r in rows)
    assert type(build(text).level.rooms[0].shape) is OctagonShape
    assert "not a circle" in wrong(
        text + "\nrooms:\n  1: {shape: circle}\n")


def test_caves():
    out = build("place: x\nwalls: cave\nplan: |\n  ......\n  .1.....\n"
                "     ....2.\n")
    assert all(isinstance(r.shape, CaveShape) for r in out.level.rooms)
    assert out.level.metadata.theme == "cave"


def test_a_cave_among_worked_rooms():
    """One level may have both, and the mouth is the cave's."""
    text = ("place: x\nplan: |\n  .....   ......@\n  ..1..+##..2...@\n"
            "  .....    ....\nrooms:\n  2: {%sname: Cau}\n")
    out = build(text % "walls: cave, ")
    worked, cave = out.level.rooms
    assert isinstance(worked.shape, RectShape)
    assert isinstance(cave.shape, CaveShape) and cave.name == "Cau"
    assert out.level.mouths
    assert "walls: cave" in wrong(text % "")


def test_a_cave_does_not_wind_into_a_worked_room():
    """Its wall is drawn before the floor of the room, which covers it."""
    out = build("place: x\nplan: |\n  .....   ......\n  ..1..+##..2...\n"
                "  .....    ....\nrooms: {2: {walls: cave}}\n")
    ops = FloorIRT.InitFromPackedBuf(bytes(build_floor_ir(out.level))).ops
    order = [(type(e.op).__name__, e.op.regionRef) for e in ops
             if hasattr(e.op, "regionRef")]
    assert (order.index(("StrokeOpT", b"cave.0"))
            < order.index(("PaintOpT", b"1")))


def test_a_house_may_have_a_secret_door():
    """The referee sees it; the players, a wall, and no room behind."""
    text = ("place: x\nfootprint: rect 6x3\ninterior: |\n  111222\n"
            "  111222\n  111222\nways: [1-south, 1-2%s]\n")
    hidden, plain = build(text % " secret"), build(text % "")
    doors = [t.feature for _, _, t in hidden.level.iter_world()
             if "door" in (t.feature or "")]
    assert sorted(doors) == ["door_closed", "door_secret"]
    seen = [[r.id for r in _what_players_see(out).rooms]
            for out in (hidden, plain)]
    assert seen == [["1"], ["1", "2"]]
    assert "a way joins" in wrong(text % " hidden")


def test_adding_a_room_moves_nothing_in_the_others():
    """Every roll has a seed of its own (design §3.5)."""
    text = PLACE
    before = build(text).level
    after = build(text.replace(
        "marks: {A: altar}", "  3: {dress: crypt}\nmarks: {A: altar}")
    ).level
    one = before.rooms[0].floor_tiles()

    def there(level):
        return ([d for d in level.decor if (d.x, d.y) in one],
                [e for e in level.entities if (e.x, e.y) in one])

    assert there(before) == there(after)


def test_everything_wrong_is_said_at_once():
    said = wrong("""
place: celler
plan: |
   .....
   ..1..
   .....
rooms:
  1:
    flor: oak
    floor: okk
    things: [altra at centre]
  7: {}
""")
    assert 't.yaml:9:5: error: a room has no "flor" ' \
        '(did you mean "floor"?)' in said
    assert 'no floor is called "okk" (did you mean "oak"?)' in said
    assert 'nothing is called "altra"' in said
    assert "room 7 is not on the plan" in said


def test_doors_and_things_that_do_not_fit():
    text = "place: x\nplan: |\n  ...  ...\n  .1.  .2.\n  ...  ...\n"
    assert "no door joins rooms 1 and 2" in wrong(
        text + "doors: {1-2: iron}\n")
    assert "room 1: only" in wrong(
        text + "rooms:\n  1: {things: [crate x30]}\n")


def test_links_between_levels():
    text = """
place: x
levels:
  a: {plan: ".1>", links: {">": b.up}}
  b: {plan: ".1<", links: {"<": a.down}}
"""
    place = parse_place(text)
    assert compile_level(place, "b").level.depth == 2
    assert 'no level is called "c"' in wrong(text.replace("b.up", "c.up"))
    assert "has no stairs down" in wrong(text.replace("b.up", "b.down"))


def test_creatures_by_any_of_their_names():
    assert find_creature("skeleton") == "skeleton"
    assert find_creature("Esquelet") == "skeleton"
    assert find_creature("osgo") == "bugbear"
    assert find_creature("gul (necròfag)") == "ghoul"
    assert find_creature("home de Leng") is None


def test_a_creature_the_game_lacks_is_only_a_warning():
    text = "place: x\nplan: |\n  ...\n  .1.\nrooms:\n  1: {creatures: [%s]}"
    out = build(text % "home de Leng")
    assert not out.level.entities and out.problems[0].warning
    out = build(text % "{is: home de Leng, like: cultist}")
    assert out.level.entities[0].entity_id == "cultist"


# ── Maps ───────────────────────────────────────────────────────


def test_the_referees_map_and_the_players():
    out = build(PLACE)
    referee = draw_level(out)
    players = draw_level(out, audience="players")
    assert [l.text for l in referee.labels] == ["1", "2", "3"]
    assert "<text" in referee.svg and "<text" not in players.svg
    assert not players.labels


def test_hidden_things_are_the_referees():
    text = ("place: x\nplan: |\n  .....\n  ..1..\n  .....\nrooms:\n"
            "  1: {things: [%s]}\n")
    bare = draw_level(build(text % "altar at centre"),
                      audience="players").svg
    hiding = build(
        text % "altar at centre, {thing: trapdoor in corner nw, hidden: yes}")
    assert draw_level(hiding, audience="players").svg == bare
    assert draw_level(hiding, labels=False).svg != bare


def test_ink_is_black_and_white():
    out = build()
    png = to_png(draw_level(out, labels=False, ink=True))
    image = Image.open(io.BytesIO(png)).convert("RGB")
    assert all(max(p) - min(p) <= 2 for p in image.getdata())
    assert image.getpixel((1, 1)) == (255, 255, 255)


def test_the_command_line(tmp_path, capsys):
    path = tmp_path / "celler.yaml"
    path.write_text(PLACE, encoding="utf-8")
    assert main(["check", str(path)]) == 0
    assert "Rebost" in capsys.readouterr().out
    out = tmp_path / "map.svg"
    assert main(["draw", str(path), "--ink", "--json", "-o", str(out)]) == 0
    assert out.read_text().startswith("<?xml")
    about = json.loads(out.with_suffix(".json").read_text())
    assert about["labels"][0]["text"] == "1"
    # (where each room is, for who prints a part of the plan)
    x, y, w, h = about["rooms"]["1"]
    assert x < about["labels"][0]["x"] < x + w <= about["width"]
    assert w == 7 * about["square"] and h > 0
    path.write_text(PLACE.replace("flagstone", "flagstne"))
    assert main(["check", str(path)]) == 1
    assert 'did you mean "flagstone"' in capsys.readouterr().err
    assert main(["things", "altar"]) == 0
    assert "stained-altar" in capsys.readouterr().out


def test_what_lies_behind_a_secret_door_is_not_drawn_for_players():
    text = ("place: x\nplan: |\n  ...\n  <1.%s##\n  ...   #\n"
            "        >\n")
    hiding = build(text % "s")
    unseen = draw_level(hiding, audience="players").svg
    in_sight = draw_level(build(text % "+"), audience="players").svg
    assert len(unseen) < len(in_sight)
    assert hiding.level.tile_at(6, 4).feature == "door_secret", "a copy"
    assert hiding.level.tile_at(9, 6).feature == "stairs_down"


def test_nor_are_the_lines_and_inlays_behind_it():
    text = ("place: x\nruns: [groove through 4.5:1.5 5.5:1.5, root through 0:1 2:1]"
            "\nplan: |\n  ...\n  <1.%s##\n  ...   #\n        >\n")
    for door, lines in (("s", 1), ("+", 2)):
        level = _what_players_see(build(text % door))
        assert len(level.runs) == lines


@pytest.mark.parametrize("name", ["watchtower", "farmstead", "derelict"])
def test_the_examples_are_good_ones(name):
    """The files that the documentation points at have no problems."""
    place = load_place(
        Path(__file__).parents[3] / f"content/examples/{name}.yaml")
    assert not place.warnings
    levels = compile_place(place)
    assert [p for c in levels for p in c.problems if c.spec.id != "hill"
            and "stairs down" not in p.message] == []
    for compiled in levels:
        for audience in ("dm", "players"):
            assert draw_level(compiled, audience=audience).svg


def test_a_room_may_be_just_a_name():
    text = "place: x\nplan: |\n  ...\n  .1.\nrooms:\n  1: %s\n"
    for name in ("Celler", "{ca: Celler, en: Cellar}"):
        assert build(text % name).labels[0].name.in_language("ca") == "Celler"
