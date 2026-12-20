"""A region file: terrain by hexes, ways, places, and its map in ink."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET

import pytest

from nhc.authoring.__main__ import main
from nhc.authoring.problems import PlaceError
from nhc.authoring.region import (
    LAND, MARKS, centre, draw_region, is_region_file, parse_region,
)

REGION = """
region: vall
name: {ca: La Vall, en: The Vale}
hex: {miles: 6}
plan: |
  m m h
  f g h
  w w w
places:
  vila: {at: 0202, name: {ca: Vila}, number: 1, is: town}
  fonda: {at: 0202 south, name: Fonda, number: 2, is: inn, label: west}
  temple: {at: 0201 east, name: Temple, number: 3, is: temple, known: no}
rivers:
  - 0201 0202 west, 0203
roads:
  - 0202 0202 south
"""


def _wrong(text: str) -> str:
    with pytest.raises(PlaceError) as e:
        parse_region(text)
    return str(e.value)


def test_a_region_is_read():
    region = parse_region(REGION)
    assert region.terrain[2, 2] == "greenlands"
    assert region.terrain[1, 3] == "water"
    assert (region.columns, region.rows, region.miles) == (3, 3, 6)
    inn = region.places[1]
    assert (inn.at.column, inn.at.row, inn.at.side) == (2, 2, "south")
    assert [p.side for p in region.rivers[0]] == ["", "west", ""]


def test_hexes_stand_as_the_game_lays_them():
    """Flat-topped; every second column half a hex lower."""
    (x1, y1), (x2, y2), (_, y3) = centre(1, 1), centre(2, 1), centre(1, 2)
    assert x2 - x1 == pytest.approx(1.5)
    assert y2 - y1 == pytest.approx((y3 - y1) / 2)


def test_a_map_can_grow_to_the_west():
    """``first: 0`` numbers a column before the first: nothing else moves."""
    plan = "  m m h\n  f g h\n  w w w\n"
    wider = REGION.replace(plan, "  f m m h\n  f f g h\n  w w w w\n")
    old = parse_region(REGION)
    new = parse_region(wider.replace("plan:", "first: 0\nplan:"))
    assert new.terrain[0, 1] == "forest" and new.columns == 4
    assert {k: v for k, v in new.terrain.items() if k[0]} == old.terrain
    before, after = draw_region(old), draw_region(new)
    assert after.width == pytest.approx(before.width + 60)
    shift = {(round(b.x - a.x, 3), round(b.y - a.y, 3))
             for a, b in zip(before.labels, after.labels) if a.kind != "scale"}
    assert shift == {(60, 0)}
    ET.fromstring(after.svg)
    assert "not on the map" in _wrong(wider.replace("0201 0202", "0001 0202"))


@pytest.mark.parametrize("old, new, said", [
    ("f g h", "f z h", 'no land has the letter "z"'),
    ("f g h", "f g", "3 hexes"),
    ("at: 0202,", "at: 0909,", "not on the map"),
    ("at: 0202,", "at: here,", "a hex is four digits"),
    ("0202 south, name: F", "0202 sud, name: F", 'no side is called "sud"'),
    ("is: inn", "is: inm", 'did you mean "inn"'),
    ("number: 2", "number: 1", "already"),
    ("rivers:", "rivets:", 'did you mean "rivers"'),
])
def test_mistakes_are_told(old, new, said):
    assert REGION.count(old) == 1
    assert said in _wrong(REGION.replace(old, new))


def test_the_map_is_ink_and_the_same_each_time():
    region = parse_region(REGION)
    one, two = draw_region(region), draw_region(region)
    assert one.svg == two.svg
    root = ET.fromstring(one.svg)
    colours = {v for e in root.iter() for k, v in e.attrib.items()
               if k in ("fill", "stroke") and v.startswith("#")}
    assert all(c[1:3] == c[3:5] == c[5:7] for c in colours), colours


def test_the_dm_sees_all_and_the_players_what_is_known():
    region = parse_region(REGION)
    dm = [(l.text, l.kind) for l in draw_region(region, "dm", "ca").labels]
    assert ("3", "number") in dm and ("Temple", "name") in dm
    players = draw_region(region, "players", "ca")
    assert {l.text for l in players.labels if l.kind == "name"} == {
        "Vila", "Fonda"}
    assert not [l for l in players.labels if l.kind == "number"]
    assert players.svg != draw_region(region, "dm", "ca").svg


def test_labels_stay_on_the_map():
    drawing = draw_region(parse_region(REGION))
    for label in drawing.labels:
        assert 0 <= label.x <= drawing.width, label
        assert 0 <= label.y <= drawing.height, label


def test_every_land_and_mark_can_be_drawn():
    letters = list(LAND)
    for i, mark in enumerate(MARKS):
        region = parse_region(f"""
region: r
plan: |
  {letters[i % len(letters)]} g
places: {{a: {{at: 0101, name: A, is: {mark}}}}}
""")
        assert "<path" in draw_region(region).svg
    for letter in letters:
        draw_region(parse_region(f"region: r\nplan: {letter}{letter}\n"))


def test_the_command_line_draws_regions_too(tmp_path, capsys):
    path = tmp_path / "vall.yaml"
    path.write_text(REGION, encoding="utf-8")
    assert is_region_file(path)
    assert main(["check", str(path)]) == 0
    assert "3 places" in capsys.readouterr().out
    out = tmp_path / "vall.svg"
    assert main(["draw", str(path), "--ink", "--no-labels", "--json",
                 "-o", str(out)]) == 0
    about = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    assert about["name"] == "La Vall" and about["hex"]
    assert {"text", "x", "y", "kind", "anchor"} <= set(about["labels"][0])
    assert "<text" not in out.read_text(encoding="utf-8")


def test_a_small_region_is_measured_in_feet():
    """A moor of barrows is mapped as a land is, at its own scale."""
    region = parse_region("region: landa\nhex: {feet: 50}\nplan: gg\n")
    assert (region.miles, region.unit) == (50, "feet")
    assert "50 peus" in [l.text for l in draw_region(region).labels]
    assert "miles or in feet" in _wrong(
        "region: r\nhex: {feet: 50, miles: 6}\nplan: gg\n")


def test_barrows_of_each_kind_have_a_mark():
    assert {"barrow", "open-barrow", "buried-barrow", "fallen-barrow"} <= set(
        MARKS)


def test_vineyards_are_planted_in_rows():
    """Vines stand in lines on a slope, not scattered as trees do."""
    text = "region: r\nhex: {feet: 500}\nplan: |\n  v\n"
    region = parse_region(text)
    assert region.terrain[(1, 1)] == "vineyard"
    drawn = draw_region(region, labels=False).svg
    heights = {round(float(y), 1) for y in
               re.findall(r'class="vine" d="M[\d.]+,([\d.]+)', drawn)}
    assert drawn.count('class="vine"') >= 12 and 3 <= len(heights) <= 5
