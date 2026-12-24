"""Every sub-hex of a flower can be explored."""

from __future__ import annotations

import asyncio

import pytest

from nhc.core.actions import SearchAction
from nhc.core.game import Game
from nhc.dungeon.model import Terrain
from nhc.entities.registry import EntityRegistry
from nhc.hexcrawl.mode import GameMode
from nhc.hexcrawl.model import Biome, HexFeatureType, MinorFeatureType
from nhc.i18n import init as i18n_init, t


class _Client:
    game_mode = "classic"
    lang = "en"
    edge_doors = False

    def __init__(self) -> None:
        self.messages: list[str] = []
        self.todo: list[tuple] = []

    def add_message(self, text, *_a, **_kw) -> None:
        self.messages.append(text)

    async def get_input(self):
        return self.todo.pop(0) if self.todo else ("disconnect", None)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *_a, **_kw: None


@pytest.fixture
def game(tmp_path):
    i18n_init("en")
    EntityRegistry.discover_all()
    mode = GameMode.HEX_EASY
    g = Game(client=_Client(), backend=None, style="classic",
             world_type=mode.world_type, difficulty=mode.difficulty,
             save_dir=tmp_path, seed=42)
    g.initialize()
    return g


def _enter(game, macro, sub) -> str:
    game.hex_world.enter_flower(macro, sub)
    game.renderer.todo = [("hex_enter", None)]
    return asyncio.run(game._hex._process_flower_turn())


def _bare(game):
    macro = game.hex_player_position
    cell = game.hex_world.get_cell(macro)
    return macro, next(
        (c, sc) for c, sc in cell.flower.cells.items()
        if sc.minor_feature is MinorFeatureType.NONE
        and sc.major_feature is HexFeatureType.NONE)


def test_a_whole_flower_can_be_explored(game):
    macro = game.hex_player_position
    cell = game.hex_world.get_cell(macro)
    for sub in cell.flower.cells:
        assert _enter(game, macro, sub) == "entered", sub
        assert game.level is not None
        game._exit_to_overland_sync()


@pytest.mark.parametrize("biome", [b for b in Biome if b is not Biome.WATER])
def test_open_country_is_told_and_drawn_as_its_land(game, biome):
    from nhc.sites._ground import BIOME_GROUND

    macro, (sub, sc) = _bare(game)
    sc.biome, sc.has_river = biome, False
    assert _enter(game, macro, sub) == "entered"
    assert t(f"hex.wild.{biome.value}") in game.renderer.messages
    assert not t(f"hex.wild.{biome.value}").startswith("hex.")
    assert game._active_site.kind == "wild"
    assert game.level.metadata.ground == BIOME_GROUND.get(biome, "")
    assert game._leave_site_narration_key() == "leave_site.exit_wild"


def test_the_river_of_the_map_runs_through(game):
    macro, (sub, sc) = _bare(game)
    sc.has_river = True
    _enter(game, macro, sub)
    assert t("hex.wild.river") in game.renderer.messages
    assert any(tile.terrain is Terrain.WATER
               for tile in game.level.iter_tiles())


def test_one_leaves_by_walking_off(game):
    macro, (sub, _) = _bare(game)
    _enter(game, macro, sub)
    pos = game.world.get_component(game.player_id, "Position")
    pos.y = game.level.height - 1
    assert game._is_site_edge_exit(0, 1)


def test_coming_back_finds_the_same_place(game):
    macro, (sub, _) = _bare(game)
    _enter(game, macro, sub)
    first = game.level
    game._exit_to_overland_sync()
    _enter(game, macro, sub)
    assert game.level is first


def test_what_was_searched_or_dug_stays_so(game):
    """A site that is built again gives nothing twice."""
    macro, (sub, _) = _bare(game)
    _enter(game, macro, sub)
    level = game.level
    level.tile_at(2, 2).buried = ["rope"]
    game._apply_site_mutations_to_level(level, {
        "searched": [[4, 4]], "terrain": {"2,2": "unearthed"}})
    assert (4, 4) in level.spent
    assert level.tile_at(2, 2).buried == []
    assert level.tile_at(2, 2).terrain is Terrain.GRASS


def test_a_walked_place_is_known_and_its_record_kept(game):
    macro, (sub, _) = _bare(game)
    assert not game.has_walked_sub_hex(macro, sub)
    _enter(game, macro, sub)
    game._exit_to_overland_sync()
    assert game.has_walked_sub_hex(macro, sub)
    # Out of memory, its record is on disk; asking must not eat it.
    manager = game._site_cache_manager
    key = ("sub", macro.q, macro.r, sub.q, sub.r, 1)
    path = manager._path_for(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}")
    manager._entries.clear()
    game._site_cache.clear()
    assert game.has_walked_sub_hex(macro, sub)
    assert path.exists()


def test_what_was_searched_and_foraged_is_saved(game):
    from nhc.core.save import _deserialize_hex_world, _serialize_hex_world

    macro, (sub, sc) = _bare(game)
    sc.searched, sc.foraged_day = True, 4
    back = _deserialize_hex_world(_serialize_hex_world(game.hex_world))
    again = back.get_cell(macro).flower.cells[sub]
    assert (again.searched, again.foraged_day) == (True, 4)


def test_a_marked_place_lies_in_the_country_of_its_hex(game):
    """The road and the river of the sub-hex go through it, and a den
    knows what lives there."""
    from nhc.hexcrawl.model import MinorFeatureType
    from nhc.sites._types import SiteTier

    macro, (sub, sc) = _bare(game)
    sc.minor_feature, sc.has_river = MinorFeatureType.LAIR, True
    sc.biome = Biome.FOREST
    asyncio.run(game.enter_site(
        macro, sub, "den", SiteTier.SMALL,
        feature=MinorFeatureType.LAIR, biome=Biome.FOREST))
    level = game.level
    assert game._active_site.open_country
    assert level.metadata.faction == "forest_beasts"
    wet = {x for x, _, t in level.iter_world()
           if t.terrain is Terrain.WATER}
    assert wet == set(range(level.width))


def test_a_portal_shows_the_other_side_and_then_leads_there(game):
    hw = game.hex_world
    for cell in hw.cells.values():
        if cell.feature is HexFeatureType.PORTAL:
            cell.feature = HexFeatureType.NONE
    macro, (sub, sc) = _bare(game)
    there = next(c for c in hw.cells if c not in hw.revealed)
    hw.cells[there].feature = HexFeatureType.PORTAL
    hw.cells[macro].feature = sc.major_feature = HexFeatureType.PORTAL
    assert _enter(game, macro, sub) == "entered"
    pos = game.world.get_component(game.player_id, "Position")
    pos.x, pos.y = game._active_site.heart

    def search():
        action = SearchAction(game.player_id, hex_world=hw)
        for event in asyncio.run(action.execute(game.world, game.level)):
            asyncio.run(game.event_bus.emit(event))

    search()
    assert there in hw.revealed and game.level is not None
    search()
    assert game.level is None
    assert game.hex_player_position == hw.exploring_hex == there
    assert there in hw.visited


def test_a_portal_with_nowhere_to_go_only_hums(game):
    from nhc.core.actions._nature import far_side
    hw = game.hex_world
    for cell in hw.cells.values():
        cell.feature = HexFeatureType.NONE
    macro, (sub, _) = _bare(game)
    hw.enter_flower(macro, sub)
    assert far_side(hw) is None


def test_what_is_searched_indoors_is_not_searched_outdoors(game):
    """The floors of a house have their own record in that of the site."""
    from nhc.core.events import FurnitureUsed
    from nhc.sites._site import assemble_site
    import random

    macro, (sub, _) = _bare(game)
    _enter(game, macro, sub)
    outdoors = game.level
    house = assemble_site("cottage", "h", random.Random(1))
    floor = next(f for b in house.buildings for f in b.floors if f.decor)
    thing = floor.decor[0]
    game.level = floor
    game._on_furniture_used(FurnitureUsed(x=thing.x, y=thing.y))
    game.level = outdoors
    game._on_furniture_used(FurnitureUsed(x=1, y=2))
    record = game._site_cache_manager._entries[
        game._active_site_cache_key()]["mutations"]
    assert record["searched"] == [[1, 2]]
    assert record["searched_indoors"] == [[floor.id, thing.x, thing.y]]

    again = assemble_site("cottage", "h", random.Random(1))
    game._apply_site_mutations_to_level(again.surface, record, site=again)
    floors = {f.id: f for b in again.buildings for f in b.floors}
    assert floors[floor.id].decor[0].used
    assert (thing.x, thing.y) not in again.surface.spent
