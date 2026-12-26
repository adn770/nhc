"""Chasms and lava leave a way through every floor."""

from __future__ import annotations

import pytest

from nhc.core.actions._brink import gap
from nhc.dungeon.bridges import BRIDGES
from nhc.dungeon.depths import _pieces, open_up
from nhc.dungeon.generator import GenerationParams
from nhc.dungeon.model import Level, Rect, Room, Terrain, Tile
from nhc.dungeon.pipeline import generate_level
from nhc.entities.registry import EntityRegistry


def _hall(wide: int, high: int):
    level = Level.create_empty("d", "d", 3, wide + 2, high + 2)
    room = Room(id="r", rect=Rect(1, 1, wide, high))
    for s in room.floor_tiles():
        level.set_tile(*s, Tile(Terrain.FLOOR))
    level.rooms = [room]
    return level, room


def _mask(level, where):
    return [[where(x, y) for x in range(level.width)]
            for y in range(level.height)]


def _dry(level):
    return {(x, y) for x, y, t in level.iter_world() if t.walkable}


def test_a_hole_in_the_middle_is_gone_round():
    level, room = _hall(9, 9)
    dug = open_up(level, room, _mask(
        level, lambda x, y: 3 <= x <= 7 and 3 <= y <= 7), Terrain.CHASM)
    assert dug == 25
    assert not any(d.thing in BRIDGES for d in level.decor)
    assert len(_pieces(_dry(level))) == 1


@pytest.mark.parametrize("upright", (False, True))
def test_a_cleft_from_wall_to_wall_has_a_bridge(upright):
    level, room = _hall(9, 9)
    dug = open_up(level, room, _mask(
        level, lambda x, y: 4 <= (y if upright else x) <= 6), Terrain.LAVA)
    bridge, = level.decor
    assert dug == 24 and bridge.thing in BRIDGES and bridge.long == 3
    assert bridge.thing != "bridge", "wood would burn"
    assert bridge.facing == ("east" if upright else "south")
    assert len(_pieces(_dry(level))) == 1


def test_a_room_is_never_all_hole():
    level, room = _hall(8, 8)
    open_up(level, room, _mask(level, lambda x, y: True), Terrain.CHASM)
    assert len(_pieces(_dry(level))) == 1
    assert len(_dry(level)) >= 0.4 * 64


def test_nothing_is_dug_beside_a_door_or_the_stairs():
    level, room = _hall(9, 9)
    level.tile_at(5, 5).feature = "stairs_down"
    level.set_tile(0, 4, Tile(Terrain.FLOOR, feature="door_closed"))
    open_up(level, room, _mask(level, lambda x, y: True), Terrain.CHASM)
    for x, y in ((1, 4), (2, 4), (4, 4), (6, 6), (5, 6)):
        assert level.tile_at(x, y).walkable, (x, y)


@pytest.mark.parametrize("theme", ("abyss", "mine", "lava_chamber"))
def test_every_floor_can_be_walked_from_end_to_end(theme):
    holes = 0
    for seed in range(12):
        level = generate_level(GenerationParams(
            width=80, height=45, depth=9, seed=seed, theme=theme))
        holes += any(t.terrain in (Terrain.CHASM, Terrain.LAVA)
                     for _, _, t in level.iter_world())
        # Doors, even secret ones, are ways; special rooms see to theirs.
        special = {s for r in level.rooms if "special" in r.tags
                   for s in r.floor_tiles()}
        ways = {(x, y) for x, y, t in level.iter_world()
                if t.walkable or t.feature == "door_secret"
                or (x, y) in special}
        # (Some small rooms are walled in: those stay as they were.)
        holes_too = ways | {
            (x, y) for x, y, t in level.iter_world()
            if t.terrain in (Terrain.CHASM, Terrain.LAVA)}
        assert len(_pieces(ways)) == len(_pieces(holes_too)), seed
    assert holes >= 8


def test_a_chest_on_a_rock_is_within_a_planks_reach():
    EntityRegistry.discover_all()
    with_chest = with_plank = 0
    for n in range(30):
        level, room = _hall(11, 11)
        level.id = f"d{n}"
        open_up(level, room, _mask(
            level, lambda x, y: 4 <= x <= 8 and 4 <= y <= 8), Terrain.CHASM)
        # One more, right beside it.
        open_up(level, room, _mask(level, lambda x, y: x > 8), Terrain.LAVA)
        things = {d.thing: d for d in level.decor}
        if "chest" not in things:
            assert "plank" not in things
            continue
        with_chest += 1
        with_plank += "plank" in things
        chest = things["chest"]
        rock = level.tile_at(chest.x, chest.y)
        assert not rock.walkable and chest.holds
        # From some edge, one plank gets one to where it can be opened.
        ways = [gap(level, (chest.x + i * n, chest.y + j * n), (-i, -j))
                for n in (2, 3)
                for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))
                if (chest.x + i * n, chest.y + j * n) in _dry(level)]
        assert any(ways)
        for item, _ in chest.holds:
            assert item == "gold" or EntityRegistry.get_item(item)
    assert 5 < with_chest < 25 and 0 < with_plank < with_chest
