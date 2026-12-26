"""Doing things with the furniture of a house."""

from __future__ import annotations

import asyncio

import pytest

from nhc.core.actions import SearchAction
from nhc.core.actions import _household as house
from nhc.core.actions._furniture import FINDS
from nhc.core.actions._movement import BumpAction, MoveAction
from nhc.core.ecs import World
from nhc.core.events import MessageEvent
from nhc.dungeon.model import Decor, Level, Terrain, Tile
from nhc.dungeon.settle import settle
from nhc.entities.components import (
    AI, BlocksMovement, Description, Equipment, Health, Hunger, Inventory,
    Player, Poison, Position, Stats, StatusEffect,
)
from nhc.entities.registry import EntityRegistry
from nhc.hexcrawl.coords import HexCoord
from nhc.hexcrawl.model import Biome, HexCell, HexFeatureType, HexWorld
from nhc.i18n import init as i18n_init, t
from nhc.rendering.things import THINGS
from nhc.utils.rng import set_seed


@pytest.fixture(autouse=True)
def _ready():
    i18n_init("en")
    EntityRegistry.discover_all()
    set_seed(3)


@pytest.fixture
def lucky(monkeypatch):
    monkeypatch.setattr(house, "d20", lambda: 20)


@pytest.fixture
def unlucky(monkeypatch):
    monkeypatch.setattr(house, "d20", lambda: 1)


class Room:
    """A hero at 3,3 of a room, with things beside them at 4,3."""

    def __init__(self, *things: str, hp: int = 5, items=()):
        self.level = Level.create_empty("t", "t", 1, 9, 9)
        for x, y, _ in list(self.level.iter_world()):
            self.level.set_tile(x, y, Tile(Terrain.FLOOR, visible=True))
        self.level.decor = [Decor(thing, 4, 3 + i)
                            for i, thing in enumerate(things)]
        settle(self.level)
        self.world = World()
        self.hero = self.world.create_entity({
            "Player": Player(), "Position": Position(3, 3, "t"),
            "Description": Description(name="hero"), "Stats": Stats(),
            "BlocksMovement": BlocksMovement(), "Inventory": Inventory(),
            "Equipment": Equipment(), "Hunger": Hunger(current=300),
            "Health": Health(current=hp, maximum=30)})
        for item in items:
            self.give(item)
        self.hex_world = None

    def give(self, item: str) -> int:
        eid = self.world.create_entity(EntityRegistry.get_item(item))
        self.of("Inventory").slots.append(eid)
        return eid

    def of(self, component: str):
        return self.world.get_component(self.hero, component)

    def carried(self) -> list[str]:
        return [self.world.get_component(i, "RegistryId").item_id
                for i in self.of("Inventory").slots]

    def lying(self) -> list[str]:
        return [r.item_id for _, r, p in self.world.query(
            "RegistryId", "Position") if (p.x, p.y) == (3, 3)]

    def do(self, action) -> list[str]:
        events = asyncio.run(action.execute(self.world, self.level))
        return [e.text for e in events if isinstance(e, MessageEvent)]

    def search(self) -> list[str]:
        return self.do(SearchAction(self.hero, hex_world=self.hex_world))

    def bump(self) -> list[str]:
        return self.do(BumpAction(self.hero, 1, 0, hex_world=self.hex_world))


def _map() -> HexWorld:
    hw = HexWorld(pack_id="t", seed=1, width=8, height=8)
    for q in range(8):
        for r in range(8):
            hw.set_cell(HexCell(HexCoord(q, r), Biome.HILLS))
    hw.exploring_hex = HexCoord(3, 3)
    return hw


@pytest.mark.parametrize("bed", ["bed", "double-bed", "straw-bed"])
def test_a_bed_is_for_sleeping_once_a_day(bed):
    room = Room(bed)
    room.hex_world = _map()
    hour, day = room.hex_world.hour, room.hex_world.day
    room.search()
    assert room.of("Health").current > 5
    assert room.hex_world.hour != hour
    before = room.of("Health").current
    assert room.search() == [t("house.sleep_not_tired")]
    assert room.of("Health").current == before
    room.hex_world.day = day + 1
    room.search()
    assert room.of("Health").current > before


def test_nobody_sleeps_with_an_enemy_in_the_room():
    room = Room("bed")
    room.world.create_entity({
        "AI": AI(behavior="aggressive_melee"), "Position": Position(7, 7, "t")})
    assert room.search() == [t("house.sleep_danger")]
    assert room.of("Health").current == 5


def test_a_kitchen_cooks_what_one_has_foraged():
    room = Room("cauldron", items=("fish", "rope"))
    said = room.search()
    assert room.carried() == ["rope"]
    assert room.of("Hunger").current > 600 and room.of("Health").current > 5
    assert len(said) == 1 and "fish" in said[0].lower()
    assert room.search() == [t("house.cook_nothing")]


def test_a_hearth_cooks_first_and_warms_afterwards():
    room = Room("hearth", items=("fish",))
    assert "fish" in room.bump()[0].lower()
    assert "HP" in room.bump()[0]


def test_herbs_become_a_potion(lucky):
    room = Room("alchemy-table", items=("healing_herbs",))
    room.bump()
    assert room.lying() == ["potion_healing"] and room.carried() == []


def test_or_a_foul_smoke(unlucky):
    room = Room("alchemy-table", items=("healing_herbs",))
    assert room.bump() == [t("house.brew_smoke")]
    assert room.lying() == room.carried() == []


def test_every_recipe_is_of_known_items():
    for raw, brew in house.BREWS.items():
        assert EntityRegistry.get_item(raw) and EntityRegistry.get_item(brew)
    for raw in house.RAW:
        assert EntityRegistry.get_item(raw)


def test_a_weapon_is_honed_and_hits_harder():
    room = Room("anvil")
    assert room.bump() == [t("house.hone_no_weapon")]
    room.of("Equipment").weapon = room.give("sword")
    room.bump()
    assert room.of("StatusEffect").honed > 0
    assert room.bump() == [t("house.hone_enough")]


def test_a_honed_blade_adds_to_the_damage(monkeypatch):
    from nhc.core.actions import MeleeAttackAction
    from nhc.core.actions import _combat

    monkeypatch.setattr(_combat, "resolve_melee_attack",
                        lambda *a, **k: (True, 3), raising=False)

    def wound(honed: int, armed: bool) -> int:
        set_seed(11)
        room = Room()
        if armed:
            room.of("Equipment").weapon = room.give("sword")
        room.world.add_component(
            room.hero, "StatusEffect", StatusEffect(honed=honed))
        orc = room.world.create_entity({
            "Position": Position(4, 3, "t"), "Stats": Stats(dexterity=-9),
            "Health": Health(current=99, maximum=99),
            "Description": Description(name="orc")})
        room.do(MeleeAttackAction(room.hero, orc))
        return 99 - room.world.get_component(orc, "Health").current

    assert wound(5, True) == wound(0, True) + 1
    assert wound(5, False) == wound(0, False)


def test_a_dummy_teaches_a_little_once_a_day():
    room = Room("training-dummy")
    room.bump()
    assert 0 < room.of("Player").xp <= 25
    xp = room.of("Player").xp
    assert room.bump() == [t("house.train_enough")]
    assert room.of("Player").xp == xp


@pytest.mark.parametrize("thing", ["lectern", "globe", "orb"])
def test_books_and_globes_tell_of_places(thing, lucky):
    room = Room(thing)
    room.hex_world = _map()
    there = HexCoord(3, 0)
    room.hex_world.cells[there].feature = HexFeatureType.TOWER
    said = room.search()
    assert there in room.hex_world.revealed
    assert "tower" in said[0].lower()
    assert room.search() == [t("explore.you_search_nothing")] or (
        THINGS[thing].solid)


def test_a_telescope_shows_the_land_around():
    room = Room("telescope")
    room.hex_world = _map()
    room.search()
    assert len(room.hex_world.revealed) >= 15


def test_washing_takes_the_poison_off():
    room = Room("washbasin")
    room.world.add_component(room.hero, "Poison", Poison())
    assert room.bump() == [t("house.wash_poison")]
    assert not room.world.has_component(room.hero, "Poison")
    assert room.bump() == [t("house.wash_clean")]


def test_a_cage_may_hold_something_that_bites(unlucky):
    room = Room("cage")
    assert room.bump() == [t("house.cage_beast")]
    assert len(list(room.world.query("AI", "Position"))) == 1


def test_a_cage_may_hold_a_grateful_bird(lucky):
    room = Room("cage")
    assert room.bump() == [t("house.cage_bird")]
    assert len(room.lying()) == 1


def test_playing_the_harp_to_people_pays(lucky):
    room = Room("harp")
    assert room.search() == [t("house.play_alone")]
    room = Room("harp")
    room.world.create_entity({
        "AI": AI(behavior="idle"), "Position": Position(5, 5, "t")})
    room.search()
    assert room.of("Player").gold > 0


def test_a_grave_has_its_own_words():
    said = set()
    for y in range(3):
        room = Room("gravestone")
        room.level.decor[0].y = 2 + y
        said |= set(room.search())
    assert said <= {t(f"epitaph.{i}") for i in range(house.EPITAPHS)}
    assert len(said) >= 2


def test_a_cow_is_milked_once_a_day():
    room = Room()       # (a live one is tried in ``test_fauna.py``)
    room.level.decor.append(Decor("cow", 4, 3))
    room.search()
    assert room.of("Hunger").current > 300
    assert room.search() == [t("house.milk_dry")]


def test_what_is_ready_goes_before_what_is_not():
    room = Room("washbasin", "wardrobe")
    room.search()       # one washes first
    assert room.level.decor[1].used is False
    room.search()
    assert room.level.decor[1].used is True


def test_one_is_told_of_a_kind_of_thing_once():
    room = Room("bed", "bed")
    told = []
    for dx, dy in ((1, 0), (0, 1), (0, -1)):
        told += room.do(MoveAction(room.hero, dx, dy))
    assert len([s for s in told if "bed" in s]) == 1


def test_things_reached_for_are_told_even_at_a_workbench():
    room = Room("anvil")
    parts = EntityRegistry.get_item("rope")
    parts["Position"] = Position(4, 3, "t")
    room.world.create_entity(parts)
    assert any("rope" in s for s in room.bump())
    assert room.lying() == ["rope"]


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_every_word_is_translated(lang):
    i18n_init(lang)
    for key in house.WORDS:
        assert t(key) != key, key


def test_racks_and_rugs_have_something_to_find():
    for thing, use in (("weapon-rack", "arms"), ("armor-stand", "armour"),
                       ("rug", "under"), ("cobweb", "web")):
        assert THINGS[thing].use == use and FINDS[use]


def test_a_shelf_has_something_to_read_when_it_has_nothing_to_take(
        monkeypatch, unlucky):
    monkeypatch.setitem(FINDS, "books", [])
    room = Room("bookshelf")
    said = room.bump()
    assert said[0] in {t("house.leaf_through", book=t(f"book.{i}"))
                       for i in range(house.BOOKS)}
    assert len(said) == 1 and room.level.decor[0].used


def test_a_lucky_reader_finds_a_map_in_a_book(monkeypatch, lucky):
    monkeypatch.setitem(FINDS, "books", [])
    room = Room("bookshelf")
    room.hex_world = _map()
    room.hex_world.cells[HexCoord(3, 0)].feature = HexFeatureType.TOWER
    assert "tower" in room.bump()[1].lower()
    assert HexCoord(3, 0) in room.hex_world.revealed


def test_what_an_author_put_on_a_shelf_is_what_one_finds():
    room = Room("bookshelf")
    room.level.decor[0].holds = (("rope", ""),)
    assert len(room.bump()) == 1 and room.lying() == ["rope"]


def test_practice_can_make_one_level_up():
    room = Room("training-dummy")
    player = room.of("Player")
    player.xp = player.xp_to_next - 1
    said = room.bump()
    assert player.level == 2 and len(said) >= 2


def test_a_level_saved_before_a_field_existed_still_plays():
    import pickle

    room = Room("bed")
    for name in ("told", "spent"):
        del room.level.__dict__[name]
    room.level = pickle.loads(pickle.dumps(room.level))
    assert room.level.told == set() and room.level.spent == set()
    room.do(MoveAction(room.hero, 0, 1))


# ── the tools of a trade ─────────────────────────────────────

@pytest.mark.parametrize("thing, given, left, made", [
    ("tanning-frame", ["hide"] * 3, ["hide"], ["leather_armor"]),
    ("tanning-frame", ["hide"], ["hide"], []),
    ("loom", ["twine"] * 2, [], ["rope"]),
    ("chopping-block", ["game_meat"], [], ["dried_meat"] * 2),
    ("chopping-block", ["fish"], ["fish"], []),
])
def test_a_trade_makes_one_thing_of_another(thing, given, left, made):
    from nhc.core.actions._spot import Spot
    room = Room(thing, items=given)
    use = THINGS[thing].use
    spot = Spot(room.world, room.level, room.hero, thing, 4, 3)
    ready = house.READY[use](spot)
    said, spent = house.WORKS[use](spot)
    assert ready is bool(made) and said and not spent
    assert room.carried() == left and room.lying() == made


def test_one_bakes_a_loaf_a_day():
    from nhc.core.actions._spot import Spot
    room = Room("dough-table")
    spot = Spot(room.world, room.level, room.hero, "dough-table", 4, 3)
    house.WORKS["knead"](spot)
    house.WORKS["knead"](spot)
    assert room.lying() == ["bread"]
