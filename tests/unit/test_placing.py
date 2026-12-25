"""Placement in words, and furniture that uses it."""

from __future__ import annotations

import random

import pytest

from nhc.dungeon.furnish import FURNISHINGS, furnish_level, furnish_room
from nhc.dungeon.model import (
    EntityPlacement, Level, Rect, Room, SurfaceType, Terrain, Tile,
)
from nhc.dungeon.placing import (
    Floor, PlacingError, find_thing, parse_phrase, place,
)


def floor(w: int, h: int, **kw) -> Floor:
    return Floor({(x, y) for x in range(w) for y in range(h)}, **kw)


def put(words: str, on: Floor) -> list:
    return place(parse_phrase(words), on, random.Random(1))


def test_things_are_found_in_three_languages():
    assert find_thing("altar") == "altar"
    assert find_thing("weapon rack") == "weapon-rack"
    assert find_thing("làpida") == "gravestone"
    assert find_thing("barrels") == "barrel"
    with pytest.raises(PlacingError, match='did you mean "altar"'):
        find_thing("altra")


def test_a_word_finds_what_it_means_in_its_language():
    from nhc.rendering.things import THINGS
    for thing in THINGS.values():
        for lang, name in thing.names.items():
            assert find_thing(name) == thing.id, (lang, name)


def test_a_fountain_takes_all_its_squares():
    on = floor(6, 6)
    (fountain,) = put("fountain at centre", on)
    assert (fountain.x, fountain.dx, fountain.long) == (2, 0.5, 2)
    assert on.reserved == {(2, 2), (3, 2), (2, 3), (3, 3)}
    (corner,) = put("large fountain in corner nw", floor(6, 6))
    assert (corner.x, corner.y, corner.dx) == (1, 1, 0.0)
    with pytest.raises(PlacingError, match="one shape"):
        put("fountain long 3", floor(6, 6))
    with pytest.raises(PlacingError, match="no room"):
        put("large fountain", floor(5, 2))


def test_one_thing_stands_in_the_middle_of_a_wall():
    (altar,) = put("altar at north wall size 2", floor(7, 5))
    assert (altar.x, altar.y, altar.dx, altar.facing, altar.size) == (
        3, 0, 0.0, "south", 2.0)
    (altar,) = put("altar at west wall", floor(7, 4))
    assert (altar.x, altar.y, altar.dy, altar.facing) == (
        0, 1, 0.5, "east")


def test_big_things_do_not_go_through_the_wall():
    (bed,) = put("bed at north wall size 2", floor(7, 6))
    assert bed.dy == pytest.approx(0.46), "its back at the wall"
    (bed,) = put("bed at east wall size 2", floor(7, 5))
    assert bed.dx == pytest.approx(-0.46)
    (altar,) = put("altar at north wall size 1.6", floor(7, 5))
    assert altar.dy == 0, "an altar is shallow enough"


def test_things_line_a_wall():
    beds = put("bed along west wall x3", floor(5, 9))
    assert [(b.x, b.y) for b in beds] == [(0, 1), (0, 4), (0, 7)]
    assert len(put("bookshelf along the north wall", floor(6, 4))) == 6
    with pytest.raises(PlacingError, match="room for 4 bed, not 9"):
        put("bed along west wall x9", floor(4, 4))


def test_rows_are_regular():
    pillars = put("pillar in rows 2x3", floor(8, 8))
    xs = sorted({p.x + p.dx for p in pillars})
    ys = sorted({p.y + p.dy for p in pillars})
    assert len(pillars) == 6 and len(xs) == 2 and len(ys) == 3
    assert xs[0] + xs[1] == 7 and ys[0] + ys[2] == 7, "symmetrical"


def test_rows_leave_a_gap_where_something_stands():
    on = floor(8, 8)
    all_of_them = put("pillar in rows 2x3", floor(8, 8))
    first = all_of_them[0]
    on.reserved.add((first.x, first.y))
    assert put("pillar in rows 2x3", on) == all_of_them[1:]


def test_centre_corners_and_exact_squares():
    (rug,) = put("rug at centre", floor(6, 5))
    assert (rug.x, rug.dx, rug.y, rug.dy) == (2, 0.5, 2, 0.0)
    assert {(b.x, b.y) for b in put("brazier in corners", floor(5, 4))
            } == {(0, 0), (4, 0), (0, 3), (4, 3)}
    assert len(put("crate x4 in corner sw", floor(6, 6))) == 4
    (chest,) = put("chest at 2:3 facing east", floor(5, 5))
    assert (chest.x, chest.y, chest.facing) == (1, 2, "east")


def test_what_stands_between_four_squares_takes_all_four():
    on = floor(4, 4)
    put("millstone at centre", on)
    assert on.reserved == {(1, 1), (2, 1), (1, 2), (2, 2)}
    on = floor(4, 4, reserved={(2, 2)})
    (moved,) = put("millstone at centre", on)
    assert (moved.dx, moved.dy) == (0.0, 0.0)


def test_things_do_not_share_squares():
    on = floor(4, 4, reserved={(1, 1)})
    placed = put("crate x8", on) + put("barrel x7", on)
    squares = [(d.x, d.y) for d in placed]
    assert len(set(squares)) == 15 and (1, 1) not in squares
    with pytest.raises(PlacingError, match="only 0 free"):
        put("barrel", on)


@pytest.mark.parametrize("words, says", [
    ("altar at nroth wall", 'did you mean "north"'),
    ("altar under the stairs", "nothing is called"),
    ("altar near door", "where is that"),
    ("crate in corner north", "corners are nw"),
    ("altar at 9:9", "outside the room"),
])
def test_phrases_that_make_no_sense(words, says):
    with pytest.raises(PlacingError, match=says):
        put(words, floor(5, 5))


def _room(w: int = 9, h: int = 7, tag: str = "library") -> Level:
    level = Level.create_empty("t", "t", 1, w + 4, h + 4)
    room = Room(id="1", rect=Rect(2, 2, w, h), tags=[tag])
    for x, y in room.floor_tiles():
        level.set_tile(x, y, Tile(Terrain.FLOOR))
    level.set_tile(2 + w, 4, Tile(
        Terrain.FLOOR, feature="door_closed", door_side="west",
        surface_type=SurfaceType.CORRIDOR))
    level.rooms = [room]
    return level


@pytest.mark.parametrize("kind", sorted(FURNISHINGS))
def test_every_furnishing_furnishes(kind):
    level = _room(tag=kind)
    added = furnish_room(level, level.rooms[0], kind, random.Random(2))
    assert added and level.decor == added
    floor_ = level.rooms[0].floor_tiles()
    for decor in added:
        assert (decor.x, decor.y) in floor_
        assert (decor.x, decor.y) != (10, 4), "before the door"


def test_furniture_keeps_off_creatures_and_stairs():
    level = _room()
    level.tile_at(6, 5).feature = "stairs_down"
    level.entities.append(EntityPlacement("creature", "goblin", 3, 2))
    furnish_level(level, seed=3)
    taken = {(d.x, d.y) for d in level.decor}
    assert taken and not taken & {(6, 5), (3, 2)}


def test_a_seed_gives_the_same_furniture():
    one, two = _room(), _room()
    furnish_level(one, seed=3)
    furnish_level(two, seed=3)
    assert one.decor == two.decor


def test_the_tapestries_of_a_room_are_of_one_cloth():
    from nhc.dungeon.furnish import TAPESTRIES

    cloths = set()
    for seed in range(12):
        level = _room(tag="throne-room")
        hung = [d for d in furnish_room(
            level, level.rooms[0], "throne-room", random.Random(seed))
            if d.thing in TAPESTRIES]
        assert len(hung) == 2 and all(d.long == 4 for d in hung)
        assert len({d.thing for d in hung}) == 1
        cloths.add(hung[0].thing)
    assert len(cloths) >= 3


def test_random_floors_are_furnished():
    from nhc.dungeon.generator import GenerationParams
    from nhc.dungeon.pipeline import generate_level

    furnished = 0
    for seed in range(12):
        params = GenerationParams(
            width=90, height=45, depth=4, seed=seed, theme="dungeon")
        level = generate_level(params)
        furnished += bool(level.decor)
        taken = {(e.x, e.y) for e in level.entities}
        assert not taken & {(d.x, d.y) for d in level.decor}
    assert furnished >= 6


def test_rooms_have_the_floor_of_what_they_are():
    from nhc.dungeon.furnish import HOUSE_STYLES, PAVED
    from nhc.dungeon.generator import GenerationParams
    from nhc.dungeon.pipeline import generate_level
    from nhc.rendering.surfaces import FLOORS

    for floors in (*PAVED.values(), *HOUSE_STYLES.values()):
        assert set(floors) <= set(FLOORS)
    assert set(PAVED) <= set(FURNISHINGS)
    floors, bare = set(), 0
    for seed in range(6):
        level = generate_level(GenerationParams(
            width=80, height=40, depth=3, seed=seed))
        plain = {r.floor for r in level.rooms
                 if not set(r.tags) & set(FURNISHINGS)}
        for room in level.rooms:
            floors.add(room.floor)
            bare += not room.floor
            kinds = [t for t in room.tags if t in PAVED]
            if kinds and room.floor:
                assert room.floor in PAVED[kinds[0]]
        assert plain
    assert len(floors) > 6 and bare > 20
