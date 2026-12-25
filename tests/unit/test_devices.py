"""Banners, grates, mirrors, and what a wrecked ship still has in it."""

from __future__ import annotations

import pytest

from nhc.core.actions import _devices as devices
from nhc.dungeon.model import Terrain
from nhc.entities.components import AI, Description, Health, Position
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init, t
from nhc.rendering.things import THINGS
from nhc.utils.rng import set_seed

from tests.unit.test_household import Room
from tests.unit.test_wonders import foes, use


@pytest.fixture(autouse=True)
def _ready():
    init("en")
    EntityRegistry.discover_all()
    set_seed(3)
    yield
    init("en")


def rolls(monkeypatch, value):
    monkeypatch.setattr(devices, "d20", lambda: value)


def lying(room):
    """What lies under the hero, who has walked up to the thing."""
    pos = room.of("Position")
    return [r.item_id for _, r, p in room.world.query(
        "RegistryId", "Position") if (p.x, p.y) == (pos.x, pos.y)]


def test_there_may_be_a_hollow_behind_a_banner(monkeypatch):
    rolls(monkeypatch, 20)
    room = Room("banner")
    use(room)
    assert lying(room) and room.level.decor[0].used
    rolls(monkeypatch, 2)
    room = Room("banner")
    assert t("device.banner_wall") in use(room)


def test_a_hand_through_a_grate_gets_coins_or_teeth(monkeypatch):
    rolls(monkeypatch, 18)
    room = Room("floor-grate")
    use(room)
    assert lying(room) == ["gold"]
    rolls(monkeypatch, 1)
    room = Room("floor-grate", hp=1)
    use(room)
    assert room.of("Health").current == 1, "it never kills"


def test_loose_cables_shock_the_foes_beside_them():
    room = Room("loose-cables")
    assert t("device.cables_idle") in use(room)
    assert not room.level.decor[0].used
    foe = room.world.create_entity({
        "AI": AI(behavior="aggressive_melee"), "Position": Position(5, 3, "t"),
        "Health": Health(40, 40), "Description": Description(name="foe")})
    use(room)
    assert room.world.get_component(foe, "Health").current < 40
    assert room.level.decor[0].used


def test_a_machine_fills_an_empty_wand():
    room = Room("reactor", items=("wand_cold",))
    wand = room.world.get_component(room.of("Inventory").slots[0], "Wand")
    wand.charges = 0
    use(room)
    assert wand.charges == wand.max_charges
    assert room.level.decor[0].used
    room = Room("reactor")
    assert t("device.power_hum") in use(room)
    assert not room.level.decor[0].used


def test_a_machine_makes_something():
    room = Room("fabricator")
    use(room)
    assert lying(room) and room.level.decor[0].used


def test_a_mirror_shows_a_door_that_the_room_does_not(monkeypatch):
    rolls(monkeypatch, 15)
    room = Room("mirror")
    near, far = room.level.tile_at(7, 3), room.level.tile_at(8, 8)
    near.feature = far.feature = "door_secret"
    near.terrain = Terrain.FLOOR
    assert t("device.mirror_door") in use(room)
    assert near.feature == "door_closed" and far.feature == "door_secret"
    room = Room("mirror")
    assert t("device.mirror_self") in use(room)


@pytest.mark.parametrize("luck, key", [(1, "table_cuts"), (15, "table_sews")])
def test_the_table_cuts_or_sews(monkeypatch, luck, key):
    rolls(monkeypatch, luck)
    room = Room("surgery-table", hp=5)
    said = use(room)
    assert (room.of("Health").current > 5) == (key == "table_sews")
    assert said and room.level.decor[0].used


def test_nothing_on_the_floor_of_a_wreck_is_only_to_look_at():
    for thing in ("winch", "gears", "rubble", "shackles", "counter", "loom",
                  "data-bank", "holo-table", "growth-vat", "capsule",
                  "power-cells", "generator", "pylon", "exo-suit",
                  "pilot-seat", "junction-box", "candelabrum"):
        assert THINGS[thing].use, thing
        room = Room(thing, hp=20)
        assert use(room), thing
        assert len(foes(room)) <= 1


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_all_is_said(lang):
    init(lang)
    for key in devices.WORDS:
        assert t(key) != key
