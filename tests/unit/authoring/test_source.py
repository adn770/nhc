"""Reading place files: no YAML surprises, and lines remembered."""

from __future__ import annotations

import pytest

from nhc.authoring.problems import PlaceError
from nhc.authoring.source import read


def test_scalars_stay_as_written():
    data = read("hex: 0501\nopen: no\nprice: 1.50\nwhen: 2024-01-02\n")
    assert dict(data) == {"hex": "0501", "open": "no", "price": "1.50",
                          "when": "2024-01-02"}


def test_a_plan_may_start_further_right_than_it_goes_on():
    data = read("place: x\nplan: |\n       ...\n   ....1..\n     ...\n")
    assert data["plan"].split("\n") == [
        "    ...", "....1..", "  ...", ""]


def test_a_plan_inside_a_level_too():
    data = read("levels:\n  a:\n    plan: |\n          .\n"
                "       ...\n    name: A\n")
    level = data["levels"]["a"]
    assert level["plan"].split("\n")[:2] == ["   .", "..."]
    assert level["name"] == "A"


def test_the_rows_of_a_plan_know_where_they_are():
    data = read("place: x\n\nplan: |\n     ..\n   ....\n")
    assert (data["plan"].line, data["plan"].column) == (4, 4)


def test_a_key_given_twice_is_a_problem():
    with pytest.raises(PlaceError, match=r'3:1: error: "name" is given'):
        read("place: x\nname: a\nname: b\n")


def test_tabs_and_broken_yaml_are_pointed_at():
    with pytest.raises(PlaceError, match="2:1: error: a tab"):
        read("place: x\n\tname: a\n")
    with pytest.raises(PlaceError, match="not valid YAML"):
        read("place: [x\n")
