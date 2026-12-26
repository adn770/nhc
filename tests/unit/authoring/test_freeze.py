"""A rolled level, written down, compiles back to the same squares."""

from __future__ import annotations

from collections import Counter

import pytest

from nhc.authoring import compile_level, parse_place
from nhc.authoring.__main__ import main
from nhc.authoring.compile import MARGIN
from nhc.authoring.freeze import freeze
from nhc.dungeon.generator import GenerationParams
from nhc.dungeon.model import Level, SurfaceType, Terrain
from nhc.dungeon.pipeline import generate_level
from nhc.rendering.things import THINGS


def _roll(theme: str, seed: int) -> Level:
    return generate_level(GenerationParams(
        width=70, height=40, depth=3, seed=seed, theme=theme,
        shape_variety=0.6))


def _plan(level: Level) -> dict[tuple[int, int], str]:
    """Squares by what they are, from the top left one."""
    kinds = {}
    for x, y, tile in level.iter_world():
        if tile.terrain in (Terrain.VOID, Terrain.WALL, Terrain.CHASM):
            continue
        feature = tile.feature or ""
        if feature == "door_locked":
            feature = "door_closed"         # noted, not written
        elif not (feature.startswith("door") or "stairs" in feature):
            feature = ""
        passage = tile.surface_type in (
            SurfaceType.CORRIDOR, SurfaceType.TRACK)
        water = tile.terrain is Terrain.WATER
        kinds[x, y] = (feature, passage and not feature, water)
    x0 = min(x for x, _ in kinds)
    y0 = min(y for _, y in kinds)
    return {(x - x0, y - y0): k for (x, y), k in kinds.items()}


@pytest.mark.parametrize("theme, seed", [
    ("dungeon", 1), ("dungeon", 2), ("dungeon", 3), ("crypt", 4),
    ("cave", 5), ("cave", 6)])
def test_the_round_trip_keeps_the_plan(theme, seed):
    rolled = _roll(theme, seed)
    text = freeze(rolled, "rolled", seed)
    place = parse_place(text)
    again = compile_level(place).level
    assert _plan(again) == _plan(rolled)
    if theme != "cave":
        assert len(again.rooms) == len(rolled.rooms)
        before, after = (
            Counter(r.shape.type_name for r in level.rooms)
            for level in (rolled, again))
        kept = sum((before & after).values())
        assert kept >= 0.9 * len(rolled.rooms), (before, after)


# (in 7 there is a room with floor for a figure and no more)
@pytest.mark.parametrize("seed", [2, 7])
def test_who_lives_there_is_kept(seed):
    rolled = _roll("dungeon", seed)
    again = compile_level(parse_place(freeze(rolled, "r"))).level

    def count(level: Level, kind: str) -> int:
        inside = {s for r in level.rooms for s in r.floor_tiles()}
        return sum(e.entity_type == kind and (e.x, e.y) in inside
                   for e in level.entities)

    assert count(again, "creature") == count(rolled, "creature") > 0
    assert count(again, "item") >= count(rolled, "item") * 0.9
    # (a plan cannot say what is in a passage or on a table)
    assert {d.thing for d in again.decor} == {
        d.thing for d in rolled.decor if rolled.tile_at(
            d.x, d.y).surface_type is not SurfaceType.CORRIDOR
        and not THINGS[d.thing].laid}


def test_what_is_left_out_is_said():
    for seed in range(1, 10):
        rolled = _roll("dungeon", seed)
        text = freeze(rolled, "r")
        again = compile_level(parse_place(text)).level
        lost = {d.thing for d in rolled.decor} - {d.thing for d in again.decor}
        for thing in lost:
            assert f"a {thing} " in text, (seed, thing)


def test_two_things_on_a_square_are_both_kept():
    rolled = _roll("dungeon", 2)
    (x, y), _ = Counter(
        (d.x, d.y) for d in rolled.decor
        if d.long == d.deep == 1).most_common(1)[0]
    both = {d.thing for d in rolled.decor if (d.x, d.y) == (x, y)}
    assert len(both) == 2
    again = compile_level(parse_place(freeze(rolled, "r"))).level
    assert both <= {d.thing for d in again.decor}


def test_freezing_from_the_command_line(tmp_path, capsys):
    out = tmp_path / "crypt.yaml"
    assert main(["freeze", "crypt", "--seed", "9", "-o", str(out)]) == 0
    assert main(["check", str(out)]) == 0
    assert "rooms" in capsys.readouterr().out
    assert MARGIN == 3
