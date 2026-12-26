"""The gallery of all that the game can draw (``scripts/gallery.py``)."""

from __future__ import annotations

import html
import importlib.util
import json
import re
import sys
from pathlib import Path

import nhc_render
import pytest
import yaml
from PIL import Image, ImageChops

from nhc.dungeon.furnish import FURNISHINGS, PATTERNS
from nhc.dungeon.scenes import SCENES
from nhc.dungeon.shapes import KINDS
from nhc.dungeon.special_rooms import SPECIAL_ROOMS
from nhc.dungeon.templates import TEMPLATES
from nhc.dungeon.terrain import FEELINGS, THEME_PARAMS
from nhc.hexcrawl.model import Biome, HexFeatureType, MinorFeatureType
from nhc.hexcrawl.weather import Weather
from nhc.rendering._outline_helpers import DOOR_STYLES
from nhc.rendering.emit.fixture import STAIR_STYLES
from nhc.rendering.surfaces import FLOORS, GROUNDS, RUNS, WALLS, WEAR
from nhc.rendering.things import THINGS
from nhc.sites import figures
from nhc.sites._interiors import INTERIORS
from nhc.sites._site import SITE_KINDS
from nhc.sites.landmarks import LANDMARKS
from nhc.sites.town import _SIZE_CLASSES

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "gallery.py"
_SPEC = importlib.util.spec_from_file_location("gallery", _PATH)
gallery = importlib.util.module_from_spec(_SPEC)
sys.modules["gallery"] = gallery
_SPEC.loader.exec_module(gallery)

ITEMS = gallery.catalogue()
OUT_OF_DOORS = {k.value for k in (*HexFeatureType, *MinorFeatureType)} - {
    "none", "lake", "river",            # these are in ``wild``
    "village", "city", "community",     # and these in ``towns``
    "cave", "hole",                     # and these in ``floors``
}


def _names(section: str) -> set[str]:
    return {i.name for i in ITEMS if i.section == section}


@pytest.mark.parametrize("section, all_of_them", [
    ("lands", nhc_render.hexmap_lands()),
    ("marks", nhc_render.hexmap_marks()),
    ("flowers", [b.value for b in Biome if b is not Biome.WATER]),
    ("wild", [b.value for b in Biome if b is not Biome.WATER]),
    ("towns", _SIZE_CLASSES),
    ("houses", set(SITE_KINDS) - {"town"}),
    ("interiors", INTERIORS),
    ("landmarks", [k.value for k in LANDMARKS]),
    ("figures", [*figures.CUT, *figures.PRESSED]),
    ("floors", [*TEMPLATES, *THEME_PARAMS, *FEELINGS[1:]]),
    ("special", SPECIAL_ROOMS),
    ("rooms", FURNISHINGS),
    ("scenes", SCENES),
    ("outlines", KINDS),
    ("patterns", PATTERNS),
    ("paving", FLOORS),
    ("grounds", GROUNDS),
    ("walls", WALLS),
    ("doors", DOOR_STYLES),
    ("stairs", STAIR_STYLES),
    ("runs", RUNS),
    ("wear", WEAR),
])
def test_nothing_of_a_list_is_left_out(section, all_of_them):
    assert not set(all_of_them) - _names(section)


def test_every_thing_is_in_the_gallery():
    shown = {i.name for i in ITEMS if i.section.startswith("things")}
    assert shown == set(THINGS)


def test_every_place_of_the_hex_map_is_in_the_gallery():
    shown = _names("places") | _names("landmarks") | _names("houses")
    assert not OUT_OF_DOORS - shown


def test_pictures_have_names_of_their_own():
    files = [i.file(n) for i in ITEMS for n in range(len(i.shots))]
    assert len(files) == len(set(files))
    assert not [f for f in files if " " in f or ":" in f]


def test_every_section_has_a_title_and_every_title_a_section():
    text = yaml.safe_load(gallery.TEXTS.read_text())
    assert set(text["sections"]) == {i.section for i in ITEMS}


# A picture of every kind of shot, the cheapest of each.
_ONE_OF_EACH = {s.draw: s for i in reversed(ITEMS) for s in i.shots}


@pytest.mark.parametrize(
    "shot", [s for d, s in _ONE_OF_EACH.items() if d not in gallery.SLOW],
    ids=lambda s: s.draw)
def test_a_shot_of_each_kind_is_drawn(shot):
    picture = gallery.shoot(shot)
    assert picture.width > 60 and picture.height > 60
    assert len(picture.getcolors(1 << 24)) > 20


@pytest.mark.slow
def test_no_shot_asks_for_what_there_is_not():
    """Inner floors and flowers are looked for, and must be found."""
    for item in ITEMS:
        if item.section in ("interiors", "flowers"):
            for shot in item.shots:
                assert gallery.shoot(shot).width > 60, item.name


@pytest.mark.parametrize(
    "section", ["wear", "paving", "runs", "walls", "doors", "outlines"])
def test_no_two_things_of_a_section_look_the_same(section):
    """Else the picture does not show what it is of."""
    seen: dict[bytes, str] = {}
    for item in ITEMS:
        if item.section == section:
            drawn = gallery.shoot(item.shots[0]).tobytes()
            assert drawn not in seen, f"{item.name} is as {seen[drawn]}"
            seen[drawn] = item.name


def test_the_page_lists_what_was_drawn(tmp_path):
    some = [i for i in ITEMS if i.section in ("walls", "runs")]
    failed = gallery.make(some, tmp_path, jobs=1)
    assert not failed
    page = (tmp_path / "index.html").read_text()
    for item in some:
        for n in range(len(item.shots)):
            assert (tmp_path / item.file(n)).exists()
            assert item.file(n) in page


def test_a_mine_on_the_map_is_not_a_room():
    names = {(i.section, i.name): gallery._title(i) for i in ITEMS}
    assert names["landmarks", "mine"] == names["marks", "mine"]
    assert names["landmarks", "mine"] != names["rooms", "mine"]


def test_what_is_no_longer_drawn_is_taken_away(tmp_path):
    (tmp_path / "walls").mkdir()
    (tmp_path / "walls" / "straw.webp").write_bytes(b"old")
    (tmp_path / "mine.txt").write_text("not a picture of the gallery")
    some = [i for i in ITEMS if i.section == "walls"][:1]
    gallery.make(some, tmp_path, jobs=1, tidy=True)
    assert not (tmp_path / "walls" / "straw.webp").exists()
    assert (tmp_path / "mine.txt").exists()


@pytest.mark.parametrize("name", [
    k for k, kind in THINGS.items() if kind.span > 1 or k in gallery.BROAD])
def test_the_two_pictures_of_a_broad_thing_stand_apart(name):
    """Wells and fountains were drawn one upon the other."""
    level = gallery.pair(name, False)
    both, level.decor = level.decor, []
    bare = gallery._plate(level, 1.0)
    boxes = []
    for item in both:
        level.decor = [item]
        boxes.append(ImageChops.difference(
            gallery._plate(level, 1.0), bare).getbbox())
    (left, top, right, low), (left2, top2, right2, low2) = boxes
    assert right < left2
    assert min(left, top, top2) > 0
    assert right2 < bare.width and max(low, low2) < bare.height


def test_every_weather_and_the_night_are_laid_over_a_place(tmp_path):
    skies = {name.split()[0] for name in gallery.SKIES}
    assert skies == {w.value for w in Weather}
    some = [i for i in ITEMS if i.section == "sky"
            and i.name in ("fog morning", "clear night wisp")]
    assert not gallery.make(some, tmp_path, jobs=1)
    page = (tmp_path / "index.html").read_text()
    assert "const Sky = {" in page and ".sky-sheet" in page
    assert "{{" not in page.replace("{{direction}}", "")
    told = [json.loads(html.unescape(d))
            for d in re.findall(r'data-sky="([^"]+)"', page)]
    assert [d["sky"]["weather"] for d in told] == ["fog", "clear"]
    assert "lights" not in told[0]["sky"] and told[1]["sky"]["wisp"]
    for item, laid in zip(some, told):
        # Whole, since the lights go by its squares.
        with Image.open(tmp_path / item.file(0)) as picture:
            assert picture.size == (laid["map"]["mapW"],
                                    laid["map"]["mapH"])
