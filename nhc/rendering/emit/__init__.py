"""v5 emit pipeline.

:func:`emit_all` is the canonical Phase 4.3a entry point: takes a
:class:`FloorIRBuilder` and walks its ``ctx`` / ``regions`` /
``site`` to produce ``(v5_regions, v5_ops)``. Each module under
this package owns one slice of the v5 op taxonomy (per
``design/map_ir_v5.md`` §3.5) and exports an ``emit_*`` builder
walk:

- :mod:`regions`         — Region → V5Region
- :mod:`paint`           — V5PaintOp (Material families)
- :mod:`stamp`           — V5StampOp (decorator-bit overlays)
- :mod:`path`            — V5PathOp (cart-tracks / ore-vein)
- :mod:`fixture`         — V5FixtureOp (stairs / wells / fountains /
                           trees / bushes)
- :mod:`stroke`          — V5StrokeOp (room / cave / corridor /
                           building / enclosure walls)
- :mod:`shadow`          — ShadowOp
- :mod:`hatch`           — V5HatchOp
- :mod:`roof`            — V5RoofOp
- :mod:`thematic_detail` — V5FixtureOp (Web / Skull / Bone /
                           LooseStone, gated via Rust binding)
"""

from __future__ import annotations

from typing import Any

from nhc.rendering.emit.fixture import emit_fixtures
from nhc.rendering.emit.hatch import emit_hatches
from nhc.rendering.emit.paint import emit_paints
from nhc.rendering.emit.path import emit_paths
from nhc.rendering.emit.regions import emit_regions, translate_region
from nhc.rendering.emit.roof import emit_roofs
from nhc.rendering.emit.shadow import emit_shadows
from nhc.rendering.emit.stamp import emit_stamps
from nhc.rendering.emit.stroke import emit_strokes
from nhc.rendering.emit.thematic_detail import (
    emit_loose_stones,
    emit_thematic_details,
)

__all__ = [
    "emit_all",
    "emit_fixtures",
    "emit_hatches",
    "emit_loose_stones",
    "emit_paints",
    "emit_paths",
    "emit_regions",
    "emit_roofs",
    "emit_shadows",
    "emit_stamps",
    "emit_strokes",
    "emit_thematic_details",
    "translate_region",
]


def emit_all(builder: Any) -> tuple[list[Any], list[Any]]:
    """Build the v5 regions + ops list directly from a builder.

    Op order: shadow + hatch envelopes are emitted *before* paint
    ops so the room floor PaintOp clips them to the room outline
    on top. This fixes the v4-era diagonal bleed on octagon /
    circle rooms — the hatch painter doesn't intersect with the
    region polygon (it just stamps every tile in its list), so
    chamfer-tile coverage that lay inside the room polygon used
    to leak through. Drawing the floor *after* the envelope
    covers any leak inside the room outline; only the
    outside-the-outline portion of the envelope remains visible.

    Subsequent ops (strokes / stamps / roofs / paths / fixtures /
    thematic details / loose stones) draw on top of the floor as
    before — they're in-room features, so their z-order stays
    above the floor PaintOp.

    Roofs are emitted *after* stamps: on a site / macro surface a
    building footprint carries both an interior floor-detail
    stamp (the flagstone tile grid) and a roof. The roof must be
    the topmost building layer so it occludes that interior grid
    — emitting stamps first and the roof last makes the roof win
    (previously the interior grid bled over the roof, worst on
    the high-contrast ruin dungeon floor).
    """
    v5_regions = emit_regions(builder)
    v5_ops: list[Any] = []
    v5_ops.extend(emit_shadows(builder))
    v5_ops.extend(emit_hatches(builder))
    v5_ops.extend(_caves_under_rooms(
        emit_paints(builder), emit_strokes(builder),
        {_text(r.id) for r in v5_regions if r.parentId}))
    v5_ops.extend(emit_stamps(builder))
    v5_ops.extend(emit_roofs(builder))
    v5_ops.extend(emit_paths(builder))
    v5_ops.extend(emit_fixtures(builder))
    v5_ops.extend(emit_thematic_details(builder))
    v5_ops.extend(emit_loose_stones(builder))
    return v5_regions, v5_ops


def _text(name: str | bytes | None) -> str:
    return name.decode() if isinstance(name, bytes) else name or ""


def _caves_under_rooms(
    paints: list[Any], strokes: list[Any], inside: set[str],
) -> list[Any]:
    """The floors and then the walls, but for caves beside worked rooms.

    The wall of a cave winds past its squares. Where its passage meets a
    worked room it would show inside, so there it is drawn first, and the
    floor of the room covers it. The pools ``inside`` go with their cave.
    """
    def region(entry: Any) -> str:
        return _text(getattr(entry.op, "regionRef", None))

    def is_cave(entry: Any) -> bool:
        return region(entry).startswith("cave.") or region(entry) in inside

    caves = [e for e in paints if is_cave(e)]
    worked = any(region(e) and not is_cave(e) and region(e) != "corridor"
                 for e in strokes)
    if not caves or not worked:
        return [*paints, *strokes]
    return [*caves, *(e for e in strokes if is_cave(e)),
            *(e for e in paints if not is_cave(e)),
            *(e for e in strokes if not is_cave(e))]
