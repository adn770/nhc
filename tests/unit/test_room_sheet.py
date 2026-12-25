"""The contact sheet of special rooms (``scripts/room_sheet.py``)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from nhc.dungeon.generators import _special

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "room_sheet.py"
_SPEC = importlib.util.spec_from_file_location("room_sheet", _PATH)
room_sheet = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(room_sheet)


def test_a_room_is_drawn_for_each_seed():
    usual = _special.kinds_for
    out = room_sheet.sheet(["rotunda", "spiral"], 2, side=100)
    assert out.width >= 200 and out.height >= 200
    # And the generator is left as it was.
    assert _special.kinds_for is usual


def test_an_unknown_room_is_said():
    with pytest.raises(ValueError, match="unknown room"):
        room_sheet.sheet(["ballroom on the moon"], 1)
