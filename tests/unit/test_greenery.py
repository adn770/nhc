"""Trees and bushes, and what else nobody looks at twice."""

from __future__ import annotations

import pytest

from nhc.core.actions import _greenery as gr
from nhc.core.actions._nature import WORKS
from nhc.core.actions._spot import Spot
from nhc.entities.components import AI, Position
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init, t
from nhc.rendering.things import THINGS
from nhc.utils.rng import set_seed

from tests.unit.test_household import Room


@pytest.fixture(autouse=True)
def _ready():
    init("en")
    EntityRegistry.discover_all()
    set_seed(5)


def rolls(monkeypatch, value):
    monkeypatch.setattr(gr, "d20", lambda: value)


def work(room, thing):
    decor = room.level.decor[0] if room.level.decor else None
    return gr.WORKS[THINGS[thing].use](
        Spot(room.world, room.level, room.hero, thing, 4, 3, decor))


def test_every_work_is_for_some_thing_and_is_known():
    assert set(gr.WORKS) <= {thing.use for thing in THINGS.values()}
    assert gr.WORKS.items() <= WORKS.items()


def test_a_tree_is_shaken_once(monkeypatch):
    room = Room()
    room.level.tile_at(4, 3).feature = "tree"
    rolls(monkeypatch, 10)
    monkeypatch.setitem(gr.FALLS, "tree", [("apple", 1.0)])
    assert "apple" in " ".join(room.search()).lower()
    assert room.lying() == ["apple"]
    assert (4, 3) in room.level.spent
    room.search()
    assert room.lying() == ["apple"]


def test_the_trees_are_those_of_the_land():
    room = Room()
    room.level.tile_at(4, 3).feature = "tree"
    room.level.tile_at(3, 4).feature = "bush"
    assert gr.grown_at(room.level, 4, 3) == "tree"
    room.level.metadata.trees = "snowy-fir"
    assert gr.grown_at(room.level, 4, 3) == "snowy-fir"
    assert gr.grown_at(room.level, 3, 4) == "snowy-bush"
    assert gr.grown_at(room.level, 5, 5) == ""


def test_anything_else_comes_before_a_tree(monkeypatch):
    room = Room()
    room.level.tile_at(4, 3).feature = "tree"
    room.level.tile_at(4, 4).feature = "bones"
    room.search()
    assert room.level.spent == {(4, 4)}


def test_planted_trees_can_be_shaken_too(monkeypatch):
    room = Room("palm")
    rolls(monkeypatch, 3)
    said = room.search()
    assert said[0].startswith(t("greenery.palm_nut", damage="#")[:30])


def test_a_rail_tells_how_many_there_are():
    room = Room("rails")
    assert work(room, "rails") == ([t("greenery.rail_none")], False)
    for i in range(3):
        room.world.create_entity(
            {"AI": AI(), "Position": Position(7, 5 + i, "t")})
        word = "rail_one" if i == 0 else "rail_some"
        assert work(room, "rails") == ([t(f"greenery.{word}")], False)


def test_behind_the_water_and_under_the_bottom(monkeypatch):
    room = Room("open-chest")
    rolls(monkeypatch, 5)
    assert work(room, "open-chest") == ([t("greenery.chest")], True)
    rolls(monkeypatch, 20)
    assert work(room, "open-chest")[0][0] == t("greenery.chest_false")
    room = Room("cascade")
    assert work(room, "cascade")[0][0] == t("greenery.fall")
    rolls(monkeypatch, 1)
    before = room.of("Health").current
    assert not work(room, "cascade")[1]
    assert room.of("Health").current < before


def test_blood_leads_to_the_nearest():
    room = Room("bloodstain")
    said, _ = work(room, "bloodstain")
    assert said == [t("traces.track_old")]
