"""What is left in the rooms of no kind, and along the passages."""

from __future__ import annotations

import pytest

from nhc.dungeon.generator import GenerationParams
from nhc.dungeon.model import SurfaceType
from nhc.dungeon.pipeline import generate_level
from nhc.dungeon.placing import covered, parse_phrase
from nhc.dungeon.scenes import LITTER, SCENES, SCENES_OF
from nhc.rendering.things import THINGS

THEMES = ("dungeon", "crypt", "castle", "abyss", "cave")


def _level(theme, seed):
    return generate_level(GenerationParams(
        width=100, height=40, depth=3, seed=seed, theme=theme))


def _in_passages(level):
    return [d for d in level.decor if level.tile_at(d.x, d.y).surface_type
            is SurfaceType.CORRIDOR]


def test_scenes_are_of_things_that_exist():
    for scene in SCENES.values():
        for words in scene:
            assert parse_phrase(words).thing in THINGS
    used = {name for names in SCENES_OF.values() for name in names}
    assert used == set(SCENES)


def test_nothing_in_a_passage_can_block_it():
    for things in LITTER.values():
        assert not [t for t in things if THINGS[t].solid]
    assert not THINGS["torch"].solid


@pytest.mark.parametrize("theme", THEMES)
def test_passages_have_things_and_stay_open(theme):
    found = []
    for seed in range(6):
        level = _level(theme, seed)
        people = {(e.x, e.y) for e in level.entities}
        for d in _in_passages(level):
            found.append(d.thing)
            assert not THINGS[d.thing].solid
            assert not level.tile_at(d.x, d.y).feature
            assert (d.x, d.y) not in people or THINGS[d.thing].wall
    if theme != "cave":
        assert len(found) > 10


def test_some_floors_have_torches_along_the_passages():
    lit = 0
    for seed in range(12):
        torches = [d for d in _in_passages(_level("dungeon", seed))
                   if d.thing == "torch"]
        lit += len(torches) > 3
        for d in torches:
            assert all(o is d or abs(o.x - d.x) + abs(o.y - d.y) >= 9
                       for o in torches)
    assert 0 < lit < 12


def test_fewer_rooms_are_empty():
    empty = rooms = 0
    for seed in range(8):
        level = _level("dungeon", seed)
        full = {s for d in level.decor for s in covered(d)}
        own = [r for r in level.rooms if "standard" in r.tags]
        rooms += len(own)
        empty += sum(not r.floor_tiles() & full for r in own)
    assert empty < rooms * 0.4


def test_the_same_seed_leaves_the_same_things():
    def left(level):
        return [(d.thing, d.x, d.y) for d in level.decor]
    assert left(_level("crypt", 3)) == left(_level("crypt", 3))


def test_a_theme_has_scenes_for_many_rooms():
    """So that one floor does not leave the same thing twice."""
    for theme, names in SCENES_OF.items():
        assert len(names) == len(set(names)) >= 15, theme
