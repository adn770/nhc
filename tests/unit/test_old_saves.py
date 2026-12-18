"""Saves from before a field existed still load and draw."""

from __future__ import annotations

import pickle

import pytest

from nhc.dungeon.model import (
    Level, LevelMetadata, Rect, Room, Terrain, Tile,
)
from nhc.rendering.ir_emitter import build_floor_ir
from nhc.sites._site import Enclosure


def _without(obj, *names: str):
    """As unpickled from a save written before ``names`` existed."""
    old = object.__new__(type(obj))
    state = {k: v for k, v in obj.__dict__.items() if k not in names}
    if hasattr(type(obj), "__setstate__"):
        old.__setstate__(state)
    else:
        old.__dict__.update(state)
    return old


def test_a_level_from_an_old_save_is_drawn():
    level = Level.create_empty("t", "t", 1, 9, 9)
    for x in range(2, 7):
        for y in range(2, 7):
            level.set_tile(x, y, Tile(Terrain.FLOOR))
    level.set_tile(7, 4, Tile(Terrain.FLOOR, feature="door_secret"))
    level.rooms = [_without(
        Room(id="1", rect=Rect(2, 2, 5, 5)),
        "floor", "walls", "wear", "name", "entered")]
    level.metadata = _without(LevelMetadata(), "litter")
    old = _without(level, "decor", "stair_targets", "shell")
    assert old.decor == [] and old.stair_targets == {}
    assert old.rooms[0].entered is False
    assert build_floor_ir(old, seed=1)
    assert pickle.loads(pickle.dumps(old)).rooms[0].wear is None


def test_fresh_defaults_are_not_shared():
    one, two = (
        _without(Level.create_empty("t", "t", 1, 2, 2), "decor")
        for _ in range(2))
    assert one.decor is not two.decor


@pytest.mark.parametrize("missing", ["corners"])
def test_an_enclosure_from_an_old_save(missing):
    old = _without(Enclosure("palisade", [(0, 0)]), missing)
    assert old.corners == "merlon"
