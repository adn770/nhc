"""What is laid on tables, and what one does with it."""

from __future__ import annotations

import random

import pytest

from nhc.core.actions import _tableware as tw
from nhc.core.actions._nature import WORKS
from nhc.dungeon.furnish import FURNISHINGS, furnish_room
from nhc.dungeon.model import (
    Decor, Level, RectShape, Rect, Room as Chamber, Terrain, Tile,
)
from nhc.dungeon.placing import covered
from nhc.dungeon.scenes import SCENES
from nhc.dungeon.settle import furniture_at
from nhc.dungeon.tableware import LAID, TOPS
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init, t
from nhc.rendering.emit.fixture import _thing_ops
from nhc.rendering.things import THINGS
from nhc.utils.rng import set_seed

from tests.unit.test_household import Room

ON_TABLES = sorted(k for k, v in THINGS.items() if v.laid)


@pytest.fixture(autouse=True)
def _ready():
    init("en")
    EntityRegistry.discover_all()
    set_seed(5)


def rolls(monkeypatch, value):
    monkeypatch.setattr(tw, "d20", lambda: value)


def _laid_room(thing):
    room = Room("round-table")
    room.level.decor.append(Decor(thing, 4, 3))
    return room


def _furnished(kind, seed=1):
    level = Level.create_empty("r", "r", 1, 16, 14)
    chamber = Chamber("a", Rect(1, 1, 14, 12), RectShape(), [kind])
    for x, y in chamber.floor_tiles():
        level.set_tile(x, y, Tile(Terrain.FLOOR))
    level.rooms = [chamber]
    furnish_room(level, chamber, kind, random.Random(seed))
    return level


def test_every_work_is_for_some_thing_and_is_known():
    assert set(tw.WORKS) == {THINGS[k].use for k in ON_TABLES}
    assert tw.WORKS.items() <= WORKS.items()


def test_rooms_and_things_exist():
    assert set(LAID) <= set(FURNISHINGS) | set(SCENES)
    assert {k for some in LAID.values() for k in some} == set(ON_TABLES)


@pytest.mark.parametrize("kind", ("tavern", "kitchen", "laboratory"))
def test_things_are_laid_on_tables(kind):
    found = 0
    for seed in range(6):
        level = _furnished(kind, seed)
        tops = {s for d in level.decor if d.thing in TOPS for s in covered(d)}
        laid = [d for d in level.decor if THINGS[d.thing].laid]
        found += len(laid)
        assert all((d.x, d.y) in tops for d in laid)
        assert len({(d.x, d.y) for d in laid}) == len(laid)
        # and in the middle of the table, wherever that stands
        for d in laid:
            table, = (o for o in level.decor if o.thing in TOPS
                      and (d.x, d.y) in covered(o))
            off = (d.x + d.dx - table.x - table.dx,
                   d.y + d.dy - table.y - table.dy)
            assert min(map(abs, off)) < 0.01
            assert max(map(abs, off)) <= (table.long - 1) / 2 + 0.01
    assert found


@pytest.mark.parametrize("thing", ON_TABLES)
def test_each_is_used_before_the_table(thing):
    for roll in (1, 10, 20):
        room = _laid_room(thing)
        table, laid = room.level.decor
        assert furniture_at(room.level, 4, 3) is laid
        assert room.bump()
        assert laid.used and not table.used
        assert furniture_at(room.level, 4, 3) is table
        room.bump()
        assert table.used


def test_searching_finds_it_too(monkeypatch):
    room = _laid_room("loaf")
    room.search()
    assert "bread" in room.lying()


def test_the_cards_can_be_kind_or_not(monkeypatch):
    for roll, word in ((1, "cards_death"), (8, "cards"), (18, "cards_win")):
        room = _laid_room("playing-cards")
        rolls(monkeypatch, roll)
        first = room.bump()[0]
        assert first.split("(")[0] == t(
            f"tableware.{word}", damage=0).split("(")[0]


def test_what_is_on_a_table_is_drawn_over_it():
    """Though the table is turned and has an op of its own."""
    level = Level.create_empty("r", "r", 1, 9, 9)
    level.decor = [Decor("candle", 4, 3),
                   Decor("table", 4, 3, facing="east", turn=10)]
    kinds = [op.op.kind for op in _thing_ops(level, 1)]
    assert kinds == [THINGS["table"].kind, THINGS["candle"].kind]
