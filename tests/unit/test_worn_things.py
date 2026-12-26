"""What was opened, taken or broken is drawn so, and drawn at once."""

from __future__ import annotations

import json
from types import SimpleNamespace

from nhc.core.game import Game
from nhc.dungeon.model import Decor, Level, Terrain, Tile
from nhc.hexcrawl.mode import WorldType
from nhc.rendering.emit.fixture import _thing_ops
from nhc.rendering.things import AFTER_USE, THINGS, seen_as, worn
from nhc.rendering.web_client import WebClient


def _level(*things: str) -> Level:
    level = Level.create_empty("t", "t", 1, 9, 9)
    for x, y, _ in list(level.iter_world()):
        level.set_tile(x, y, Tile(Terrain.FLOOR))
    level.decor = [Decor(thing, 2 + i, 3) for i, thing in enumerate(things)]
    return level


def _drawn(level: Level) -> list[tuple[int, int]]:
    return sorted(
        (entry.op.kind, a.groupId * 256 + a.variant)
        for entry in _thing_ops(level, 1) for a in entry.op.anchors)


def test_what_things_become_exists_and_so_do_they():
    assert set(AFTER_USE) <= set(THINGS)
    assert set(AFTER_USE.values()) <= set(THINGS) | {""}
    assert seen_as("chest", False) == "chest"
    assert seen_as("chest", True) == "open-chest"
    assert seen_as("altar", True) == "altar"


def test_a_chest_is_drawn_open_and_a_torch_not_at_all():
    level = _level("chest", "torch")
    closed = _drawn(level)
    for decor in level.decor:
        decor.used = True
    assert _drawn(level) == _drawn(_level("open-chest"))
    assert _drawn(level) != closed
    # And what it is does not change.
    assert [d.thing for d in level.decor] == ["chest", "torch"]


def test_mushrooms_that_were_picked_are_gone():
    level = _level()
    level.tile_at(4, 4).feature = "mushrooms"
    assert _drawn(level)
    level.spent.add((4, 4))
    assert not _drawn(level)
    assert worn(level) == 1


def test_each_change_gives_the_floor_another_address():
    level = _level("chest", "altar", "torch")
    game = SimpleNamespace(
        level=level, world_type=WorldType.DUNGEON, hex_player_position=None,
        _active_site_sub=None, _active_site=None)
    seen = [Game.current_location_id(game)]
    for decor in level.decor:
        decor.used = True
        seen.append(Game.current_location_id(game))
    assert seen[1] == seen[2]       # an altar looks as before
    assert len(set(seen)) == 3


def test_the_browser_is_told_once():
    client = WebClient(lang="en")
    told = []
    client._out_queue = SimpleNamespace(
        put=lambda data: told.append(json.loads(data)))
    client.floor_svg_id = "d1"
    client.send_redraw("d1")
    client.send_redraw("d1_w1")
    client.send_redraw("d1_w1")
    assert [m["type"] for m in told] == ["redraw"]
    assert told[0]["floor_url"].endswith("/floor/d1_w1")
