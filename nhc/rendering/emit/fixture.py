"""Builder / level walk → ``V5OpEntry(V5FixtureOp)``.

:func:`emit_fixtures` walks level features (stairs, wells,
fountains, trees, bushes) directly to produce one ``V5FixtureOp``
per kind / variant / grove. Mirrors the source logic of
:func:`nhc.rendering._floor_layers._emit_stairs_ir` and
:func:`nhc.rendering._floor_layers._emit_surface_features_ir`.

The emit order matches the v4 IR_STAGES sequence: stairs first,
then wells / fountains / trees / bushes (the surface-features
layer). Web / Skull / Bone / LooseStone fixtures continue to ride
through :mod:`thematic_detail`; that module owns the per-tile
probability gate from the Rust binding.
"""

from __future__ import annotations

from typing import Any
from zlib import crc32

from nhc.rendering.ir._fb.Anchor import AnchorT
from nhc.rendering.ir._fb.FixtureKind import FixtureKind
from nhc.rendering.ir._fb.FixtureOp import FixtureOpT
from nhc.rendering.ir._fb.Op import Op
from nhc.rendering.ir._fb.OpEntry import OpEntryT


def _make_anchor(
    x: int, y: int, *, variant: int = 0, orientation: int = 0,
    scale: int = 0, group_id: int = 0,
    cx_off: int = 0, cy_off: int = 0,
) -> AnchorT:
    """Build an AnchorT with the v5 schema fields populated.

    ``cx_off`` / ``cy_off`` are optional sub-tile fractional
    offsets in 1/256 units (0..255 → 0..0.996 fractional position
    within the tile). Default ``0, 0`` is the back-compat sentinel
    that asks the painter to fall back to its anchor_rng-derived
    placement; setting either non-zero switches the painter to
    the explicit-position path. See ``floor_ir.fbs::Anchor`` for
    the wire-format contract.
    """
    a = AnchorT()
    a.x = x
    a.y = y
    a.variant = variant
    a.orientation = orientation
    a.scale = scale
    a.cxOff = cx_off
    a.groupId = group_id
    a.cyOff = cy_off
    return a


def _wrap(fixture_op: FixtureOpT) -> OpEntryT:
    entry = OpEntryT()
    entry.opType = Op.FixtureOp
    entry.op = fixture_op
    return entry


# Canopy height per fixture kind: lower paints first (underneath),
# higher paints last (on top). The painter walks ops[] linearly and
# later ops win (map_ir_v5.md §10.4), so vegetation must stack by how
# tall it grows — flowers on the ground, bushes at shrub height, trees
# raising a canopy over both. Kinds left out default to 0 (ground
# fixtures: stairs, wells, fountains) and keep their emit order below
# the vegetation that overhangs them.
_FIXTURE_HEIGHT: dict[int, int] = {
    FixtureKind.Flower: 1,
    FixtureKind.Bush: 2,
    FixtureKind.Tree: 3,
}


def _make_fixture_op(
    *, region_ref: str, kind: int, anchors: list[AnchorT], seed: int,
) -> FixtureOpT:
    op = FixtureOpT()
    op.regionRef = region_ref
    op.kind = kind
    op.anchors = list(anchors)
    op.seed = seed
    return op


def _offset_byte(shift: float) -> int:
    """Sub-tile shift, in squares, as ``Anchor.cx_off`` / ``cy_off``."""
    if not shift:
        return 0
    return max(1, min(255, round(128 + shift * 64)))


STAIR_STYLES = ("straight", "spiral", "ladder", "trapdoor", "shaft", "lift",
                "hatch")

# The painter draws a flight that goes east; quarter turns from there.
_GOING = {"east": 0, "south": 1, "west": 2, "north": 3}
_STEP = {"north": (0, -1), "south": (0, 1), "west": (-1, 0),
         "east": (1, 0)}
_BACK = {"north": "south", "south": "north", "west": "east",
         "east": "west"}


def stair_heading(level: Any, x: int, y: int) -> str:
    """The side a flight of stairs leads to, away from who takes it.

    Into the nearest wall with floor on the other side: stairs against
    a wall go through it, and those that end a passage go on.
    """
    from nhc.dungeon.model import Terrain, edge_between

    look = (getattr(level, "stair_looks", None) or {}).get((x, y))
    if look is not None and look.going:
        return look.going
    edges = getattr(level, "interior_edges", None) or ()

    def open_way(at: tuple[int, int], side: str) -> bool:
        dx, dy = _STEP[side]
        near = (at[0] + dx, at[1] + dy)
        tile = level.tile_at(*near)
        return (tile is not None
                and tile.terrain not in (Terrain.VOID, Terrain.WALL)
                and edge_between(at, near) not in edges)

    def to_wall(side: str) -> int:
        at, steps = (x, y), 0
        while open_way(at, side):
            at = (at[0] + _STEP[side][0], at[1] + _STEP[side][1])
            steps += 1
        return steps

    ways = [s for s in _GOING if open_way((x, y), _BACK[s])]
    return min(ways, key=to_wall) if ways else "east"


_WAY_MARK = 0.62        # of a square
_WAY_ASIDE = 0.40       # squares from the middle, to the south-east


def _way_marks(level: Any) -> list[Any]:
    """An arrow at the corner of whatever leads to another floor. It
    does not turn with the stairs: up is up on every map. A lift has its
    own, as large as itself."""
    from nhc.dungeon.model import Decor, StairLook

    looks = getattr(level, "stair_looks", None) or {}
    out: list[Any] = []
    for x, y, tile in level.iter_world():
        if tile.feature not in ("stairs_up", "stairs_down"):
            continue
        look = looks.get((x, y)) or StairLook()
        if look.style == "lift":
            continue
        aside = _WAY_ASIDE * look.size
        out.append(Decor(
            "way-down" if tile.feature == "stairs_down" else "way-up", x, y,
            size=_WAY_MARK * max(1.0, look.size ** 0.5),
            dx=look.dx + aside, dy=look.dy + aside))
    return out


def _stair_ops(level: Any) -> tuple[list[OpEntryT], list[Any]]:
    """Ops for the flights, and ladders and holes as things.

    Plain flights that go east share an op, as the painter turns a
    whole op at once.
    """
    from nhc.dungeon.model import Decor, StairLook

    looks = getattr(level, "stair_looks", None) or {}
    plain: list[AnchorT] = []
    single: list[OpEntryT] = []
    things: list[Any] = []
    for x, y, tile in level.iter_world():
        if tile.feature not in ("stairs_up", "stairs_down"):
            continue
        down = tile.feature == "stairs_down"
        look = looks.get((x, y)) or StairLook()
        going = stair_heading(level, x, y)
        if look.style in ("ladder", "trapdoor", "shaft", "lift", "hatch"):
            thing = {"lift": "lift-down" if down else "lift-up",
                     "hatch": "floor-hatch"}.get(look.style, "ladder")
            if look.style == "trapdoor" and down:
                thing = "trapdoor"
            elif look.style == "ladder" and down:
                thing = "ladder-down"
            elif look.style == "shaft":
                thing = "hole" if down else "ceiling-hole"
            things.append(Decor(
                thing, x, y, facing=_BACK[going], size=look.size,
                dx=look.dx, dy=look.dy))
            continue
        anchor = _make_anchor(
            x, y, variant=int(look.style == "spiral"),
            orientation=int(down) | _GOING[going] << 1,
            cx_off=_offset_byte(look.dx), cy_off=_offset_byte(look.dy))
        if (anchor.orientation < 2 and look.size == 1.0
                and not (anchor.cxOff or anchor.cyOff)):
            plain.append(anchor)
            continue
        op = _make_fixture_op(
            region_ref="", kind=FixtureKind.Stair, anchors=[anchor], seed=0)
        op.scale = float(look.size)
        single.append(_wrap(op))
    if plain:
        single.insert(0, _wrap(_make_fixture_op(
            region_ref="", kind=FixtureKind.Stair, anchors=plain, seed=0)))
    return single, things


# What has a chimney over it, and how many of them smoke.
_FIRES = frozenset({"hearth", "oven", "stove"})
_SMOKING = 6            # of ten
_MOST_CHIMNEYS = 2
_CHIMNEY = 1.6          # larger than its fire, to be seen on a map
_OFF_EAVES = 0.5        # squares


def _chimneys(site: Any) -> list[Any]:
    """The chimneys of the houses of a site: each over a fire that there
    is inside, so that who sees the roof knows where the kitchen is."""
    from nhc.dungeon.model import Decor

    out: list[Any] = []
    for building in getattr(site, "buildings", None) or []:
        if getattr(building, "roofless", False) or not building.floors:
            continue
        inside = building.base_shape.floor_tiles(building.base_rect)

        def clear(x: int, y: int, i: int, j: int) -> float:
            """How far to move off the eaves, that way."""
            return _OFF_EAVES * (((x - i, y - j) not in inside)
                                 - ((x + i, y + j) not in inside))

        fires = [d for d in building.floors[0].decor
                 if d.thing in _FIRES and (d.x, d.y) in inside]
        smokes = crc32(building.id.encode()) % 10 < _SMOKING
        for n, fire in enumerate(fires[:_MOST_CHIMNEYS]):
            out.append(Decor(
                "smoking-chimney" if smokes and n == 0 else "chimney",
                fire.x, fire.y, size=_CHIMNEY,
                dx=clear(fire.x, fire.y, 1, 0),
                dy=clear(fire.x, fire.y, 0, 1)))
    return out


def _extent_byte(item: Any) -> int:
    """Length and depth as ``Anchor.scale``: half squares beyond one."""
    from nhc.rendering.things import THINGS

    if not THINGS[item.thing].grows:
        return 0
    return (item.long - 1) * 2 | (item.deep - 1) * 2 << 4


# The bushes that grow among such trees, where they are not green.
_BUSHES = {"snowy-fir": "snowy-bush", "dead-tree": "bare-bush"}


def _thing_ops(
    level: Any, seed: int, stairs: list[Any] | None = None,
) -> list[OpEntryT]:
    """Ops for ``Level.decor`` and for the tagged centrepiece tiles.

    Things that are neither turned, shifted nor resized share one op
    per drawing; the painter turns and scales a whole op, so any other
    thing gets an op of its own. What lies flat goes first, under the
    rest.
    """
    from nhc.dungeon.model import Decor
    from nhc.rendering.things import (
        FEATURE_THINGS, THINGS,
    )

    placed: list[Decor] = list(stairs or [])
    trees = getattr(level.metadata, "trees", "") if getattr(
        level, "metadata", None) else ""
    for x, y, tile in level.iter_world():
        if trees and tile.feature == "tree":
            # No two alike, though a map draws them the same each time.
            placed.append(Decor(
                trees, x, y, size=1.5 + (x * 7 + y * 13) % 5 * 0.2,
                facing=("north", "east", "south", "west")[
                    (x * 3 + y * 5) % 4]))
            continue
        if trees in _BUSHES and tile.feature == "bush":
            placed.append(Decor(_BUSHES[trees], x, y))
            continue
        tagged = FEATURE_THINGS.get(tile.feature)
        if tagged is not None:
            placed.append(Decor(tagged[0], x, y, size=tagged[1]))
    placed.extend(getattr(level, "decor", None) or [])

    flat = [d for d in placed if THINGS[d.thing].flat]
    rest = [d for d in placed if not THINGS[d.thing].flat]
    return _ops_of(flat, seed) + _ops_of(rest, seed)


def _ops_of(placed: list[Any], seed: int) -> list[OpEntryT]:
    from nhc.rendering.things import THINGS, quarter_turns

    plain: dict[tuple[int, int], list[AnchorT]] = {}
    single: list[OpEntryT] = []
    for item in placed:
        thing = THINGS[item.thing]
        turns = quarter_turns(thing, item.facing)
        extent = _extent_byte(item)
        # Painters of big things start at their north-west square; a
        # thing is placed by its middle.
        back = (thing.span - 1) / 2 * item.size
        dx, dy = item.dx - back, item.dy - back
        # There are more than 256 props: see ``props.rs::paint``.
        rounds, variant = divmod(thing.variant, 256)
        if not (turns or dx or dy or extent or item.turn) and (
                item.size == 1.0):
            plain.setdefault((thing.kind, thing.variant), []).append(
                _make_anchor(item.x, item.y, variant=variant,
                             group_id=rounds))
            continue
        anchor = _make_anchor(
            item.x, item.y, variant=variant, orientation=turns,
            scale=extent, group_id=rounds)
        if item.turn:
            # Any angle: 128ths of a turn, under a flag.
            anchor.orientation = 0x80 | round(
                (turns * 90 + item.turn) / 360 * 128) & 0x7F
        anchor.cxOff = _offset_byte(dx)
        anchor.cyOff = _offset_byte(dy)
        op = _make_fixture_op(
            region_ref="", kind=thing.kind, anchors=[anchor], seed=seed)
        op.scale = float(item.size)
        single.append(_wrap(op))
    return [
        _wrap(_make_fixture_op(
            region_ref="", kind=kind, anchors=anchors, seed=seed))
        for (kind, _), anchors in plain.items()
    ] + single


def emit_fixtures(builder: Any) -> list[OpEntryT]:
    """Walk level features to produce V5FixtureOp entries.

    Defensive on synthetic fixture builders: returns an empty list
    when the grid (``level._tiles``) is missing.
    """
    ctx = builder.ctx
    level = ctx.level
    tiles_grid = getattr(level, "_tiles", None)
    if tiles_grid is None:
        return []

    seed = ctx.seed
    result: list[OpEntryT] = []

    # 1. Stairs — emitted in IR_STAGES before surface features, so
    # they appear first in builder.ops; mirror that order.
    stair_ops, stair_things = _stair_ops(level)
    result.extend(stair_ops)

    # 2. Wells — per shape, in (Round, Square) order.
    well_round: list[tuple[int, int]] = []
    well_square: list[tuple[int, int]] = []
    for y in range(level.origin_y, level.origin_y + level.height):
        for x in range(level.origin_x, level.origin_x + level.width):
            f = level.tile_at(x, y).feature
            if f == "well":
                well_round.append((x, y))
            elif f == "well_square":
                well_square.append((x, y))
    for shape_idx, shape_tiles in ((0, well_round), (1, well_square)):
        if not shape_tiles:
            continue
        anchors = [
            _make_anchor(x, y, variant=shape_idx)
            for (x, y) in shape_tiles
        ]
        result.append(_wrap(_make_fixture_op(
            region_ref="",
            kind=FixtureKind.Well,
            anchors=anchors,
            seed=seed,
        )))

    # 3. Fountains — per shape, in (Round, Square, LargeRound,
    # LargeSquare, Cross) order.
    fountain_buckets: list[tuple[int, list[tuple[int, int]]]] = [
        (0, []),  # Round
        (1, []),  # Square
        (2, []),  # LargeRound
        (3, []),  # LargeSquare
        (4, []),  # Cross
    ]
    fountain_feature_to_idx = {
        "fountain": 0,
        "fountain_square": 1,
        "fountain_large": 2,
        "fountain_large_square": 3,
        "fountain_cross": 4,
    }
    for y in range(level.origin_y, level.origin_y + level.height):
        for x in range(level.origin_x, level.origin_x + level.width):
            idx = fountain_feature_to_idx.get(
                level.tile_at(x, y).feature
            )
            if idx is None:
                continue
            fountain_buckets[idx][1].append((x, y))
    for shape_idx, shape_tiles in fountain_buckets:
        if not shape_tiles:
            continue
        anchors = [
            _make_anchor(x, y, variant=shape_idx)
            for (x, y) in shape_tiles
        ]
        result.append(_wrap(_make_fixture_op(
            region_ref="",
            kind=FixtureKind.Fountain,
            anchors=anchors,
            seed=seed,
        )))

    # 4. Trees — split into free anchors (size <= 2 groves) and
    # grove anchors (size >= 3 groves), each emitted as a separate
    # V5FixtureOp; the grove path attaches a per-grove group_id so
    # the painter can fuse canopies.
    free_tree_tiles: list[tuple[int, int]] = []
    tree_groves: list[list[tuple[int, int]]] = []
    from nhc.rendering._features_svg import _connected_tree_groves
    other_trees = getattr(level.metadata, "trees", "") if getattr(
        level, "metadata", None) else ""
    for grove in () if other_trees else _connected_tree_groves(level):
        tiles = sorted(grove)
        if len(tiles) <= 2:
            free_tree_tiles.extend(tiles)
        else:
            tree_groves.append(tiles)
    if free_tree_tiles or tree_groves:
        free_anchors = [
            _make_anchor(x, y) for (x, y) in free_tree_tiles
        ]
        if free_anchors:
            result.append(_wrap(_make_fixture_op(
                region_ref="",
                kind=FixtureKind.Tree,
                anchors=free_anchors,
                seed=seed,
            )))
        grove_anchors: list[AnchorT] = []
        for grove_idx, grove_tiles in enumerate(tree_groves):
            group_id = grove_idx + 1
            for (x, y) in grove_tiles:
                grove_anchors.append(
                    _make_anchor(x, y, group_id=group_id)
                )
        if grove_anchors:
            result.append(_wrap(_make_fixture_op(
                region_ref="",
                kind=FixtureKind.Tree,
                anchors=grove_anchors,
                seed=seed,
            )))

    # 5. Bushes.
    bush_anchors: list[AnchorT] = []
    for y in () if other_trees in _BUSHES else range(
            level.origin_y, level.origin_y + level.height):
        for x in range(level.origin_x, level.origin_x + level.width):
            if level.tile_at(x, y).feature == "bush":
                bush_anchors.append(_make_anchor(x, y))
    if bush_anchors:
        result.append(_wrap(_make_fixture_op(
            region_ref="",
            kind=FixtureKind.Bush,
            anchors=bush_anchors,
            seed=seed,
        )))

    # 6. Flowers — manicured garden beds.
    flower_anchors: list[AnchorT] = []
    for y in range(level.origin_y, level.origin_y + level.height):
        for x in range(level.origin_x, level.origin_x + level.width):
            if level.tile_at(x, y).feature == "flower":
                flower_anchors.append(_make_anchor(x, y))
    if flower_anchors:
        result.append(_wrap(_make_fixture_op(
            region_ref="",
            kind=FixtureKind.Flower,
            anchors=flower_anchors,
            seed=seed,
        )))

    # 7. Things: the centrepiece tags of small sites, and decor.
    result.extend(_thing_ops(level, seed, stair_things))
    result.extend(_ops_of(_way_marks(level), seed))
    # The chimneys stand on the roofs, above all but the crowns of trees.
    site = getattr(builder, "site", None)
    if site is not None and level is getattr(site, "surface", None):
        result.extend(_ops_of(_chimneys(site), seed))

    # Stable-sort by canopy height so taller features paint last and
    # cover the shorter ones planted beneath them (e.g. a tree's canopy
    # over a flower bed). Python's sort is stable, so ground fixtures
    # (height 0) keep their relative emit order and free-tree ops stay
    # ahead of grove ops within the Tree tier.
    result.sort(key=lambda e: _FIXTURE_HEIGHT.get(e.op.kind, 0))

    return result

