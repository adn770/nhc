"""The floors of a building do not start at (0, 0)."""

from __future__ import annotations

import random
import re
from pathlib import Path

import pytest

import nhc
from nhc.hexcrawl.model import Biome
from nhc.sites._site import assemble_site

ROOT = Path(nhc.__file__).parent


def test_the_columns_and_rows_of_a_floor_are_those_of_the_world():
    site = assemble_site("tower", "t", random.Random(3), biome=Biome.HILLS)
    floor = site.buildings[0].ground
    assert floor.origin_x > 0
    assert [(x, y) for y in floor.ys for x in floor.xs] == [
        (x, y) for x, y, _ in floor.iter_world()]


@pytest.mark.parametrize("where", ["core", "web"])
def test_nothing_in_the_game_counts_squares_from_nought(where):
    counted = re.compile(r"range\((\w+\.)*level\.(width|height)\)")
    assert not [str(p) for p in (ROOT / where).rglob("*.py")
                if counted.search(p.read_text())]
