"""Animals that move about and mind what is around them."""

from __future__ import annotations

import asyncio
from pathlib import Path

import nhc_render
import pytest

from nhc.ai import fauna
from nhc.core.actions import BumpAction
from nhc.core.actions._beasts import BeastAction
from nhc.core.actions._interaction import describe_tile
from nhc.core.ecs import World
from nhc.dungeon.model import (
    Decor, EntityPlacement, Level, SurfaceType, Terrain, Tile,
)
from nhc.dungeon.settle import settle
from nhc.entities.beasts import HABITS, HERS, let_loose, parts_of
from nhc.entities.components import (
    AI, BlocksMovement, Description, Health, Player, Position, RegistryId,
    Stats,
)
from nhc.entities.registry import EntityRegistry
from nhc.hexcrawl.model import Biome
from nhc.i18n import init as i18n_init
from nhc.rendering.things import THINGS
from nhc.sites._site import assemble_site
from nhc.sites.wild import assemble_wild
from nhc.utils.rng import set_seed
from nhc.utils.spatial import chebyshev


@pytest.fixture(autouse=True)
def _ready():
    EntityRegistry.discover_all()
    i18n_init("ca")
    set_seed(11)


def _field(side: int = 24) -> Level:
    level = Level.create_empty("field", "Field", 0, side, side)
    for y in range(side):
        for x in range(side):
            level.set_tile(x, y, Tile(
                terrain=Terrain.GRASS, surface_type=SurfaceType.FIELD,
                visible=True, explored=True))
    return level


def _hero(world: World, x: int, y: int) -> int:
    return world.create_entity({
        "Player": Player(), "Position": Position(x, y, "field"),
        "Stats": Stats(), "Health": Health(10, 10),
        "BlocksMovement": BlocksMovement()})


def _beast(world: World, thing: str, x: int, y: int) -> int:
    return world.create_entity({
        **parts_of(thing, at=(x, y)), "Position": Position(x, y, "field")})


def _at(world: World, eid: int) -> tuple[int, int]:
    pos = world.get_component(eid, "Position")
    return pos.x, pos.y


def _monster(world: World, x: int, y: int) -> int:
    return world.create_entity({
        "AI": AI(behavior="aggressive_melee"), "Health": Health(5, 5),
        "BlocksMovement": BlocksMovement(),
        "Position": Position(x, y, "field")})


def _item(world: World, item: str, x: int, y: int) -> int:
    return world.create_entity({
        "RegistryId": RegistryId(item), "Description": Description("pa"),
        "Position": Position(x, y, "field")})


def _run(world, level, hero, turns):
    said = []
    for _ in range(turns):
        said += [e.text for e in fauna.stir(world, level, hero)]
    return said


# ── from the drawing into play ───────────────────────────────

def test_every_kind_is_a_thing_with_a_name():
    for thing in HABITS:
        assert thing in THINGS
    for hers in HERS.values():
        assert hers <= set(HABITS)


def test_the_animals_of_a_level_come_to_life_when_it_is_played():
    level = _field()
    level.decor = [Decor("sheep", 5, 5, facing="west", size=1.2, turn=10),
                   Decor("boulder", 8, 8)]
    settle(level)
    assert [d.thing for d in level.decor] == ["boulder"]
    one, = level.entities
    assert (one.entity_type, one.entity_id, one.x, one.y) == (
        "beast", "sheep", 5, 5)
    assert one.extra == {"size": 1.2, "turn": 100.0}
    settle(level)
    assert len(level.entities) == 1


@pytest.mark.parametrize("how", [
    {"look": "it has two heads"}, {"holds": (("gold", "1d6"),)},
    {"secret": True}])
def test_one_that_an_author_wrote_of_stays_as_it_is(how):
    level = _field()
    level.decor = [Decor("sheep", 5, 5, **how)]
    let_loose(level)
    assert level.decor and not level.entities


def test_two_do_not_start_on_one_square():
    level = _field()
    level.entities = [EntityPlacement("creature", "farmer", 5, 5)]
    level.decor = [Decor("chicken", 5, 5),
                   Decor("cow", 6, 6), Decor("dog", 6, 6)]
    let_loose(level)
    assert [d.thing for d in level.decor] == ["chicken", "dog"]


def test_a_farm_has_them():
    import random
    site = assemble_site("farm", "f1", random.Random(3))
    settle(site.surface)
    assert any(e.entity_type == "beast" for e in site.surface.entities)
    assert not any(d.thing in HABITS for d in site.surface.decor)


def test_wild_lands_have_beasts_of_their_own():
    import random
    seen = set()
    for seed in range(12):
        for biome in (Biome.FOREST, Biome.MARSH, Biome.DEADLANDS):
            site = assemble_wild(f"w{seed}", random.Random(seed), biome=biome)
            seen |= {(biome, d.thing) for d in site.surface.decor}
    assert {(Biome.FOREST, "doe"), (Biome.FOREST, "squirrel"),
            (Biome.MARSH, "heron"), (Biome.DEADLANDS, "crow")} <= seen
    assert (Biome.DEADLANDS, "doe") not in seen


# ── their ways ───────────────────────────────────────────────

def test_a_herd_moves_but_stays_together_and_near_home():
    world, level = World(), _field()
    hero = _hero(world, 2, 2)
    sheep = [_beast(world, "sheep", 10 + i, 10) for i in range(4)]
    before = [_at(world, s) for s in sheep]
    _run(world, level, hero, 80)
    after = [_at(world, s) for s in sheep]
    assert before != after and len(set(after)) == 4
    for at, home in zip(after, before):
        assert chebyshev(*at, *home) <= HABITS["sheep"].roam


def test_a_fence_keeps_them_in():
    world, level = World(), _field()
    ring = {(x, y) for x in range(8, 13) for y in range(8, 13)
            if x in (8, 12) or y in (8, 12)}
    level.decor = [Decor("fence", *s) for s in sorted(ring)]
    hero = _hero(world, 2, 2)
    goat = _beast(world, "goat", 10, 10)
    for _ in range(150):
        fauna.stir(world, level, hero)
        x, y = _at(world, goat)
        assert 9 <= x <= 11 and 9 <= y <= 11


@pytest.mark.parametrize("feature", ["door_closed", "stairs_down", "tree"])
def test_nothing_walks_onto_a_door_a_stair_or_a_tree(feature):
    world, level = World(), _field()
    for x in range(24):
        for y in range(24):
            if (x, y) != (10, 10):
                level.tile_at(x, y).feature = feature
    hero = _hero(world, 5, 5)
    pig = _beast(world, "pig", 10, 10)
    _run(world, level, hero, 40)
    assert _at(world, pig) == (10, 10)


def test_wild_ones_run_from_the_hero_and_are_gone_at_the_edge():
    world, level = World(), _field()
    hero = _hero(world, 12, 12)
    doe = _beast(world, "doe", 12, 8)
    fauna.stir(world, level, hero)
    assert chebyshev(*_at(world, doe), 12, 12) == 6
    said, pos = [], world.get_component(hero, "Position")
    for _ in range(20):
        if world.has_component(doe, "Beast"):
            pos.x, pos.y = _at(world, doe)[0], _at(world, doe)[1] + 3
            said += _run(world, level, hero, 1)
    assert not world.has_component(doe, "Beast")
    assert any("cérvola" in line for line in said)


def test_a_crow_takes_wing_and_a_squirrel_goes_up_a_tree():
    world, level = World(), _field()
    level.tile_at(9, 8).feature = "tree"
    hero = _hero(world, 10, 10)
    crow = _beast(world, "crow", 10, 12)
    squirrel = _beast(world, "squirrel", 9, 9)
    said = _run(world, level, hero, 1)
    assert not world.has_component(crow, "Beast")
    assert not world.has_component(squirrel, "Beast")
    assert len(said) == 2


def test_only_swimmers_go_into_the_water_and_a_frog_jumps_in():
    world, level = World(), _field()
    for y in range(24):
        for x in range(13, 24):
            level.tile_at(x, y).terrain = Terrain.WATER
    hero = _hero(world, 10, 10)
    frog = _beast(world, "frog", 12, 10)
    hen = _beast(world, "chicken", 12, 14)
    for _ in range(30):
        fauna.stir(world, level, hero)
        x, y = _at(world, hen)
        assert level.tile_at(x, y).terrain is Terrain.GRASS
    assert level.tile_at(*_at(world, frog)).terrain is Terrain.WATER


def test_they_run_from_monsters():
    world, level = World(), _field()
    hero = _hero(world, 2, 10)
    cow = _beast(world, "cow", 10, 10)
    _monster(world, 12, 10)
    _run(world, level, hero, 3)
    assert chebyshev(*_at(world, cow), 12, 10) >= 4


def test_a_dog_eats_what_it_is_given_and_goes_along():
    world, level = World(), _field()
    hero = _hero(world, 10, 10)
    dog = _beast(world, "dog", 13, 10)
    meat = _item(world, "dried_meat", 11, 10)
    said = _run(world, level, hero, 4)
    assert not world.has_component(meat, "RegistryId")
    assert world.get_component(dog, "Beast").fed
    assert len(said) == 2
    pos = world.get_component(hero, "Position")
    for _ in range(12):
        pos.y += 1
        fauna.stir(world, level, hero)
    assert chebyshev(*_at(world, dog), pos.x, pos.y) <= 2


def test_nobody_eats_what_it_does_not_like():
    world, level = World(), _field()
    hero = _hero(world, 10, 14)
    _beast(world, "cow", 12, 10)
    meat = _item(world, "dried_meat", 11, 10)
    sword = _item(world, "sword", 13, 10)
    _run(world, level, hero, 10)
    assert world.has_component(meat, "RegistryId")
    assert world.has_component(sword, "RegistryId")


def test_a_dog_barks_once_at_a_monster_nobody_sees():
    world, level = World(), _field()
    hero = _hero(world, 10, 10)
    _beast(world, "dog", 11, 11)
    _monster(world, 18, 11)
    level.tile_at(18, 11).visible = False
    said = _run(world, level, hero, 6)
    assert sum("borda" in line for line in said) == 1


def test_a_goose_gives_the_hero_away():
    world, level = World(), _field()
    hero = _hero(world, 10, 10)
    goose = _beast(world, "goose", 11, 11)
    foe = _monster(world, 18, 11)
    said = _run(world, level, hero, 1)
    assert world.get_component(foe, "AI").heard == _at(world, goose)
    assert len(said) == 1


def test_a_fox_gets_a_hen_unless_there_is_a_dog():
    for dog in (False, True):
        world, level = World(), _field()
        hero = _hero(world, 2, 2)
        _beast(world, "fox", 14, 10)
        hen = _beast(world, "chicken", 11, 10)
        if dog:
            _beast(world, "dog", 12, 10)
        _run(world, level, hero, 12)
        assert world.has_component(hen, "Beast") is dog


def test_those_far_away_stand_still():
    world, level = World(), _field(60)
    hero = _hero(world, 2, 2)
    goat = _beast(world, "goat", 50, 50)
    _run(world, level, hero, 60)
    assert _at(world, goat) == (50, 50)


# ── the hero and they ────────────────────────────────────────

def _bump(world, level, hero, dx, dy):
    action = BumpAction(hero, dx, dy).resolve(world, level)
    assert isinstance(action, BeastAction)
    return [e.text for e in asyncio.run(action.execute(world, level))
            if hasattr(e, "text")]


def test_bumping_strokes_it_first_and_then_gets_past():
    world, level = World(), _field()
    hero = _hero(world, 10, 10)
    sheep = _beast(world, "sheep", 11, 10)
    assert any("ovella" in line for line in _bump(world, level, hero, 1, 0))
    assert _at(world, hero) == (10, 10)
    _bump(world, level, hero, 1, 0)
    assert _at(world, hero) == (11, 10)
    assert _at(world, sheep) == (10, 10)


def test_a_cow_is_milked_once_a_day():
    world, level = World(), _field()
    hero = _hero(world, 10, 10)
    _beast(world, "cow", 11, 10)
    _bump(world, level, hero, 1, 0)
    assert _at(world, hero) == (10, 10)
    _bump(world, level, hero, 1, 0)
    assert _at(world, hero) == (11, 10)


def test_one_with_nothing_to_give_steps_aside_at_once():
    world, level = World(), _field()
    hero = _hero(world, 10, 10)
    _beast(world, "boar", 11, 10)
    _bump(world, level, hero, 1, 0)
    assert _at(world, hero) == (11, 10)


def test_looking_at_a_square_names_the_animal():
    world, level = World(), _field()
    hero = _hero(world, 10, 10)
    _beast(world, "fox", 11, 10)
    assert describe_tile(world, level, hero, 11, 10) == ["guineu"]


def test_nothing_takes_them_for_an_enemy():
    for thing in HABITS:
        parts = parts_of(thing)
        assert "AI" not in parts and "Health" not in parts


# ── how they are drawn ───────────────────────────────────────

def test_the_client_is_told_what_to_draw():
    from nhc.rendering.web_client import WebClient
    world, level = World(), _field()
    hero = _hero(world, 10, 10)
    eid = _beast(world, "goat", 11, 10)
    world.get_component(eid, "Beast").turn = 90.0
    client = WebClient.__new__(WebClient)
    one = next(e for e in client._gather_entities(world, level, hero)
               if e["id"] == eid)
    assert (one["thing"], one["size"], one["turn"]) == ("goat", 1.0, 90.0)
    assert one["glyph"]


def test_the_client_can_draw_them_all():
    assert set(HABITS) <= set(nhc_render.prop_names())
    root = Path(__file__).resolve().parents[2]
    script = (root / "nhc/web/static/js/map.js").read_text("utf-8")
    assert "thingDrawer()" in script
    drawer = (root / "nhc/web/static/js/floor_ir_renderer.js").read_text()
    assert "render_prop_to_canvas(" in drawer


# ── the hour, and the company they keep ──────────────────────

def test_the_herd_lies_down_at_night():
    from nhc.hexcrawl.model import TimeOfDay

    def steps(hour):
        set_seed(5)
        world, level = World(), _field()
        world.time_of_day = hour
        hero, moved = _hero(world, 2, 2), 0
        goats = [_beast(world, "goat", 8 + 2 * i, 8) for i in range(4)]
        for _ in range(100):
            before = [_at(world, g) for g in goats]
            fauna.stir(world, level, hero)
            moved += sum(a != _at(world, g) for a, g in zip(before, goats))
        return moved
    assert steps(TimeOfDay.NIGHT) * 2 < steps(TimeOfDay.MIDDAY)


def test_a_hedgehog_is_as_lively_at_night():
    from nhc.hexcrawl.model import TimeOfDay

    def steps(hour):
        set_seed(5)
        world, level = World(), _field()
        world.time_of_day = hour
        hero, moved = _hero(world, 2, 2), 0
        spiky = _beast(world, "hedgehog", 12, 8)
        for _ in range(200):
            before = _at(world, spiky)
            fauna.stir(world, level, hero)
            moved += before != _at(world, spiky)
        return moved
    assert steps(TimeOfDay.NIGHT) == steps(TimeOfDay.MIDDAY) > 10


def test_an_owl_warns_and_a_bat_never_rests():
    world, level = World(), _field()
    hero = _hero(world, 10, 10)
    owl, bat = _beast(world, "owl", 14, 11), _beast(
        world, "pipistrelle", 12, 5)
    _monster(world, 21, 11)
    level.tile_at(21, 11).visible = False
    moved = 0
    said = []
    for _ in range(20):
        before = _at(world, bat)
        said += _run(world, level, hero, 1)
        moved += before != _at(world, bat)
        assert chebyshev(12, 5, *_at(world, bat)) <= 5
    assert sum("òliba" in s for s in said) == 1
    assert moved > 14 and _at(world, owl) == (14, 11)


def test_the_cock_crows_once_in_the_morning():
    from nhc.hexcrawl.model import TimeOfDay
    world, level = World(), _field()
    hero = _hero(world, 2, 2)
    _beast(world, "rooster", 10, 10)
    said = []
    for hour in (TimeOfDay.MORNING, TimeOfDay.NIGHT, TimeOfDay.MORNING):
        world.time_of_day = hour
        said.append(sum("canta" in line
                        for line in _run(world, level, hero, 80)))
    assert said == [1, 0, 1]


def test_a_cow_drinks_at_the_trough():
    world, level = World(), _field()
    level.decor = [Decor("trough", 12, 10)]
    hero = _hero(world, 2, 2)
    _beast(world, "cow", 10, 10)
    said = _run(world, level, hero, 300)
    assert sum("beu" in line for line in said) == 1


def test_a_cat_catches_a_mouse_and_a_mouse_finds_a_hole():
    world, level = World(), _field()
    hero = _hero(world, 2, 2)
    _beast(world, "cat", 12, 10)
    mouse = _beast(world, "mouse", 13, 10)
    _run(world, level, hero, 1)
    assert not world.has_component(mouse, "Beast")
    world, level = World(), _field()
    level.tile_at(11, 9).terrain = Terrain.WALL
    hero = _hero(world, 10, 11)
    mouse = _beast(world, "mouse", 10, 10)
    said = _run(world, level, hero, 1)
    assert not world.has_component(mouse, "Beast") and len(said) == 1


def test_fish_stay_in_the_water():
    world, level = World(), _field()
    pool = {(x, y) for x in range(8, 12) for y in range(8, 12)}
    for s in pool:
        level.tile_at(*s).terrain = Terrain.WATER
    hero = _hero(world, 7, 7)
    fish = _beast(world, "fish-shoal", 9, 9)
    for _ in range(80):
        fauna.stir(world, level, hero)
        assert _at(world, fish) in pool


def test_one_that_was_fed_follows_to_another_level():
    world, level = World(), _field()
    hero = _hero(world, 10, 10)
    dog = _beast(world, "dog", 5, 5)
    other = _beast(world, "dog", 6, 6)
    world.get_component(dog, "Beast").fed = True
    inside = _field(12)
    inside.id = "house"
    pos = world.get_component(hero, "Position")
    pos.x, pos.y, pos.level_id = 6, 6, "house"
    fauna.stir(world, inside, hero)
    assert world.get_component(dog, "Position").level_id == "house"
    assert chebyshev(*_at(world, dog), 6, 6) <= 2
    assert world.get_component(other, "Position").level_id == "field"


def test_the_game_keeps_the_fed_and_leaves_the_rest():
    from nhc.core.game import Game
    game = Game.__new__(Game)
    game.world = World()
    game.player_id = _hero(game.world, 1, 1)
    dog, cat = (_beast(game.world, t, 3, 3) for t in ("dog", "cat"))
    game.world.get_component(dog, "Beast").fed = True
    keep = game._party_keep_ids()
    assert dog in keep and cat not in keep


def test_pigeons_gather_on_the_square_of_a_town():
    import random
    site = assemble_site("town", "t1", random.Random(4), size_class="town")
    assert sum(d.thing == "pigeon" for d in site.surface.decor) >= 3


# ── hunting, and throwing them food ──────────────────────────

def _armed(world, hero, *items):
    from nhc.entities.components import Equipment, Inventory
    slots = [world.create_entity(EntityRegistry.get_item(i)) for i in items]
    world.add_component(hero, "Inventory", Inventory(slots=list(slots)))
    world.add_component(hero, "Equipment", Equipment(weapon=slots[0]))
    return slots


def _throw(world, level, hero, item, target):
    from nhc.core.actions import ThrowAction
    action = ThrowAction(hero, item, target)
    assert asyncio.run(action.validate(world, level))
    return asyncio.run(action.execute(world, level))


def _lying(world, item):
    return [e for e, r, _ in world.query("RegistryId", "Position")
            if r.item_id == item]


@pytest.mark.parametrize("roll", (20, 2))
def test_a_stag_is_hunted_with_a_bow(monkeypatch, roll):
    from nhc.core.actions import _ranged
    monkeypatch.setattr(_ranged, "d20", lambda: roll)
    world, level = World(), _field()
    hero = _hero(world, 4, 10)
    bow, _ = _armed(world, hero, "bow", "arrows")
    stag, doe = _beast(world, "stag", 14, 10), _beast(world, "doe", 16, 10)
    _throw(world, level, hero, bow, stag)
    assert world.has_component(stag, "Beast") is (roll == 2)
    assert len(_lying(world, "game_meat")) == (3 if roll == 20 else 0)
    assert len(_lying(world, "hide")) == (roll == 20)
    assert world.get_component(doe, "Beast").fright
    before = _at(world, doe)
    fauna.stir(world, level, hero)
    assert _at(world, doe)[0] > before[0]


def test_only_what_is_hunted_can_be_shot_at():
    from nhc.core.actions._beasts import in_sight
    world, level = World(), _field()
    hero = _hero(world, 4, 10)
    bow, bread, potion = _armed(world, hero, "bow", "bread", "potion_frost")
    boar, sheep = _beast(world, "boar", 9, 10), _beast(world, "sheep", 9, 12)
    assert [e for e, _ in in_sight(world, level, bow)] == [boar]
    assert {e for e, _ in in_sight(world, level, bread)} == {boar, sheep}
    assert in_sight(world, level, potion) == []
    level.tile_at(9, 10).visible = False
    assert in_sight(world, level, bow) == []


def test_food_thrown_to_a_dog_is_eaten():
    world, level = World(), _field()
    hero = _hero(world, 8, 10)
    meat, = _armed(world, hero, "dried_meat")
    dog = _beast(world, "dog", 12, 10)
    _throw(world, level, hero, meat, dog)
    fauna.stir(world, level, hero)
    assert not _lying(world, "dried_meat")
    assert world.get_component(dog, "Beast").fed


def test_one_is_asked_which_animal_to_throw_at():
    from types import SimpleNamespace

    from nhc.core.game_input import _aim
    world, level = World(), _field()
    hero = _hero(world, 4, 10)
    bow, = _armed(world, hero, "bow")
    stag = _beast(world, "stag", 9, 10)
    foe = _monster(world, 9, 14)
    asked = []
    renderer = SimpleNamespace(
        show_selection_menu=lambda title, items: asked.append(items),
        show_target_menu=lambda *a, **k: asked.append("creatures"))
    game = SimpleNamespace(world=world, level=level, player_id=hero,
                           renderer=renderer)
    _aim(game, bow)
    world.destroy_entity(stag)
    _aim(game, bow)
    assert [i for i, _ in asked[0]] == [foe, stag]
    assert asked[1] == "creatures"


def test_beasts_are_not_laid_out_under_the_trees():
    import random
    for seed in range(10):
        surface = assemble_wild(f"u{seed}", random.Random(seed),
                                biome=Biome.FOREST).surface
        for d in surface.decor:
            if d.thing in ("stag", "doe", "boar", "fox"):
                assert not any(
                    (t := surface.tile_at(d.x + i, d.y + j)) is not None
                    and t.feature == "tree"
                    for i in (-1, 0, 1) for j in (-1, 0, 1))
