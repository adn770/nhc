"""The contact sheet of sites (``scripts/site_sheet.py``)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from nhc.hexcrawl.model import Biome

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "site_sheet.py"
_SPEC = importlib.util.spec_from_file_location("site_sheet", _PATH)
site_sheet = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(site_sheet)


@pytest.mark.parametrize("kind", sorted(site_sheet._assemblers()))
def test_every_kind_can_be_drawn(kind):
    out = site_sheet.sheet(kind, [Biome.FOREST], range(1), scale=0.1)
    assert out.width > 20 and out.height > 20


def test_wild_ponds_show_no_paper():
    """A pond at the edge of the map lies on grass, not on paper."""
    site = site_sheet.build("wild", 1, Biome.MARSH, water="lake")
    picture = site_sheet.draw(site, 1.0)
    paper = picture.getpixel((2, 2))
    inner = picture.crop((40, 40, picture.width - 40, picture.height - 40))
    share = sum(n for n, c in inner.getcolors(1 << 24) if c == paper)
    assert share / (inner.width * inner.height) < 0.001


def test_an_unknown_kind_is_said():
    with pytest.raises(ValueError, match="unknown site kind"):
        site_sheet.build("castle in the air", 0, Biome.FOREST)


def test_a_landmark_is_drawn_in_a_land_of_its_own():
    """One sheet of all the kinds, each where it is found."""
    from nhc.sites.landmarks import LANDMARKS

    kinds = list(LANDMARKS)[:4]
    out = site_sheet.landmark_sheet(kinds, 1, side=60)
    assert out.width >= 4 * 60
    for kind in LANDMARKS:
        assert site_sheet.land_of(kind) is not Biome.WATER
