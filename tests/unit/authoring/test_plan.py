"""The text plan: rooms, doors, stairs, and what is wrong with them."""

from __future__ import annotations

import textwrap

from nhc.authoring.compile import find_exits
from nhc.authoring.plan import parse_plan


def plan(text: str, **kw):
    return parse_plan(textwrap.dedent(text).strip("\n"), line=10,
                      column=1, **kw)


def messages(p) -> list[str]:
    return [str(x) for x in p.problems]


TWO = """
    .....     .....
    .<1..+###+..2..
    .....     .....
"""


def test_rooms_go_by_their_number():
    p = plan(TWO)
    assert not p.problems
    assert [(r.id, len(r.squares)) for r in p.rooms] == [
        ("1", 15), ("2", 15)]
    assert p.rooms[0].label == (2.0, 1.0)


def test_numbers_of_two_digits_take_two_squares():
    p = plan("....\n.12.\n....")
    assert p.rooms[0].id == "12" and p.rooms[0].label == (1.5, 1.0)
    assert len(p.rooms[0].squares) == 12


def test_doors_hang_on_the_wall_of_their_room():
    p = plan(TWO)
    assert [(d.at, d.side, d.joins) for d in p.doors] == [
        ((5, 1), "west", ("1", "")), ((9, 1), "east", ("2", ""))]


def test_a_door_between_two_rooms_is_the_lower_numbers():
    p = plan("...+...\n.9.+.2.\n...+...".replace("+", " ", 1)
             .replace("...+...", "... ...", 1))
    doors = [d for d in p.doors if d.at == (3, 1)]
    assert doors[0].side == "east" and doors[0].joins == ("2", "9")


def test_exits_follow_passages_and_stairs():
    p = plan("""
        ...     ...
        .1.+###+.2.
        ...  #  ...
             #
           ..+..
           ..3..
             +
             #
             >
    """)
    assert find_exits(p) == {
        "1": ["2", "3"], "2": ["1", "3"], "3": ["1", "2", ">"]}


def test_a_cavern_is_shared_by_its_numbers():
    p = plan("""
        ......
        .1.......
         ........2.
            ......
    """, cave=True)
    assert not p.problems
    one, two = p.rooms
    assert not one.squares & two.squares
    assert len(one.squares | two.squares) == 31
    assert find_exits(p) == {"1": ["2"], "2": ["1"]}


def test_problems_point_at_the_square():
    p = plan(".....\n.1.Z.\n.....")
    assert messages(p) == [
        '11:4: error: unknown mark "Z"; say what it is under "marks"']
    p = plan("......\n.1..2.\n......")
    assert "share one floor" in messages(p)[0]
    p = plan("... ...\n.1. .1.\n... ...")
    assert "room 1 is already on the plan" in messages(p)[0]
    p = plan("...\n.1.\n...\n\n  +##")
    assert "has to touch a room" in messages(p)[0]
    p = plan("...\n.1.+\n...")
    assert "leads nowhere" in messages(p)[0]


def test_a_passage_along_a_room_is_warned_of():
    p = plan("""
        ...##
        .1.+#
        ...
    """)
    assert [x.warning for x in p.problems] == [True]
    assert "runs along room 1" in messages(p)[0]
