"""Special rooms: free walls in the middle of an ordinary dungeon."""

from __future__ import annotations

import math
import pickle
import random
from collections import deque

import pytest
from shapely.geometry import Point

from nhc.dungeon.bridges import BRIDGES
from nhc.dungeon.edges import edge_blocks_movement
from nhc.dungeon.generator import GenerationParams
from nhc.dungeon.generators._special import Laid, lay
from nhc.dungeon.inlays import parse_inlay, parse_runs
from nhc.dungeon.model import SurfaceType, Terrain, VectorShape
from nhc.dungeon.pipeline import generate_level
from nhc.dungeon.placing import parse_phrase
from nhc.dungeon.special_rooms import SPECIAL_ROOMS, kinds_for
from nhc.i18n import init, t
from nhc.rendering.surfaces import FLOORS

SIDES = ((0, -1), (1, 0), (0, 1), (-1, 0))


def floor(seed: int, depth: int = 3, width: int = 80, theme="dungeon",
          share: float = 1.0):
    return generate_level(GenerationParams(
        width=width, height=40, depth=depth, seed=seed, theme=theme,
        shape_variety=0.4, special_rooms=share))


def specials(level):
    return [r for r in level.rooms if "special" in r.tags]


def reached(level, start):
    """Squares one can walk to, going through any door."""
    seen, todo = {start}, deque([start])
    while todo:
        x, y = todo.popleft()
        for dx, dy in SIDES:
            at = (x + dx, y + dy)
            tile = level.tile_at(*at)
            if at in seen or tile is None or not (
                    tile.walkable or tile.feature == "door_secret"):
                continue
            if edge_blocks_movement(level, (x, y), at) and not any(
                    "door" in (level.tile_at(*s).feature or "")
                    for s in ((x, y), at)):
                continue
            seen.add(at)
            todo.append(at)
    return seen


# ── Each of them ───────────────────────────────────────────────


@pytest.mark.parametrize("kind", SPECIAL_ROOMS)
def test_it_can_be_drawn_in_every_way(kind):
    for seed in range(12):
        rng = random.Random(seed)
        laid = lay(kind, SPECIAL_ROOMS[kind].make(rng, 1 + seed), rng)
        assert isinstance(laid, Laid)
        w, h = laid.size
        assert laid.squares and all(
            0 <= x < w and 0 <= y < h for x, y in laid.squares)
        x0, y0, x1, y1 = laid.polygon.bounds
        assert min(x0, y0) > -0.3 and x1 < w + 0.3 and y1 < h + 0.3
        # All in one piece
        start = next(iter(laid.squares))
        seen, todo = {start}, [start]
        while todo:
            x, y = todo.pop()
            for dx, dy in SIDES:
                at = (x + dx, y + dy)
                if at in laid.squares and at not in seen:
                    seen.add(at)
                    todo.append(at)
        assert seen == laid.squares


@pytest.mark.parametrize("kind", SPECIAL_ROOMS)
def test_what_it_asks_for_exists(kind):
    for seed in range(6):
        room = SPECIAL_ROOMS[kind].make(random.Random(seed), 6)
        for floor_, shapes in room.inlays:
            assert parse_inlay(floor_, shapes).floor != room.floor
        for words in room.runs:
            assert parse_runs(words)
        for part in (room, *room.chambers):
            assert part.floor in FLOORS
            for words in part.things:
                parse_phrase(words)


@pytest.mark.parametrize("lang", ["en", "ca", "es"])
def test_all_have_a_name_and_a_sight(lang):
    init(lang)
    try:
        for kind in SPECIAL_ROOMS:
            for key in (f"special_room.{kind}.name",
                        f"special_room.{kind}.text"):
                assert t(key) != key
    finally:
        init("en")


# ── On a floor ─────────────────────────────────────────────────


@pytest.mark.parametrize("width", [40, 80, 120])
def test_floors_have_them_and_everything_can_be_reached(width):
    found = 0
    for seed in range(14):
        level = floor(seed, depth=1 + seed % 6, width=width,
                      theme=("dungeon", "crypt", "castle")[seed % 3])
        found += bool(specials(level))
        stairs = next((x, y) for x, y, tile in level.iter_world()
                      if tile.feature == "stairs_up")
        seen = reached(level, stairs)
        for room in level.rooms:
            if "vault" in room.tags:
                continue
            lost = {s for s in room.floor_tiles()
                    if level.tile_at(*s).walkable} - seen
            assert not lost, (seed, room.id, room.tags, lost)
    assert found >= 10


def test_none_unless_asked():
    assert not specials(floor(3, share=0.0))


def test_the_stairs_are_somewhere_else():
    for seed in range(12):
        for room in specials(floor(seed)):
            assert not {"entry", "exit"} & set(room.tags)


def test_every_opening_is_on_the_line_of_the_wall():
    checked = 0
    for seed in range(10):
        level = floor(seed)
        within = {s for r in specials(level) for s in r.floor_tiles()}
        for room in specials(level):
            assert isinstance(room.shape, VectorShape)
            for x, y in room.floor_tiles():
                for dx, dy in SIDES:
                    at = (x + dx, y + dy)
                    tile = level.tile_at(*at)
                    if at in within or not (
                            "door" in (tile.feature or "")
                            or tile.surface_type is SurfaceType.CORRIDOR):
                        continue
                    middle = Point(x + 0.5 + dx / 2, y + 0.5 + dy / 2)
                    assert room.shape.polygon.exterior.distance(
                        middle) < 0.02
                    checked += 1
    assert checked > 20


def test_a_thin_wall_stops_whoever_would_walk_through_it():
    for seed in range(40):
        level = floor(seed)
        for room in specials(level):
            if "spiral" in room.tags or "fighting-pit" in room.tags:
                squares = room.floor_tiles()
                line = room.shape.polygon
                for x, y in squares:
                    for dx, dy in ((1, 0), (0, 1)):
                        if (x + dx, y + dy) not in squares:
                            continue
                        edge = Point(x + 0.5 + dx / 2, y + 0.5 + dy / 2)
                        if not line.buffer(0.05).contains(edge):
                            assert edge_blocks_movement(
                                level, (x, y), (x + dx, y + dy))
                return
    pytest.fail("no floor had one")


def test_a_chamber_is_a_room_with_a_door_of_its_own():
    for seed in range(60):
        level = floor(seed)
        for room in level.rooms:
            if "chamber" not in room.tags:
                continue
            doors = [s for s in room.floor_tiles()
                     if "door" in (level.tile_at(*s).feature or "")]
            assert len(doors) == 1
            assert level.tile_at(*doors[0]).door_side
            assert any((e.x, e.y) in room.floor_tiles()
                       for e in level.entities if e.entity_type != "creature")
            return
    pytest.fail("no floor had one")


def test_chasms_are_crossed_by_a_bridge():
    for seed in range(80):
        level = floor(seed)
        for room in specials(level):
            if "chasm-hall" in room.tags:
                tiles = {s: level.tile_at(*s).terrain
                         for s in room.floor_tiles()}
                assert Terrain.CHASM in tiles.values()
                (pool,) = [p for p in level.pools if p.kind == "chasm"
                           and p.polygon.intersects(room.shape.polygon)]
                over = [s for s, terrain in tiles.items()
                        if terrain is Terrain.FLOOR and pool.polygon.contains(
                            Point(s[0] + 0.5, s[1] + 0.5))]
                assert over
                assert any(d.thing in (*BRIDGES, "plank")
                           and (d.x, d.y) in tiles for d in level.decor)
                return
    pytest.fail("no floor had one")


def test_nobody_stands_on_the_furniture_or_in_the_wall():
    from nhc.dungeon.placing import covered
    from nhc.rendering.things import THINGS

    for seed in range(12):
        level = floor(seed)
        for room in specials(level):
            own = room.floor_tiles()
            solid = {s for d in level.decor if THINGS[d.thing].solid
                     for s in covered(d)}
            for e in level.entities:
                if (e.x, e.y) in own:
                    assert (e.x, e.y) not in solid
                    assert level.tile_at(e.x, e.y).walkable


def test_a_seed_gives_the_same_floor_and_it_can_be_kept():
    a, b = floor(7), floor(7)
    assert [r.tags for r in a.rooms] == [r.tags for r in b.rooms]
    assert a.decor == b.decor and a.interior_edges == b.interior_edges
    kept = pickle.loads(pickle.dumps(a))
    assert [p.kind for p in kept.pools] == [p.kind for p in a.pools]


def test_kinds_go_by_theme_and_depth():
    assert "fallen-pod" not in kinds_for("dungeon", 1)
    assert "fallen-pod" in kinds_for("dungeon", 3)
    assert "gear-hall" not in kinds_for("crypt", 4)


def test_two_of_a_floor_are_not_alike():
    for seed in range(20):
        kinds = [r.tags[1] for r in specials(floor(seed, width=120))]
        assert len(kinds) == len(set(kinds))
        if len(kinds) > 1:
            break
    else:
        pytest.fail("never two")


def one(kind, monkeypatch, depth=6):
    from nhc.dungeon.generators import _special

    monkeypatch.setattr(_special, "kinds_for", lambda *_: {kind: 1.0})
    for seed in range(40):
        level = floor(seed, depth=depth, width=120)
        if any(kind in r.tags for r in level.rooms):
            yield level


def test_somebody_may_be_held_in_the_cells(monkeypatch):
    held = 0
    for level in one("round-cells", monkeypatch):
        cells = [r for r in level.rooms if "chamber" in r.tags]
        assert len(cells) == 4
        for cell in cells:
            door, = [level.tile_at(*s) for s in cell.floor_tiles()
                     if level.tile_at(*s).feature]
            assert door.feature == "door_locked"
            held += any(e.entity_id == "adventurer"
                        and (e.x, e.y) in cell.floor_tiles()
                        for e in level.entities)
    assert held >= 5


def test_a_ship_has_all_its_parts_each_with_its_own_hatch(monkeypatch):
    seen = 0
    for level in one("buried-ship", monkeypatch):
        parts = [r for r in level.rooms if "chamber" in r.tags]
        assert len(parts) == 3
        for part in parts:
            assert part.walls == "bulkhead" and len(part.floor_tiles()) > 9
            assert sum(bool(level.tile_at(*s).feature)
                       for s in part.floor_tiles()) == 1
        seen += 1
    assert seen


@pytest.mark.parametrize("kind, chests", [
    ("well-of-greed", 1), ("burning-islands", 3)])
def test_a_chest_in_a_hole_is_within_a_planks_reach(
        monkeypatch, kind, chests):
    from nhc.core.actions._brink import gap

    seen = 0
    for level in one(kind, monkeypatch):
        room = next(r for r in level.rooms if kind in r.tags)
        own = room.floor_tiles()
        on_rocks = [d for d in level.decor if d.thing == "chest"
                    and (d.x, d.y) in own and d.holds]
        assert len(on_rocks) >= chests - 1
        for chest in on_rocks:
            assert not level.tile_at(chest.x, chest.y).walkable
            assert any(
                gap(level, start, (-dx, -dy)) for dx, dy in SIDES
                for n in (2, 3)
                if (start := (chest.x + dx * n, chest.y + dy * n)) in own
                and level.tile_at(*start).walkable), (level.id, chest)
        assert any(d.thing == "plank" and (d.x, d.y) in own
                   for d in level.decor)
        seen += len(on_rocks) == chests
        if seen == 6:
            break
    assert seen


# ── Drawn ──────────────────────────────────────────────────────


def test_a_pool_is_drawn_with_its_own_shore():
    from nhc.rendering.ir._fb.FloorIR import FloorIR, FloorIRT
    from nhc.rendering.ir_emitter import build_floor_ir

    for seed in range(80):
        level = floor(seed)
        if not level.pools:
            continue
        ir = FloorIRT.InitFromObj(
            FloorIR.GetRootAs(bytes(build_floor_ir(level, seed=1)), 0))
        kinds = {p.kind for p in level.pools}
        for kind in kinds:
            shores = [r for r in ir.regions
                      if (r.id.decode() if isinstance(r.id, bytes) else r.id
                          ).startswith(f"{kind}.")]
            assert any(len(r.outline.vertices) > 20 for r in shores)
        return
    pytest.fail("no pools")


def test_the_door_of_a_chamber_is_on_its_floor_and_not_in_a_passage():
    from nhc.rendering._floor_layers import _collect_corridor_tiles

    for seed in range(60):
        level = floor(seed)
        doors = {s for r in level.rooms if "chamber" in r.tags
                 for s in r.floor_tiles() if level.tile_at(*s).feature}
        if doors:
            assert not doors & _collect_corridor_tiles(level, set())
            return
    pytest.fail("no floor had one")


def test_the_room_says_its_name():
    level = next(lv for lv in map(floor, range(20)) if specials(lv))
    room = specials(level)[0]
    assert room.called == f"special_room.{room.tags[1]}"
    assert math.isfinite(room.shape.polygon.area)


# ── In the browser ─────────────────────────────────────────────


def test_the_browser_uncovers_pools_and_the_curve_of_the_wall():
    from nhc.rendering.web_client import WebClient

    client = WebClient()
    pools = curves = 0
    for seed in range(25):
        level = floor(seed)
        for _, _, tile in level.iter_world():
            tile.visible = tile.explored = False
        for room in specials(level):
            for s in room.floor_tiles():
                level.tile_at(*s).visible = True
            shown = {(x, y) for x, y, _ in client._gather_walk(level)}
            for x, y in room.floor_tiles():
                assert (x, y) in shown
                pools += level.tile_at(x, y).terrain in (
                    Terrain.CHASM, Terrain.LAVA)
            # Wherever the floor is drawn, it can be seen.
            for x, y in shown - room.floor_tiles():
                assert level.tile_at(x, y).terrain in (
                    Terrain.WALL, Terrain.VOID)
                curves += 1
            for s in room.floor_tiles():
                level.tile_at(*s).visible = False
        assert not client._gather_walk(level), "and nothing else"
    assert pools and curves


# ── In caves ───────────────────────────────────────────────────


@pytest.mark.parametrize("size", [(40, 25), (60, 30), (80, 40)])
def test_caves_have_them_and_everything_can_be_reached(size):
    found = 0
    for seed in range(16):
        level = generate_level(GenerationParams(
            width=size[0], height=size[1], depth=1 + seed % 11, seed=seed,
            theme="cave", special_rooms=1.0))
        found += bool(specials(level))
        stairs = [(x, y) for x, y, tile in level.iter_world()
                  if (tile.feature or "").startswith("stairs")]
        seen = reached(level, stairs[0])
        assert set(stairs) <= seen
        for room in level.rooms:
            assert room.floor_tiles()
            assert isinstance(room.shape, VectorShape) == (
                "special" in room.tags), "all are done, and nothing else"
            lost = {s for s in room.floor_tiles()
                    if level.tile_at(*s).walkable} - seen
            assert not lost, (seed, room.id, room.tags, lost)
        for room in specials(level):
            assert not room.floor_tiles() & set(stairs)
    assert found >= 8


def test_a_cave_without_them_is_as_it_was():
    level = generate_level(GenerationParams(
        width=60, height=30, depth=9, seed=2, theme="cave"))
    assert not specials(level) and not level.pools


def _seen_from_outside(monkeypatch, kind, client):
    """A room with a chamber, all its own squares in sight."""
    level = next(one(kind, monkeypatch))
    room = next(r for r in level.rooms if kind in r.tags)
    for _, _, tile in level.iter_world():
        tile.visible = tile.explored = False
    for s in room.floor_tiles():
        tile = level.tile_at(*s)
        tile.visible = tile.explored = True
    cells = [r for r in level.rooms if r.id.startswith(f"{room.id}.")]
    return level, room, cells


def test_the_browser_is_told_of_the_door_of_a_chamber_from_outside(
        monkeypatch):
    from nhc.rendering.web_client import WebClient

    client = WebClient()
    level, room, cells = _seen_from_outside(
        monkeypatch, "round-cells", client)
    inside = {s for c in cells for s in c.floor_tiles()}
    told = [d for d in client._gather_doors(level)
            if (d["x"], d["y"]) in inside]
    assert len(told) == 4
    for door in told:
        x1, y1, x2, y2 = door["line"]
        assert abs(math.hypot(x2 - x1, y2 - y1) - 1) < 0.2
        assert abs(x2 - x1) > 0.3 and abs(y2 - y1) > 0.3, "it is slanted"
    # A secret one is not given away.
    level, room, cells = _seen_from_outside(
        monkeypatch, "sealed-tomb", client)
    inside = {s for c in cells for s in c.floor_tiles()}
    assert not [d for d in client._gather_doors(level)
                if (d["x"], d["y"]) in inside]


def test_the_browser_uncovers_the_wall_round_a_chamber_but_not_its_floor(
        monkeypatch):
    from shapely.geometry import Polygon

    from nhc.rendering.web_client import WebClient

    level, room, cells = _seen_from_outside(
        monkeypatch, "sealed-tomb", WebClient())
    client = WebClient()
    clips = client._gather_clips(level)
    vault = cells[0].shape.polygon
    assert clips
    for x, y, rings in clips:
        for ring in rings:
            piece = Polygon(ring)
            assert piece.intersection(vault.buffer(-0.12)).area < 1e-3
            assert piece.within(Point(x + 0.5, y + 0.5).buffer(0.8))
    assert not client._gather_clips(level), "each is told once"


def test_inlays_and_lines_turn_with_their_room(monkeypatch):
    """The board of the game stays on its floor, whichever way it lies."""
    from nhc.dungeon.generators import _special

    monkeypatch.setattr(_special, "kinds_for", lambda *_: {"game-board": 1.0})
    found = 0
    for seed in range(12):
        level = floor(seed, width=120)
        for room in specials(level):
            (board,) = [i for i in level.inlays
                        if i.floor in ("black-glass", "opus-reticulatum")
                        and room.shape.polygon.intersects(i.polygon)]
            assert room.shape.polygon.buffer(0.01).covers(board.polygon)
            assert board.polygon.area == pytest.approx(32, abs=0.1)
            found += 1
            edges = [Point(p) for run in level.runs for p in run.points]
            assert any(room.shape.polygon.contains(p) for p in edges)
    assert found


def test_no_special_room_goes_by_the_name_of_an_ordinary_one():
    """Or it would be furnished as one too."""
    from nhc.dungeon import furnish, room_types

    ordinary = {*room_types.SPECIAL_TYPES, *room_types.GENERAL_TYPES,
                *furnish.FURNISHINGS}
    assert {"laboratory", "shrine"} <= ordinary
    assert not ordinary & set(SPECIAL_ROOMS)
