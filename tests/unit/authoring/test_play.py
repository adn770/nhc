"""An authored place, played: the game walks what the file describes."""

from __future__ import annotations

import pickle

import pytest

from nhc.core.actions._teleport import (
    maybe_teleport_player, pad_to_another_level,
)
from nhc.core.autosave import _build_payload, _restore_payload
from nhc.core.events import LevelEntered
from nhc.core.game import Game
from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.model import Level
from nhc.entities.registry import EntityRegistry
from nhc.i18n import init as i18n_init
from nhc.web.app import create_app
from nhc.web.config import WebConfig

PLACE = """
place: torre
levels:
  dalt:
    plan: |
      .......     .....
      .<.1...+###+..2..
      .....>.     ..>..
    rooms:
      1: {name: El celler, read: Fa olor de vi.}
      2: {name: El rebost}
  baix:
    plan: |
      .....     .....
      .<.3.+###+..4<.
      .....     .....
    rooms:
      3:
        name: La cripta
        creatures: [{is: esquelet, count: 2, state: asleep}]
        treasure: [{silver: 120}]
"""


class _Client:
    """Accepts any call; keeps what it is told."""

    game_mode = "classic"
    lang = "ca"
    edge_doors = True

    def __init__(self):
        self.said: list[str] = []
        self.messages: list[str] = []

    def add_message(self, text, *a, **kw):
        self.said.append(text)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a, **kw: None


@pytest.fixture
def game(tmp_path):
    i18n_init("ca")
    EntityRegistry.discover_all()
    path = tmp_path / "torre.yaml"
    path.write_text(PLACE, encoding="utf-8")
    g = Game(client=_Client(), backend=None, style="classic",
             save_dir=tmp_path, seed=5)
    g.initialize(place_path=path)
    yield g
    i18n_init("en")


def _player(game) -> tuple[int, int]:
    pos = game.world.get_component(game.player_id, "Position")
    return pos.x, pos.y


def _stand(game, at: tuple[int, int]) -> None:
    pos = game.world.get_component(game.player_id, "Position")
    pos.x, pos.y = at


def _stairs(level: Level, feature: str) -> list[tuple[int, int]]:
    return [(x, y) for x, y, t in level.iter_world()
            if t.feature == feature]


def _creatures(game) -> list[int]:
    return [eid for eid, _, _ in game.world.query("AI", "Position")]


def test_the_game_starts_at_the_stairs_up(game):
    assert game.level.id == "torre.dalt"
    assert _player(game) == _stairs(game.level, "stairs_up")[0]


def test_stairs_lead_where_the_author_put_them(game):
    """Two stairs down, two up: each meets its own."""
    for i in (0, 1):
        top = _stairs(game.level, "stairs_down")[i]
        _stand(game, top)
        game._on_level_entered(LevelEntered(depth=2))
        assert game.level.id == "torre.baix"
        bottom = _player(game)
        assert bottom == _stairs(game.level, "stairs_up")[i]
        game._on_level_entered(LevelEntered(depth=1))
        assert game.level.id == "torre.dalt" and _player(game) == top


def test_a_floor_is_peopled_once(game):
    _stand(game, _stairs(game.level, "stairs_down")[0])
    game._on_level_entered(LevelEntered(depth=2))
    sleepers = _creatures(game)
    assert len(sleepers) == 2
    for eid in sleepers:
        status = game.world.get_component(eid, "StatusEffect")
        assert status.sleeping > 100
    game.world.destroy_entity(sleepers[0])
    game._on_level_entered(LevelEntered(depth=1))
    game._on_level_entered(LevelEntered(depth=2))
    assert _creatures(game) == sleepers[1:], "the dead stay dead"


def test_silver_is_worth_a_tenth_of_gold(game):
    level = game._floor_cache[2][0]
    coins = [e for e in level.entities if e.entity_id == "gold"]
    assert [c.extra["gold_dice"] for c in coins] == ["12d1"]


def test_rooms_introduce_themselves_once(game):
    said = game.renderer.said
    game._apply_turn_ticks()
    assert said[-2:] == ["— El celler —", "Fa olor de vi."]
    count = len(said)
    game._apply_turn_ticks()
    assert len(said) == count
    _stand(game, game.level.rooms[1].rect.center)
    game._apply_turn_ticks()
    assert said[-1] == "— El rebost —"


def test_floors_not_yet_seen_survive_a_save(game, tmp_path):
    payload = _build_payload(game)
    other = Game(client=_Client(), backend=None, style="classic",
                 save_dir=tmp_path / "b", seed=5)
    _restore_payload(other, payload)
    _stand(other, _stairs(other.level, "stairs_down")[0])
    other._on_level_entered(LevelEntered(depth=2))
    assert other.level.id == "torre.baix" and len(_creatures(other)) == 2


def test_authored_floors_are_not_prefetched_over(game):
    _stand(game, _stairs(game.level, "stairs_down")[0])
    game._apply_turn_ticks()
    assert game._prefetch_thread is None and game._prefetch_depth is None


def test_the_web_server_plays_a_place(tmp_path):
    path = tmp_path / "torre.yaml"
    path.write_text(PLACE, encoding="utf-8")
    app = create_app(WebConfig(
        max_sessions=2, data_dir=tmp_path / "data", place=path))
    app.config["TESTING"] = True
    with app.test_client() as client:
        made = client.post("/api/game/new", json={"world": "hexcrawl"})
        assert made.status_code == 201
        sid = made.get_json()["session_id"]
        game = app.config["SESSIONS"].get(sid).game
        assert game.level.id == "torre.dalt"
        floor = client.get(
            f"/api/game/{sid}/floor/{game.renderer.floor_svg_id}.nir")
        assert floor.status_code == 200 and len(floor.data) > 1000


TOWER = """
place: torre
start: baixa
levels:
  alta:
    footprint: circle 9
    stairs: {">": at west wall}
    rooms: {1: {name: El terrat}}
  turo: {outdoors: grass, plan: "==1=="}
  baixa:
    footprint: rect 15x11
    interior: tavern
    entrance: south
    stairs: {"<": in corner nw, ">": in corner ne}
  celler:
    plan: |
      ......
      ..1.<.
      ......
"""


def test_a_tower_is_walked_up_and_down(tmp_path):
    i18n_init("ca")
    EntityRegistry.discover_all()
    path = tmp_path / "torre.yaml"
    path.write_text(TOWER, encoding="utf-8")
    game = Game(client=_Client(), backend=None, style="classic",
                save_dir=tmp_path, seed=5)
    game.initialize(place_path=path)
    assert game.level.id == "torre.baixa" and game.level.depth == 2
    assert game.level.interior_edges

    _stand(game, _stairs(game.level, "stairs_up")[0])
    game._on_level_entered(LevelEntered(depth=1))
    assert game.level.id == "torre.alta"
    assert _player(game) == _stairs(game.level, "stairs_down")[0]
    game._on_level_entered(LevelEntered(depth=2))
    _stand(game, _stairs(game.level, "stairs_down")[0])
    game._on_level_entered(LevelEntered(depth=3))
    assert game.level.id == "torre.celler"
    i18n_init("en")


def test_a_tower_starts_at_its_door(tmp_path):
    path = tmp_path / "torre.yaml"
    path.write_text(TOWER, encoding="utf-8")
    game = Game(client=_Client(), backend=None, style="classic",
                save_dir=tmp_path, seed=5)
    game.initialize(place_path=path)
    door = next((x, y) for x, y, t in game.level.iter_world()
                if t.feature == "door_closed" and t.door_side == "south"
                and y == 3 + 11 - 1)
    x, y = _player(game)
    assert abs(x - door[0]) + abs(y - door[1]) == 1, "just inside"


def test_playing_a_place_leaves_other_saves_alone(tmp_path, monkeypatch):
    """A place has a save of its own: it neither resumes nor overwrites
    the game that was there."""
    from nhc.core import autosave

    home = tmp_path / "home"
    monkeypatch.setattr(autosave, "_DEFAULT_DIR", home)
    monkeypatch.setattr(autosave, "_DEFAULT_PATH", home / "autosave.nhc")
    home.mkdir()
    (home / "autosave.nhc").write_bytes(b"another game")
    path = tmp_path / "torre.yaml"
    path.write_text(PLACE, encoding="utf-8")
    app = create_app(WebConfig(max_sessions=2, place=path))
    app.config["TESTING"] = True
    with app.test_client() as client:
        sid = client.post("/api/game/new", json={}).get_json()["session_id"]
        game = app.config["SESSIONS"].get(sid).game
    assert game.level.id == "torre.dalt"
    assert game.save_dir == home / "places" / "torre"
    autosave.autosave(game, game.save_dir)
    assert (home / "autosave.nhc").read_bytes() == b"another game"


DECK = """
place: nau
deck: {hull: ellipse 30x18 at 16:10}
stairs: {"<": lift on 16:10}
rooms:
  1: {name: El cor, shape: circle 8 at 16:10, things: [{thing: teleporter on 14:10, tag: A}]}
  2: {name: La banya, shape: circle 5 at 5:10, things: [{thing: teleporter on 5:10, tag: A}]}
  3: {name: La cua, shape: ring 16 8 at 16:10 from 45 to 135}
ways: [1-3 iris]
"""


@pytest.fixture
def ship(tmp_path):
    i18n_init("ca")
    EntityRegistry.discover_all()
    path = tmp_path / "nau.yaml"
    path.write_text(DECK, encoding="utf-8")
    g = Game(client=_Client(), backend=None, style="classic",
             save_dir=tmp_path, seed=5)
    g.initialize(place_path=path)
    yield g
    i18n_init("en")


def test_teleporters_of_a_deck_take_who_steps_on_them(ship):
    here, there = next(iter(ship.level.teleporter_pairs.items()))
    _stand(ship, here)
    assert maybe_teleport_player(ship.world, ship.level, ship.player_id)
    assert _player(ship) == there


def test_the_walls_of_a_deck_stop_people_and_its_doors_let_them_by(ship):
    level = ship.level
    one, _, three = level.rooms
    edges = [(a, (a[0] + dx, a[1] + dy))
             for a in one.floor_tiles()
             for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
             if (a[0] + dx, a[1] + dy) in three.floor_tiles()]
    assert len(edges) > 3
    assert all(edge_blocks_movement(level, a, b) for a, b in edges)
    doors = [(x, y) for x, y, t in level.iter_world()
             if t.feature == "door_closed"]
    assert len(doors) == 1


def test_a_deck_survives_a_save(ship, tmp_path):
    payload = pickle.loads(pickle.dumps(_build_payload(ship)))
    other = Game(client=_Client(), backend=None, style="classic",
                 save_dir=tmp_path / "b", seed=5)
    _restore_payload(other, payload)
    kept = other.level
    assert kept.hull.polygon.equals(ship.level.hull.polygon)
    assert [c for r in kept.rooms for c in r.shape.cuts] == [
        c for r in ship.level.rooms for c in r.shape.cuts]


def test_a_pad_can_lead_to_another_level(tmp_path):
    i18n_init("ca")
    EntityRegistry.discover_all()
    path = tmp_path / "nau.yaml"
    path.write_text("""
place: nau
levels:
  dalt:
    deck: {hull: circle 14 at 9:9}
    stairs: {"<": hatch on 12:9}
    rooms: {1: {shape: circle 12 at 9:9, things: [{thing: teleporter on 6:9, tag: A}]}}
  baix:
    deck: {hull: circle 14 at 9:9}
    rooms: {2: {shape: circle 12 at 9:9, things: [{thing: teleporter on 10:12, tag: A}]}}
""", encoding="utf-8")
    g = Game(client=_Client(), backend=None, style="classic",
             save_dir=tmp_path, seed=5)
    g.initialize(place_path=path)
    ((pad, depth),) = g.level.teleporter_depths.items()
    there = g.level.stair_targets[pad]
    assert pad_to_another_level(g.world, g.level, g.player_id) is None
    _stand(g, pad)
    assert pad_to_another_level(g.world, g.level, g.player_id) == depth
    g._on_level_entered(LevelEntered(depth=depth))
    assert g.level.id == "nau.baix" and _player(g) == there
    i18n_init("en")

