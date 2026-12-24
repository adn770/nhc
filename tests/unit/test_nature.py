"""Searching what grows, lies or stands outdoors."""

from __future__ import annotations

import asyncio

import pytest

from nhc.core.actions import SearchAction
from nhc.core.actions import _nature as nature
from nhc.core.actions._furniture import FINDS
from nhc.core.actions._interaction import DigFloorAction
from nhc.core.actions._movement import BumpAction, MoveAction
from nhc.core.ecs import World
from nhc.core.events import (
    FurnitureUsed, LevelEntered, MessageEvent, TerrainChanged,
)
from nhc.dungeon.model import Decor, Level, Terrain, Tile
from nhc.dungeon.settle import settle
from nhc.entities.components import (
    BlocksMovement, Description, Equipment, Health, Inventory, Player, Position, Stats,
)
from nhc.entities.registry import EntityRegistry
from nhc.hexcrawl.coords import HexCoord
from nhc.hexcrawl.model import Biome, HexCell, HexFeatureType, HexWorld
from nhc.i18n import init as i18n_init, t
from nhc.rendering.things import FEATURE_THINGS, THINGS
from nhc.utils.rng import set_seed


@pytest.fixture(autouse=True)
def _ready():
    i18n_init("en")
    EntityRegistry.discover_all()
    set_seed(3)


def _field(*decor: Decor, feature: str = "", hp: int = 5):
    """A hero at 3,3 of a small meadow; ``feature`` is under them."""
    level = Level.create_empty("t", "t", 1, 8, 8)
    for x, y, _ in list(level.iter_world()):
        level.set_tile(x, y, Tile(Terrain.GRASS))
    level.metadata.prerevealed = True
    level.decor = list(decor)
    if feature:
        level.tile_at(3, 3).feature = feature
    settle(level)
    world = World()
    hero = world.create_entity({
        "Player": Player(), "Position": Position(3, 3, level.id),
        "Description": Description(name="hero"), "Stats": Stats(),
        "BlocksMovement": BlocksMovement(), "Inventory": Inventory(),
        "Health": Health(current=hp, maximum=20)})
    return world, level, hero


def _search(world, level, hero, hex_world=None):
    events = asyncio.run(
        SearchAction(hero, hex_world=hex_world).execute(world, level))
    return events, [e.text for e in events if isinstance(e, MessageEvent)]


def _roll(monkeypatch, value: int):
    monkeypatch.setattr(nature, "d20", lambda: value)


def _give(world, hero, item: str) -> None:
    eid = world.create_entity(EntityRegistry.get_item(item))
    world.get_component(hero, "Inventory").slots.append(eid)


def _on_ground(world, x=3, y=3) -> list[str]:
    return [d.name for _, d, p in world.query("Description", "Position")
            if (p.x, p.y) == (x, y) and d.name != "hero"]


def test_every_use_is_one_or_the_other():
    uses = {th.use for th in THINGS.values()} - {"", "drink"}
    # The shelves are read, and that work has a table of its own.
    assert uses == (set(FINDS) - {"books"}) | set(nature.WORKS)
    for use in FINDS:
        for item, *_ in FINDS[use]:
            assert EntityRegistry.get_item(item)


def test_every_centrepiece_of_a_small_site_is_good_for_something():
    idle = {tag for tag, (thing, _) in FEATURE_THINGS.items()
            if not THINGS[thing].use}
    # Read through its own entity; an unknown landmark; and the statue
    # and the tomb have what the works below give them.
    assert idle <= {"signpost", "landmark"}


def test_mushrooms_are_picked_once(monkeypatch):
    monkeypatch.setitem(FINDS, "mushrooms", [("mushroom", 1.0)])
    world, level, hero = _field(feature="mushrooms")
    events, said = _search(world, level, hero)
    assert any("mushroom" in s for s in said)
    assert [(e.x, e.y) for e in events
            if isinstance(e, FurnitureUsed)] == [(3, 3)]
    assert len(_on_ground(world)) == 1
    _, said = _search(world, level, hero)
    assert said == [t("explore.you_search_nothing")]


def test_one_thing_at_a_time_the_nearest_first(monkeypatch):
    monkeypatch.setitem(FINDS, "herbs", [])
    monkeypatch.setitem(FINDS, "remains", [])
    world, level, hero = _field(Decor("bones", 4, 4), Decor("flowers", 3, 3))
    assert "flowers" in _search(world, level, hero)[1][0]
    assert "bones" in _search(world, level, hero)[1][0]


def test_what_an_author_put_there_is_found():
    world, level, hero = _field(Decor("sack", 4, 3, holds=(("rope", ""),)))
    _search(world, level, hero)
    assert _on_ground(world) == ["Rope"]


def test_bees_sting_unless_smoked(monkeypatch):
    _roll(monkeypatch, 1)
    world, level, hero = _field(Decor("beehive", 4, 3), hp=2)
    _, said = _search(world, level, hero)
    assert t("nature.hive_stung") in said
    assert world.get_component(hero, "Health").current >= 1
    assert "Honeycomb" in _on_ground(world)

    world, level, hero = _field(Decor("beehive", 4, 3))
    _give(world, hero, "torch")
    _, said = _search(world, level, hero)
    assert t("nature.hive_smoked") in said
    assert world.get_component(hero, "Health").current == 5


def test_a_prayer_heard_is_a_blessing(monkeypatch):
    _roll(monkeypatch, 20)
    world, level, hero = _field(feature="shrine")
    _, said = _search(world, level, hero)
    assert said == [t("nature.pray_blessed")]
    assert world.get_component(hero, "StatusEffect").blessed > 0


def test_a_prayer_unheard(monkeypatch):
    _roll(monkeypatch, 1)
    world, level, hero = _field(feature="shrine")
    assert _search(world, level, hero)[1] == [t("nature.pray_silence")]


def test_a_solid_altar_is_prayed_at_by_walking_into_it(monkeypatch):
    _roll(monkeypatch, 20)
    world, level, hero = _field(Decor("altar", 4, 3))
    events = asyncio.run(BumpAction(hero, 1, 0).execute(world, level))
    assert t("nature.pray_blessed") in [
        e.text for e in events if isinstance(e, MessageEvent)]


def test_old_carvings_show_a_place_not_yet_known(monkeypatch):
    hw = HexWorld(pack_id="t", seed=1, width=8, height=8)
    for q in range(8):
        for r in range(8):
            hw.set_cell(HexCell(HexCoord(q, r), Biome.HILLS))
    hw.get_cell(HexCoord(3, 0)).feature = HexFeatureType.TOWER
    hw.exploring_hex = HexCoord(3, 3)
    _roll(monkeypatch, 20)
    world, level, hero = _field(feature="monolith")
    _, said = _search(world, level, hero, hw)
    assert HexCoord(3, 0) in hw.revealed
    assert "tower" in said[0].lower() and t("direction.n") in said[0]


def test_old_carvings_may_be_worn(monkeypatch):
    _roll(monkeypatch, 1)
    world, level, hero = _field(feature="monolith")
    assert _search(world, level, hero)[1] == [t("nature.runes_worn")]


def test_a_fire_warms(monkeypatch):
    world, level, hero = _field(feature="campfire")
    _, said = _search(world, level, hero)
    assert world.get_component(hero, "Health").current > 5
    assert said


def test_a_cold_fire_wants_a_light():
    world, level, hero = _field(Decor("cold-campfire", 4, 3))
    events, said = _search(world, level, hero)
    assert said == [t("nature.fire_no_light")]
    assert not any(isinstance(e, FurnitureUsed) for e in events)
    _give(world, hero, "tinderbox")
    _search(world, level, hero)
    assert world.get_component(hero, "Health").current > 5


def test_fishing_wants_a_rod_and_luck(monkeypatch):
    world, level, hero = _field()
    level.tile_at(4, 3).terrain = Terrain.WATER
    _roll(monkeypatch, 20)
    assert _search(world, level, hero)[1] == [t("explore.you_search_nothing")]
    _give(world, hero, "fishing_rod")
    _roll(monkeypatch, 1)
    assert _search(world, level, hero)[1] == [t("nature.fish_none")]
    _roll(monkeypatch, 20)
    _search(world, level, hero)
    assert _on_ground(world) == ["Fish"]
    # That pool is fished out, for now.
    assert _search(world, level, hero)[1] == [t("explore.you_search_nothing")]


def test_something_may_live_in_the_den(monkeypatch):
    _roll(monkeypatch, 1)
    world, level, hero = _field(feature="den_mouth")
    _, said = _search(world, level, hero)
    assert t("nature.den_awake") in said
    beasts = [p for _, _, p in world.query("AI", "Position")]
    assert len(beasts) == 1
    assert max(abs(beasts[0].x - 3), abs(beasts[0].y - 3)) == 1


def test_a_grave_in_a_field_is_dug_up_and_nobody_falls_through():
    world, level, hero = _field()
    level.tile_at(3, 3).buried = ["rope"]
    shovel = world.create_entity(EntityRegistry.get_item("shovel"))
    world.add_component(hero, "Equipment", Equipment(weapon=shovel))
    dig = DigFloorAction(hero)
    for turn in range(30):
        assert asyncio.run(dig.validate(world, level))
        events = asyncio.run(dig.execute(world, level))
        assert not any(isinstance(e, LevelEntered) for e in events)
        if not turn:
            assert _on_ground(world) == ["Rope"]
            assert any(isinstance(e, TerrainChanged)
                       and e.kind == "unearthed" for e in events)


def test_walking_onto_it_tells_that_it_can_be_searched():
    world, level, hero = _field(feature="mushrooms")
    world.get_component(hero, "Position").x = 2
    events = asyncio.run(MoveAction(hero, 1, 0).execute(world, level))
    said = [e.text for e in events if isinstance(e, MessageEvent)]
    assert len(said) == 1 and "mushroom" in said[0]
    level.spent.add((3, 3))
    world.get_component(hero, "Position").x = 2
    assert not asyncio.run(MoveAction(hero, 1, 0).execute(world, level))


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_every_word_is_translated(lang):
    i18n_init(lang)
    for key in nature.WORDS:
        assert t(key) != key, key
