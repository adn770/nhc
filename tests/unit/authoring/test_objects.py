"""Stairs by kind, things of several squares, lava, and the index."""

from __future__ import annotations

import pytest

from nhc.authoring import PlaceError, compile_level, parse_place
from nhc.authoring.__main__ import main
from nhc.authoring.freeze import freeze
from nhc.dungeon.model import Decor, Terrain
from nhc.rendering.emit.fixture import stair_heading
from nhc.rendering.things import THINGS

CAVE = """
place: cova
stairs: {"<": shaft, ">": spiral going south size 2}
plan: |
  .<....LL.
  ..1...LL.
  ......CC.
  TTT..>.b.
  .........
marks: {T: {thing: table, join: yes}, L: lava, C: abisme, b: barrel}
"""

TOWER = """
place: torre
levels:
  dalt:
    footprint: circle 11
    stairs: {">": spiral at west wall}
  baix:
    footprint: circle 11
    stairs: {"<": spiral at west wall, ">": trapdoor at 8:8}
"""


def build(text: str, level: str = ""):
    return compile_level(parse_place(text, "t.yaml"), level)


def wrong(text: str) -> str:
    with pytest.raises(PlaceError) as e:
        build(text)
    return str(e.value)


def test_stairs_of_a_plan_may_say_what_they_are():
    level = build(CAVE).level
    looks = {level.tile_at(*at).feature: look
             for at, look in level.stair_looks.items()}
    assert looks["stairs_up"].style == "shaft"
    down = looks["stairs_down"]
    assert (down.style, down.going, down.size) == ("spiral", "south", 2.0)


def test_stairs_of_a_tower_go_into_its_wall():
    for name in ("dalt", "baix"):
        level = build(TOWER, name).level
        for at, look in level.stair_looks.items():
            if look.style == "spiral":
                assert stair_heading(level, *at) == "west"
    assert {k.style for k in level.stair_looks.values()} == {
        "spiral", "trapdoor"}


def test_lava_and_chasms_are_marks():
    level = build(CAVE).level
    count = [t.terrain for t in level.iter_tiles()]
    assert count.count(Terrain.LAVA) == 4
    assert count.count(Terrain.CHASM) == 2
    assert not [d for d in level.decor if d.thing not in ("table", "barrel")]


def test_a_mark_may_be_one_thing_drawn_large():
    level = build(CAVE).level
    (table,) = [d for d in level.decor if d.thing == "table"]
    assert (table.long, table.deep, table.dx) == (3, 1, 0.0)
    tall = build("place: t\nplan: |\n  .1.r\n  ...r\n"
                 "marks: {r: {thing: rug, join: yes}}").level.decor[0]
    assert (tall.long, tall.deep, tall.dy) == (2, 1, 0.5)
    assert tall.facing in ("east", "west")


@pytest.mark.parametrize("text, says", [
    ('place: t\nstairs: {"<": spyral}\nplan: "<1."', 'mean "spiral"'),
    ('place: t\nstairs: {">": ladder}\nplan: "<1."', 'no ">" on the plan'),
    ('place: t\nstairs: {"<": at west wall}\nplan: "<1."',
     "the plan shows where"),
    ('place: t\nplan: "1.T"\nmarks: {T: {thing: barrel, join: yes}}',
     "one shape"),
    ('place: t\nplan: |\n  1TT\n  .T.\n'
     'marks: {T: {thing: table, join: yes}}', "a rectangle"),
    ('place: t\nplan: "1.."\nrooms: {1: {things: [bridge long 9]}}',
     "1 to 8 squares"),
    ('place: t\nplan: "1.."\nrooms: {1: {things: [table long 4]}}',
     "no room for"),
])
def test_what_is_wrong_is_said(text, says):
    assert says in wrong(text)


def test_levels_whose_stairs_do_not_meet_are_told_of(tmp_path, capsys):
    """Stairs down to a level with none up leave it cut off."""
    path = tmp_path / "t.yaml"
    path.write_text("place: t\nlevels:\n  a: {plan: '1.>'}\n"
                    "  b: {plan: '1..'}\n", encoding="utf-8")
    assert main(["check", str(path)]) == 0
    assert '"a" has 1 stairs down and "b" 0 up' in capsys.readouterr().out


def test_freezing_keeps_big_things_stairs_and_lava():
    compiled = build(CAVE)
    level = compiled.level
    level.decor.append(Decor("rug", 7, 4, long=2, deep=2, dx=0.5, dy=0.5))
    again = build(freeze(level, "x", 1)).level

    def big(lv):
        return sorted((d.thing, d.long, d.deep) for d in lv.decor
                      if d.long > 1 or d.deep > 1)
    assert big(again) == big(level) == [("rug", 2, 2), ("table", 3, 1)]
    assert sorted(k.style for k in again.stair_looks.values()) == [
        "shaft", "spiral"]
    assert ([t.terrain for t in again.iter_tiles()].count(Terrain.LAVA)
            == 4)


def test_the_index_shows_everything(tmp_path, capsys):
    out = tmp_path / "index.svg"
    assert main(["things", "--sheet", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    for thing in THINGS:
        assert f">{thing}<" in text
    for word in ("flagstone", "spiral", "Furniture", "lava"):
        assert f">{word}<" in text


def test_a_fountain_is_frozen_where_it_stood():
    level = build("place: t\nplan: |\n  ......\n  .FF.1.\n  .FF...\n"
                  "marks: {F: {thing: fountain, join: yes}}").level
    (was,) = level.decor
    assert (was.long, was.deep, was.dx, was.dy) == (2, 2, 0.5, 0.5)
    (now,) = build(freeze(level, "x", 1)).level.decor
    assert (now.thing, now.x, now.y, now.dx, now.dy) == (
        "fountain", was.x, was.y, 0.5, 0.5)
    assert "2 squares each way" in wrong(
        "place: t\nplan: '1.FFF.'\n"
        "marks: {F: {thing: fountain, join: yes}}")


def test_things_can_be_told_of_and_hold_treasure():
    level = build("""
place: t
plan: |
  .....
  ..1.D
  .....
marks: {D: {thing: desk, look: {ca: Papers.}, holds: potion_healing}}
rooms:
  1:
    things:
      - {thing: chest at west wall, look: Té un pany nou., holds: [{silver: 120}, rope]}
      - table
""").level
    kept = {d.thing: d for d in level.decor}
    assert kept["chest"].look == "Té un pany nou."
    assert kept["chest"].holds == (("gold", "12d1"), ("rope", ""))
    assert kept["desk"].holds == (("potion_healing", ""),)
    assert kept["desk"].look == "Papers." and not kept["table"].look


def test_nobody_is_put_on_top_of_the_furniture():
    for seed in range(6):
        level = build(f"""
place: t
seed: {seed}
plan: |
  .....
  ..1..
  .....
  .....
rooms: {{1: {{things: [table at 2:3 long 2, crate x3], creatures: [skeleton x6]}}}}
""").level
        from nhc.dungeon.placing import covered
        under = {s for d in level.decor for s in covered(d)}
        assert not under & {(e.x, e.y) for e in level.entities}
