"""A house in an L has two wings with a room or more in each."""

from __future__ import annotations

import random

import pytest

from nhc.dungeon.model import LShape, Rect, shape_from_type
from nhc.sites._site import assemble_site


@pytest.mark.parametrize("corner", LShape._VALID_CORNERS)
@pytest.mark.parametrize("wide, high", [(6, 6), (7, 7), (8, 7), (12, 9)])
def test_a_wing_has_room_to_live_in(corner, wide, high):
    rect = Rect(4, 4, wide, high)
    notch = LShape(corner, winged=True)._notch_rect(rect)
    assert min(notch.width, notch.height, wide - notch.width,
               high - notch.height) >= 3


def test_what_is_too_small_for_wings_stays_as_it_was():
    rect = Rect(0, 0, 5, 5)
    assert LShape("se", winged=True)._notch_rect(rect) == (
        LShape("se")._notch_rect(rect))


def test_its_name_brings_it_back():
    for winged in (False, True):
        shape = shape_from_type(LShape("sw", winged).type_name)
        assert (shape.corner, shape.winged) == ("sw", winged)


@pytest.mark.parametrize("kind", ["cottage", "farm", "mansion"])
def test_houses_in_an_l_have_walls_inside(kind):
    bent = [b for seed in range(40)
            for b in assemble_site(kind, "h", random.Random(seed)).buildings
            if isinstance(b.base_shape, LShape)]
    parted = [b for b in bent if b.ground.interior_edges]
    assert len(parted) > 0.7 * len(bent) > 0
