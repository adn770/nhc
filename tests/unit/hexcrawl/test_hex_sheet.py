"""Hex sheets, and the Rust drawer that reads them."""

from __future__ import annotations

import struct

import nhc_render
import pytest

from nhc.hexcrawl.coords import HexCoord
from nhc.hexcrawl.model import (
    FLOWER_COORDS,
    Biome,
    EdgeSegment,
    HexCell,
    HexFeatureType,
    HexFlower,
    HexWorld,
    MinorFeatureType,
    SubHexCell,
    SubHexEdgeSegment,
)
from nhc.rendering.hex_sheet import flower_sheet, world_sheet


def _world() -> HexWorld:
    world = HexWorld(pack_id="test", seed=5, width=3, height=1)
    for q, biome in enumerate((Biome.FOREST, Biome.HILLS, Biome.WATER)):
        world.set_cell(HexCell(coord=HexCoord(q, 0), biome=biome))
    here = world.cells[HexCoord(1, 0)]
    here.feature = HexFeatureType.TOWER
    here.edges = [EdgeSegment("river", 5, 2), EdgeSegment("path", None, 5)]
    here.flower = HexFlower(
        parent_coord=here.coord,
        cells={c: SubHexCell(coord=c, biome=Biome.HILLS)
               for c in FLOWER_COORDS},
        edges=[SubHexEdgeSegment(
            "road", [HexCoord(0, 0), HexCoord(-1, 0)], None, 5)],
    )
    here.flower.cells[HexCoord(1, 0)].minor_feature = MinorFeatureType.WELL
    return world


def _lines(sheet: str, kind: str) -> list[str]:
    return [ln for ln in sheet.splitlines() if ln.startswith(kind)]


def test_world_sheet_has_the_hexes_and_the_ways() -> None:
    sheet = world_sheet(_world())
    assert _lines(sheet, "hexmap") == ["hexmap world"]
    assert _lines(sheet, "hex ") == [
        "hex 0 0 forest none", "hex 1 0 hills tower", "hex 2 0 water none"]
    assert _lines(sheet, "way") == [
        "way river 1 0 5 2 0>1", "way road 1 0 - 5 0,0 -1,0"]


def test_flower_sheet_has_the_small_features() -> None:
    sheet = flower_sheet(_world(), HexCoord(1, 0))
    assert len(_lines(sheet, "hex ")) == 19
    assert "hex 1 0 hills none well" in sheet.splitlines()
    assert _lines(sheet, "way") == ["way road 0 0 - 5 0,0 -1,0"]


def test_a_river_gathers_water_on_its_way() -> None:
    """Each hex adds its own, and a tributary all that it brings."""
    world = HexWorld(pack_id="test", seed=5, width=4, height=2)
    for q in range(4):
        for r in range(2):
            world.set_cell(HexCell(
                coord=HexCoord(q, r), biome=Biome.HILLS))

    def river(q: int, r: int, entry: int | None, exit_: int | None) -> None:
        world.cells[HexCoord(q, r)].edges.append(
            EdgeSegment("river", entry, exit_))

    river(0, 0, None, 2)
    river(1, 0, 5, 2)
    river(2, 0, 5, None)
    river(1, 1, None, 0)        # joins it in the second hex
    river(1, 0, 3, None)
    river(1, 0, None, 1)        # and an arm leaves it there
    here = world.cells[HexCoord(1, 0)]
    here.flower = HexFlower(
        parent_coord=here.coord,
        cells={c: SubHexCell(coord=c, biome=Biome.HILLS)
               for c in FLOWER_COORDS},
        # Cut short where it meets the other.
        edges=[SubHexEdgeSegment("river", [HexCoord(0, 0)], 5, 2),
               SubHexEdgeSegment("river", [HexCoord(0, 0)], 3, None)])
    assert [ln.split()[2:6] + ln.split()[-1:]
            for ln in _lines(world_sheet(world), "way")] == [
        ["0", "0", "-", "2", "0>1"],
        ["1", "0", "5", "2", "1>4"],
        ["1", "0", "3", "-", "1>2"],
        ["1", "0", "-", "1", "2>3"],
        ["1", "1", "-", "0", "0>1"],
        ["2", "0", "5", "-", "4>5"]]
    assert [ln.split()[-1] for ln in _lines(
        flower_sheet(world, HexCoord(1, 0)), "way")] == ["1>4", "1>2"]


def test_no_flower_no_sheet() -> None:
    with pytest.raises(ValueError):
        flower_sheet(_world(), HexCoord(0, 0))


@pytest.mark.parametrize("layer", ["land", "fog"])
def test_the_drawer_reads_both_sheets(layer: str) -> None:
    world = _world()
    for sheet in (world_sheet(world), flower_sheet(world, HexCoord(1, 0))):
        png = nhc_render.hexmap_to_png(sheet, 1.0, layer)
        size = struct.unpack(">II", png[16:24])
        view = _lines(sheet, "view")[0].split()
        assert size == (int(view[1]), int(view[2]))


def test_the_drawer_tells_what_is_wrong() -> None:
    with pytest.raises(ValueError, match="line 1"):
        nhc_render.hexmap_to_png("nonsense")
    with pytest.raises(ValueError, match="layer"):
        nhc_render.hexmap_to_png(world_sheet(_world()), 1.0, "sky")


def test_every_biome_and_feature_can_be_drawn() -> None:
    assert {b.value for b in Biome} == set(nhc_render.hexmap_lands())
    places = {f.value for f in (*HexFeatureType, *MinorFeatureType)}
    assert places - {"none"} == set(nhc_render.hexmap_marks())


def test_the_sample_tool_draws_a_world_and_a_flower(tmp_path) -> None:
    from tests.samples.generate_hexmap import generate

    files = generate(tmp_path, [42], HexCoord(5, 3), scale=0.5)
    assert len(files) == 2
    assert all(f.read_bytes().startswith(b"\x89PNG") for f in files)
