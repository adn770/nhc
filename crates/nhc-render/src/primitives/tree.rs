//! Tree surface-feature primitive — Phase 4 sub-step 15
//! (plan §8 Q4), ported to the Painter trait in Phase 2.14c of
//! `plans/nhc_pure_ir_plan.md` (the **third of four fixture
//! ports** — well / fountain / tree / bush). Per the plan §2.14
//! table, fixtures are NO group-opacity: solid stamps that
//! composite directly without `begin_group` / `end_group`
//! envelopes.
//!
//! Reproduces ``_tree_fragment_for_tile`` (per-tile single tree
//! with trunk + multi-lobed canopy + shadow + volume marks) and
//! ``_grove_union_fragment`` (3+ adjacent trees union into one
//! fused canopy without trunks) from
//! ``nhc/rendering/_features_svg.py``.
//!
//! Grove detection (4-adjacent connected components of "tree"
//! feature tiles) is computed Python-side and shipped across
//! the FFI boundary as a separate ``groves`` argument. The
//! emitter passes singletons + pairs as ``free_trees`` (each
//! painted as an individual tree) and groves of size ≥ 3 as
//! ``groves`` (each painted as one fused fragment).
//!
//! **Parity contract:** relaxed gate — same as bush. The
//! polygon union via the geo crate's BooleanOps differs from
//! Shapely / GEOS in vertex ordering and numerical precision.
//!
//! Two emit paths coexist during Phase 2:
//!
//! - The legacy `draw_tree` SVG-string emitter (used by the
//!   FFI / `nhc/rendering/ir_to_svg.py` Python path until 2.17
//!   ships the `SvgPainter`-based PyO3 export and 2.19 retires
//!   the Python `ir_to_svg` path).
//! - The new `paint_tree` Painter-based emitter (used by the
//!   Rust `transform/png` path via `SkiaPainter` and, after 2.17,
//!   by the Rust `ir_to_svg` path via `SvgPainter`).
//!
//! ## Group-opacity contract
//!
//! NO group envelope. The legacy SVG `<g>` wrapper carries no
//! `opacity` attribute (only `id` and `class`), so
//! `paint_fragment`'s `strip_g_wrapper` returns `opacity=1.0` and
//! the children render directly to the pixmap. The Painter port
//! skips `begin_group` / `end_group` entirely — fixtures
//! composite as solid stamps per the plan §2.14 contract.
//!
//! ## Canopy / shadow union paths
//!
//! Canopy and shadow lobe-circles are unioned via the geo
//! crate's `BooleanOps::union` (from `bush::union_path_from_lobes_pub`,
//! shared with the bush primitive) and emitted as one
//! `<path d="M…L…L…Z M…L…L…Z…">` per silhouette at `:.1`
//! precision. The legacy PNG path runs `parse_path_d` on that
//! string, which builds an open polyline + close per subpath.
//! The Painter port re-parses the same string into PathOps,
//! preserving the exact `move_to + line_to* + close` segment
//! sequence so stroking miters render identically. Re-using
//! the string keeps both paths bit-equal — no risk of drift
//! from a parallel geo-union mirror.
//!
//! ## Trunk circle
//!
//! Trunks are `<circle>` at `:.1` precision (matching
//! `_tree_fragment_for_tile`'s formatter). Mirrors the
//! `paint_circle` KAPPA-cubic ellipse path from `fragment.rs`,
//! at the same precision.
//!
//! ## Volume-mark arcs
//!
//! Volume marks reuse `well::arc_path` (`:.1`) and emit one
//! `<path>` per arc with `stroke-dasharray="2 2"` and
//! `stroke-opacity="0.55"`. As with fountain ripples,
//! `transform/png`'s `paint_for` / `stroke_for` ignore both
//! attributes — the Painter port also ignores them, so volume
//! marks render at full alpha, undashed, exactly matching the
//! legacy PNG.

use std::f64::consts::PI;

use super::bush::{shift_color_pub, union_path_from_lobes_pub};
use super::well;
use crate::ir::FixtureKind;
use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PainterFilter, PathOps,
    Rect, SpriteCacheKey, Stroke, Vec2,
};

const CELL: f64 = 32.0;

const TREE_CANOPY_FILL: &str = "#6B8A56";
const TREE_CANOPY_STROKE: &str = "#3F5237";
const TREE_CANOPY_STROKE_WIDTH: f64 = 1.2;
const TREE_CANOPY_LOBE_COUNT_CHOICES: [i32; 2] = [6, 7];
const TREE_CANOPY_LOBE_RADIUS: f64 = 0.32 * CELL;
const TREE_CANOPY_CLUSTER_RADIUS: f64 = 0.30 * CELL;
const TREE_CANOPY_CLUSTER_RADIUS_JITTER: f64 = 0.18;
const TREE_CANOPY_LOBE_RADIUS_JITTER: f64 = 0.20;
const TREE_CANOPY_LOBE_OFFSET_JITTER: f64 = 0.30;
const TREE_CANOPY_LOBE_ANGLE_JITTER: f64 = 0.35;
const TREE_CANOPY_CENTER_OFFSET: f64 = 0.18 * CELL;

const TREE_CANOPY_SHADOW_FILL: &str = "#2F4527";
const TREE_CANOPY_SHADOW_LOBE_RADIUS: f64 = 0.36 * CELL;
const TREE_CANOPY_SHADOW_OFFSET: f64 = 0.05 * CELL;

const CROWN_DARK: Color = Color::rgba(0x3A, 0x55, 0x30, 0.13);
const CROWN_LIGHT: Color = Color::rgba(0xD8, 0xDC, 0x90, 0.16);
const TREE_VOLUME_MARK_COUNT: i32 = 6;
const TREE_VOLUME_MARK_AREA_RADIUS: f64 = 0.45 * CELL;
const TREE_VOLUME_MARK_RADIUS_MIN: f64 = 0.07 * CELL;
const TREE_VOLUME_MARK_RADIUS_MAX: f64 = 0.13 * CELL;
const TREE_VOLUME_MARK_SWEEP_MIN: f64 = 0.7;
const TREE_VOLUME_MARK_SWEEP_MAX: f64 = 1.8;
const TREE_VOLUME_STROKE_WIDTH: f64 = 0.8;
const TREE_VOLUME_SALT: i32 = 7011;

/// Per-anchor hue rotation range, ±degrees. Widened from the
/// legacy ±6° to ±15° (locked Q16 of `plans/wasm-render-caching.md`)
/// to disguise the fact that all trees sharing a shape bucket use
/// the same template silhouette — the broader hue range makes
/// neighbouring trees read as visually distinct instances even
/// though their canopy / shadow geometry is identical.
const TREE_HUE_JITTER_DEG: f64 = 15.0;
/// Per-anchor saturation jitter (multiplier delta, ±). Unchanged
/// from the pre-bucketing additive ±0.05 because the
/// `PainterFilter::HslShift` math treats `s_mul = 1.0 + ds` as a
/// multiplier, and the canopy fill `#6B8A56` sits at S ≈ 0.23 —
/// a ±5 % multiplier swings S in the same visible range as the
/// legacy ±0.05 additive shift.
const TREE_SAT_JITTER: f64 = 0.05;
/// Per-anchor lightness jitter (multiplier delta, ±). Same
/// reasoning as `TREE_SAT_JITTER`.
const TREE_LIGHT_JITTER: f64 = 0.04;

/// Number of distinct shape templates the per-render sprite cache
/// holds for Tree (locked Q7 / Q25). Each free tree maps
/// `(tx, ty) → bucket ∈ [0, N)` via `well::hash_unit`; trees that
/// hash to the same bucket share an atlas template silhouette,
/// disguised by the per-anchor HSL shift above. Tunable per
/// `plans/wasm-render-caching.md`; 256 keeps memory bounded at
/// ~5 MB while still randomising visible cliques.
pub const TREE_SHAPE_BUCKET_COUNT: u32 = 256;

/// Pixel side of the per-tree atlas surface. Centred at (40, 40),
/// the template fits canopy / shadow / trunk / volume marks (each
/// extending ≤ ~25 px from centre) with margin. Locked Q11.
const TREE_ATLAS_SIZE: u32 = 80;

const TREE_BUCKET_SALT: i32 = 6101;

// ── Per-tile size tiers (battlemap canopy mix) ────────────────
//
// Trees carry no upstream size metadata — every tree tile is just
// an `(x, y)` marked `feature="tree"`. So size variety is derived
// here from a hashed per-tile roll (`TREE_SIZE_SALT`), stable per
// tile and per floor. Three tiers give a believable settlement
// mix where mature canopies clearly dwarf a well (~1.7 tiles) and
// overhang their neighbours, while shrubs stay near the legacy
// size. The scale multiplies every canopy / shadow / trunk /
// volume-mark dimension uniformly, so proportions are preserved.
//
// Effective canopy diameter ≈ 1.25 tiles at `scale = 1.0`:
//   shrub  scale 0.95 → ~1.2 tiles  (35%, ≈ legacy)
//   medium scale 1.35 → ~1.7 tiles  (40%, ≈ well)
//   mature scale 1.90 → ~2.4 tiles  (25%, overhangs)
const TREE_SIZE_SALT: i32 = 9001;

/// Per-tile size tier id ∈ {0 shrub, 1 medium, 2 mature}, weighted
/// 35 % / 40 % / 25 % via a uniform hash roll. Used both as the
/// scale selector and (cast to `u8`) as the sprite-cache
/// `size_class` discriminator so each `(bucket, tier)` caches its
/// own template.
pub(crate) fn size_tier(tx: i32, ty: i32) -> u32 {
    let u = well::hash_unit(tx, ty, TREE_SIZE_SALT);
    if u < 0.35 {
        0
    } else if u < 0.75 {
        1
    } else {
        2
    }
}

/// Uniform scale multiplier applied to all tree dimensions for a
/// tier. Tier 0 is intentionally just under 1.0 so shrubs read a
/// touch smaller than the legacy canopy.
fn tier_scale(tier: u32) -> f64 {
    match tier {
        0 => 0.95,
        1 => 1.35,
        _ => 1.90,
    }
}

/// Per-tier sprite-atlas side. Sized so the scaled canopy / shadow
/// / trunk / volume-mark geometry (plus centre-offset jitter) fits
/// with margin — see `tier_atlas_fits_canopy`. Smaller tiers keep
/// a smaller atlas so the per-render sprite cache stays bounded
/// instead of blanket-growing all buckets to the mature size.
fn tier_atlas(tier: u32) -> u32 {
    match tier {
        0 => 80,
        1 => 112,
        _ => 144,
    }
}

const TREE_TRUNK_FILL: &str = "#4A3320";
const TREE_TRUNK_STROKE_WIDTH: f64 = 0.9;
const TREE_TRUNK_RADIUS: f64 = 0.16 * CELL;
const TREE_TRUNK_OFFSET_Y: f64 = 0.32 * CELL;
const INK: &str = "#000000";

const HUE_SALT: i32 = 1009;
const SAT_SALT: i32 = 2017;
const LIGHT_SALT: i32 = 3041;

const TREE_LOBE_COUNT_SALT: i32 = 8101;
const TREE_CLUSTER_RADIUS_SALT: i32 = 8111;
const TREE_CENTER_X_SALT: i32 = 8123;
const TREE_CENTER_Y_SALT: i32 = 8147;

const CANOPY_SHAPE_SALT: i32 = 4001;
const SHADOW_SHAPE_SALT: i32 = 5003;

fn lobe_count(tx: i32, ty: i32) -> i32 {
    let u = well::hash_unit(tx, ty, TREE_LOBE_COUNT_SALT);
    let n = TREE_CANOPY_LOBE_COUNT_CHOICES.len() as i32;
    let idx = ((u * f64::from(n)) as i32).min(n - 1);
    TREE_CANOPY_LOBE_COUNT_CHOICES[idx as usize]
}

fn cluster_radius(tx: i32, ty: i32, scale: f64) -> f64 {
    let j = well::hash_norm(tx, ty, TREE_CLUSTER_RADIUS_SALT);
    TREE_CANOPY_CLUSTER_RADIUS
        * (1.0 + j * TREE_CANOPY_CLUSTER_RADIUS_JITTER)
        * scale
}

fn center_offset(tx: i32, ty: i32, scale: f64) -> (f64, f64) {
    let dx = well::hash_norm(tx, ty, TREE_CENTER_X_SALT)
        * TREE_CANOPY_CENTER_OFFSET
        * scale;
    let dy = well::hash_norm(tx, ty, TREE_CENTER_Y_SALT)
        * TREE_CANOPY_CENTER_OFFSET
        * scale;
    (dx, dy)
}

fn lobe_circles(
    cx: f64, cy: f64, tx: i32, ty: i32, salt: i32,
    n_lobes: i32, lobe_radius: f64, cluster_r: f64,
) -> Vec<(f64, f64, f64)> {
    let step = 2.0 * PI / f64::from(n_lobes);
    let mut out = Vec::with_capacity(n_lobes as usize);
    for i in 0..n_lobes {
        let a_jit = well::hash_norm(tx, ty, salt + i * 7)
            * TREE_CANOPY_LOBE_ANGLE_JITTER;
        let o_jit = 1.0
            + well::hash_norm(tx, ty, salt + i * 11 + 1)
                * TREE_CANOPY_LOBE_OFFSET_JITTER;
        let r_jit = 1.0
            + well::hash_norm(tx, ty, salt + i * 13 + 2)
                * TREE_CANOPY_LOBE_RADIUS_JITTER;
        let ang = f64::from(i) * step + a_jit;
        let offs = cluster_r * o_jit;
        let lr = lobe_radius * r_jit;
        out.push((cx + ang.cos() * offs, cy + ang.sin() * offs, lr));
    }
    out
}

fn canopy_lobes(
    cx: f64, cy: f64, tx: i32, ty: i32, scale: f64,
) -> Vec<(f64, f64, f64)> {
    lobe_circles(
        cx, cy, tx, ty, CANOPY_SHAPE_SALT,
        lobe_count(tx, ty),
        TREE_CANOPY_LOBE_RADIUS * scale,
        cluster_radius(tx, ty, scale),
    )
}

fn shadow_lobes(
    cx: f64, cy: f64, tx: i32, ty: i32, scale: f64,
) -> Vec<(f64, f64, f64)> {
    lobe_circles(
        cx + TREE_CANOPY_SHADOW_OFFSET * scale,
        cy + TREE_CANOPY_SHADOW_OFFSET * scale,
        tx, ty, SHADOW_SHAPE_SALT,
        lobe_count(tx, ty),
        TREE_CANOPY_SHADOW_LOBE_RADIUS * scale,
        cluster_radius(tx, ty, scale),
    )
}

fn canopy_fill_jitter(tx: i32, ty: i32) -> String {
    let dh = well::hash_norm(tx, ty, HUE_SALT) * TREE_HUE_JITTER_DEG;
    let ds = well::hash_norm(tx, ty, SAT_SALT) * TREE_SAT_JITTER;
    let dl = well::hash_norm(tx, ty, LIGHT_SALT) * TREE_LIGHT_JITTER;
    shift_color_pub(TREE_CANOPY_FILL, dh, ds, dl)
}

#[allow(clippy::too_many_arguments)]
// ── Painter-trait port (Phase 2.14c) ──────────────────────────

/// Painter-trait entry point — Phase 2.14c port (the third of
/// four fixture ports — well / fountain / tree / bush).
///
/// Walks the same per-tile + per-grove geometry as `draw_tree`
/// and dispatches each silhouette through the Painter trait
/// directly — no `begin_group` / `end_group` envelope (fixtures
/// are NO group-opacity per plan §2.14). PNG output stays pixel-
/// equal with the pre-port `paint_fragments` path; only the
/// intermediate SVG-string round-trip disappears.
pub fn paint_tree(
    painter: &mut dyn Painter,
    free_trees: &[(i32, i32)],
    groves: &[Vec<(i32, i32)>],
) {
    if free_trees.is_empty() && groves.is_empty() {
        return;
    }
    for &(tx, ty) in free_trees {
        paint_free_tree(painter, tx, ty);
    }
    for grove in groves {
        if grove.is_empty() {
            continue;
        }
        paint_grove(painter, grove);
    }
}

fn paint_free_tree(painter: &mut dyn Painter, tx: i32, ty: i32) {
    let bucket = bucket_for_tile(tx, ty);
    let tier = size_tier(tx, ty);
    let atlas = tier_atlas(tier);
    // Anchor lands at the literal tile centre — per-anchor
    // jitter that used to shift the canopy origin is now baked
    // into the bucket template's local centre offset, so the
    // sprite blit puts the bucketed silhouette at the right
    // canonical-grid position.
    let cx = ((f64::from(tx) + 0.5) * CELL) as f32;
    let cy = ((f64::from(ty) + 0.5) * CELL) as f32;
    let filter = anchor_hsl_filter(tx, ty);
    // `size_class` doubles as the size-tier cache discriminator so
    // two trees sharing a shape bucket but differing in tier cache
    // (and render) as distinct templates.
    let key = SpriteCacheKey {
        kind: u32::from(FixtureKind::Tree.0),
        variant: bucket,
        size_class: tier as u8,
    };
    let bbox = Rect::new(0.0, 0.0, atlas as f32, atlas as f32);
    painter.push_filter(filter);
    painter.stamp_cached_sprite(
        key,
        bbox,
        cx,
        cy,
        &mut |sub| paint_tree_template(sub, bucket, tier),
    );
    painter.pop_filter();
}

/// Paint one canopy-bucket template onto the per-render atlas
/// surface. Authored at local coordinates with the canopy centred
/// at `(TREE_ATLAS_SIZE / 2, TREE_ATLAS_SIZE / 2)` (plus the
/// bucket's own jitter offset). All geometric inputs are keyed on
/// `bucket` (via `bucket_pos(bucket) → (i32, i32)`), so two trees
/// sharing the same bucket render byte-equal silhouettes.
fn paint_tree_template(painter: &mut dyn Painter, bucket: u32, tier: u32) {
    let (bx, by) = bucket_pos(bucket);
    let scale = tier_scale(tier);
    let local_centre = f64::from(tier_atlas(tier)) / 2.0;
    let (dx, dy) = center_offset(bx, by, scale);
    let cx = local_centre + dx;
    let cy = local_centre + dy;
    let trunk_cx = cx;
    let trunk_cy = cy + TREE_TRUNK_OFFSET_Y * scale;

    // Element order mirrors `tree_fragment_for_tile`: trunk
    // first, then shadow path, then canopy path, then volume
    // marks. Painters composite in document order.
    paint_trunk(painter, trunk_cx, trunk_cy, scale);
    paint_shadow_canopy(
        painter,
        &shadow_lobes(cx, cy, bx, by, scale),
    );
    paint_canopy(
        painter,
        &canopy_lobes(cx, cy, bx, by, scale),
        TREE_CANOPY_FILL,
    );
    paint_crown_tones(painter, cx, cy, bx, by, scale);
    paint_volume_marks(painter, cx, cy, bx, by, scale);
}

/// `(tx, ty) → bucket id ∈ [0, TREE_SHAPE_BUCKET_COUNT)`. Stable
/// per tile, so two renders of the same floor map the same tile
/// to the same bucket — and two tiles that happen to hash to the
/// same bucket render the same silhouette (disguised by the
/// per-anchor HSL filter).
pub(crate) fn bucket_for_tile(tx: i32, ty: i32) -> u32 {
    let u = well::hash_unit(tx, ty, TREE_BUCKET_SALT);
    let n = TREE_SHAPE_BUCKET_COUNT;
    let idx = (u * f64::from(n)) as u32;
    idx.min(n - 1)
}

/// Map a bucket id back to the `(i32, i32)` hash-input pair the
/// shape helpers (`center_offset` / `canopy_lobes` / etc.) consume.
/// Keeps those helpers tile-coordinate-agnostic — they only see a
/// deterministic 2-tuple.
fn bucket_pos(bucket: u32) -> (i32, i32) {
    (bucket as i32, 0)
}

/// Per-anchor HSL shift derived from `(tx, ty)`. Hue rotation
/// dominates (±15°); saturation and lightness multipliers stay
/// within ±5 % / ±4 % of unity. Drives `PainterFilter::HslShift`
/// — see `apply_to_color` for the colour math.
fn anchor_hsl_filter(tx: i32, ty: i32) -> PainterFilter {
    let dh = well::hash_norm(tx, ty, HUE_SALT) * TREE_HUE_JITTER_DEG;
    let ds = well::hash_norm(tx, ty, SAT_SALT) * TREE_SAT_JITTER;
    let dl = well::hash_norm(tx, ty, LIGHT_SALT) * TREE_LIGHT_JITTER;
    PainterFilter::HslShift {
        h_deg: dh as f32,
        s_mul: (1.0 + ds) as f32,
        l_mul: (1.0 + dl) as f32,
    }
}

fn paint_grove(painter: &mut dyn Painter, grove: &[(i32, i32)]) {
    // Anchor = min(grove) by lex (x, y) — same as Python `min`.
    let mut sorted = grove.to_vec();
    sorted.sort_unstable();
    let anchor = sorted[0];

    let mut canopy_all: Vec<(f64, f64, f64)> = Vec::new();
    let mut shadow_all: Vec<(f64, f64, f64)> = Vec::new();
    // Each grove tile keeps its own per-tile size tier, so a fused
    // grove gets natural internal size variation rather than a
    // uniform blob. Groves paint directly (no sprite atlas), so
    // there is no clipping bound on the scaled lobes here.
    for &(tx, ty) in &sorted {
        let scale = tier_scale(size_tier(tx, ty));
        let (dx, dy) = center_offset(tx, ty, scale);
        let cx = (f64::from(tx) + 0.5) * CELL + dx;
        let cy = (f64::from(ty) + 0.5) * CELL + dy;
        canopy_all.extend(canopy_lobes(cx, cy, tx, ty, scale));
        shadow_all.extend(shadow_lobes(cx, cy, tx, ty, scale));
    }
    paint_shadow_canopy(painter, &shadow_all);
    paint_canopy(
        painter,
        &canopy_all,
        &canopy_fill_jitter(anchor.0, anchor.1),
    );
    // Volume marks: one set per tile, in sorted order.
    for &(tx, ty) in &sorted {
        let scale = tier_scale(size_tier(tx, ty));
        let (dx, dy) = center_offset(tx, ty, scale);
        let cx = (f64::from(tx) + 0.5) * CELL + dx;
        let cy = (f64::from(ty) + 0.5) * CELL + dy;
        paint_crown_tones(painter, cx, cy, tx, ty, scale);
        paint_volume_marks(painter, cx, cy, tx, ty, scale);
    }
}

/// A tree older than the others, about (`cx`, `cy`): its roots come out
/// from under a crown of three storeys. For a crown one tile wide; the
/// painter makes it larger, and `pen` makes its lines finer for that.
pub(crate) fn paint_ancient(
    painter: &mut dyn Painter, cx: f64, cy: f64, pen: f32,
) {
    let storey = |n: i32, out: f64, r: f64, salt: i32| -> Vec<(f64, f64, f64)> {
        let mut lobes = lobe_circles(
            cx, cy, salt, 3, CANOPY_SHAPE_SALT, n, r * CELL, out * CELL);
        // No hole in the middle.
        lobes.push((cx, cy, (out + r * 0.3) * CELL));
        lobes
    };
    let outline = |lobes: &[(f64, f64, f64)]| {
        polygon_d_to_path_ops(&union_path_from_lobes_pub(lobes))
    };
    let ink = paint_for_hex(TREE_CANOPY_STROKE);
    let stroke = |width: f32| Stroke {
        width: width * pen, line_cap: LineCap::Round,
        line_join: LineJoin::Round,
    };
    // Its roots, that go into the ground beyond its shade.
    let bark = paint_for_hex(TREE_TRUNK_FILL);
    for i in 0..9 {
        let a = PI * 2.0 * f64::from(i) / 9.0
            + well::hash_norm(i, 5, ROOT_SALT) * 0.25;
        let bend = well::hash_norm(i, 9, ROOT_SALT) * 0.35;
        let long = 0.56 + 0.05 * well::hash_norm(i, 13, ROOT_SALT);
        let at = |far: f64, a: f64| {
            ((cx + a.cos() * far * CELL) as f32,
             (cy + a.sin() * far * CELL) as f32)
        };
        let mut path = PathOps::new();
        let (from, by, tip) = (at(0.30, a - 0.13), at(0.45, a + bend * 0.3 - 0.06),
                               at(long, a + bend));
        let (back, end) = (at(0.45, a + bend * 0.3 + 0.08), at(0.30, a + 0.13));
        path.move_to(Vec2::new(from.0, from.1));
        for p in [by, tip, back, end] {
            path.line_to(Vec2::new(p.0, p.1));
        }
        path.close();
        painter.fill_path(&path, &bark, FillRule::Winding);
        painter.stroke_path(&path, &ink, &stroke(0.9));
    }
    let crown = storey(13, 0.34, 0.115, 1);
    let shade: Vec<_> = crown.iter()
        .map(|&(x, y, r)| (x + 0.05 * CELL, y + 0.06 * CELL, r)).collect();
    painter.fill_path(&outline(&shade),
                      &Paint::solid(ANCIENT_SHADE), FillRule::Winding);
    let toned = !painter.set_broad(false);
    for (lobes, fill) in [
        (crown, ANCIENT[0]), (storey(9, 0.22, 0.105, 2), ANCIENT[1]),
        (storey(5, 0.10, 0.085, 4), ANCIENT[2]),
    ] {
        // Each storey throws its shade on the one below.
        let under: Vec<_> = lobes.iter()
            .map(|&(x, y, r)| (x + 0.022 * CELL, y + 0.028 * CELL, r)).collect();
        painter.fill_path(&outline(&under), &Paint::solid(CROWN_DARK),
                          FillRule::Winding);
        let path = outline(&lobes);
        painter.fill_path(&path, &paint_for_hex(fill), FillRule::Winding);
        painter.stroke_path(&path, &ink, &stroke(1.3));
        if toned {
            let ring = &lobes[..lobes.len() - 1];
            for (by, size, tone) in [(0.24, 0.62, CROWN_DARK),
                                     (-0.26, 0.58, CROWN_LIGHT),
                                     (-0.34, 0.32, CROWN_LIGHT)] {
                for &(x, y, r) in ring {
                    let r2 = (r * size) as f32;
                    painter.fill_ellipse(
                        (x + by * r) as f32, (y + by * r) as f32, r2, r2,
                        &Paint::solid(tone));
                }
            }
        }
        for (i, &(x, y, r)) in lobes.iter().enumerate().step_by(2) {
            let a0 = well::hash_norm(i as i32, 21, ROOT_SALT) * PI;
            painter.stroke_path(&arc_path_ops(x, y, r * 0.55, a0, a0 + 1.3),
                                &ink, &stroke(0.7));
        }
    }
}

/// A palm from above, one tile wide: long leaves that arch away from the
/// trunk, cut into fingers on both sides.
pub(crate) fn paint_palm(
    painter: &mut dyn Painter, cx: f64, cy: f64, pen: f32,
) {
    const LEAVES: i32 = 9;
    let ink = paint_for_hex(TREE_CANOPY_STROKE);
    let leaf = |i: i32, shift: (f64, f64)| -> (PathOps, PathOps) {
        let turn = PI * 2.0 * f64::from(i) / f64::from(LEAVES)
            + well::hash_norm(i, 3, ROOT_SALT) * 0.16;
        let long = 0.46 + 0.05 * well::hash_norm(i, 7, ROOT_SALT);
        let bend = 0.42 + 0.12 * well::hash_norm(i, 11, ROOT_SALT);
        // Along its rib, `t` of the way, and `off` to a side of it.
        let at = |t: f64, off: f64| {
            let (a, r) = (turn + bend * t * t, long * t);
            let (s, c) = a.sin_cos();
            Vec2::new((cx + (r * c - off * s + shift.0) * CELL) as f32,
                      (cy + (r * s + off * c + shift.1) * CELL) as f32)
        };
        let wide = |t: f64| 0.105 * (PI * t.powf(0.8)).sin().max(0.0);
        let mut edge = PathOps::new();
        edge.move_to(at(0.05, 0.0));
        for side in [1.0, -1.0] {
            for k in 1..8 {
                let k = if side > 0.0 { k } else { 8 - k };
                let t = f64::from(k) / 8.0;
                // A finger, and the cut after it, that both point outwards.
                let (tip, cut) = (at(t + 0.07, side * wide(t)),
                                  at(t + 0.02, side * wide(t) * 0.45));
                let (a, b) = if side > 0.0 { (tip, cut) } else { (cut, tip) };
                edge.line_to(a);
                edge.line_to(b);
            }
            if side > 0.0 {
                edge.line_to(at(1.06, 0.0));
            }
        }
        edge.close();
        let mut rib = PathOps::new();
        rib.move_to(at(0.05, 0.0));
        for k in 1..=5 {
            rib.line_to(at(f64::from(k) * 0.19, 0.0));
        }
        (edge, rib)
    };
    let stroke = |width: f32| Stroke {
        width: width * pen, line_cap: LineCap::Round,
        line_join: LineJoin::Round,
    };
    let mut shade = PathOps::new();
    for i in 0..LEAVES {
        shade.ops.extend(leaf(i, (0.06, 0.07)).0.ops);
    }
    painter.fill_path(&shade, &Paint::solid(PALM_SHADE), FillRule::Winding);
    // Every other one lies lower.
    for (first, fill) in [(1, ANCIENT[0]), (0, "#9DBB7E")] {
        for i in (first..LEAVES).step_by(2) {
            let (edge, rib) = leaf(i, (0.0, 0.0));
            painter.fill_path(&edge, &paint_for_hex(fill), FillRule::Winding);
            painter.stroke_path(&edge, &ink, &stroke(0.8));
            painter.stroke_path(&rib, &ink, &stroke(0.6));
        }
    }
    let r = 0.055 * CELL;
    let heart = ellipse_path_ops_1(cx, cy, r, r);
    painter.fill_path(&heart, &paint_for_hex(TREE_TRUNK_FILL),
                      FillRule::Winding);
    painter.stroke_path(&heart, &ink, &stroke(0.9));
}

const PALM_SHADE: Color = Color::rgba(0x3A, 0x34, 0x2C, 0.28);
const ROOT_SALT: i32 = 7319;
/// The storeys of an ancient crown, from the lowest.
const ANCIENT: [&str; 3] = ["#7F9C6B", "#93B07C", "#A9C48E"];
const ANCIENT_SHADE: Color = Color::rgba(0x4A, 0x5E, 0x36, 0.55);

fn paint_trunk(
    painter: &mut dyn Painter, trunk_cx: f64, trunk_cy: f64, scale: f64,
) {
    // `<circle ... cx=":.1" cy=":.1" r=":.1" fill stroke
    // stroke-width=":.1"/>`. Mirror the legacy `paint_circle`'s
    // KAPPA-cubic ellipse path at `:.1` precision.
    let trunk_r = TREE_TRUNK_RADIUS * scale;
    let path = ellipse_path_ops_1(trunk_cx, trunk_cy, trunk_r, trunk_r);
    let trunk_fill = paint_for_hex(TREE_TRUNK_FILL);
    let ink = paint_for_hex(INK);
    let stroke = Stroke {
        width: round_legacy_1(TREE_TRUNK_STROKE_WIDTH),
        line_cap: LineCap::Butt,
        line_join: LineJoin::Miter,
    };
    painter.fill_path(&path, &trunk_fill, FillRule::Winding);
    painter.stroke_path(&path, &ink, &stroke);
}

fn paint_shadow_canopy(
    painter: &mut dyn Painter,
    lobes: &[(f64, f64, f64)],
) {
    // `<path d="M…L…L…Z M…L…L…Z…" fill stroke="none"/>` at
    // `:.1` precision. `polygon_to_svg_path` (in bush.rs) emits
    // one M…L…L…Z subpath per polygon ring; we re-parse the
    // string into PathOps so the segment sequence matches what
    // `parse_path_d` builds on the legacy path.
    let d = union_path_from_lobes_pub(lobes);
    if d.is_empty() {
        return;
    }
    let path = polygon_d_to_path_ops(&d);
    if path.is_empty() {
        return;
    }
    let fill = paint_for_hex(TREE_CANOPY_SHADOW_FILL);
    painter.fill_path(&path, &fill, FillRule::Winding);
}

fn paint_canopy(
    painter: &mut dyn Painter,
    lobes: &[(f64, f64, f64)],
    fill_hex: &str,
) {
    // `<path d="M…L…L…Z M…L…L…Z…" fill stroke
    // stroke-width=":.1" stroke-opacity=":.2"/>` at `:.1`
    // precision. `stroke-opacity` is ignored by `paint_for`
    // (only group opacity is applied; tree's group has none).
    let d = union_path_from_lobes_pub(lobes);
    if d.is_empty() {
        return;
    }
    let path = polygon_d_to_path_ops(&d);
    if path.is_empty() {
        return;
    }
    let fill = paint_for_hex(fill_hex);
    let stroke_paint = paint_for_hex(TREE_CANOPY_STROKE);
    let stroke = Stroke {
        width: round_legacy_1(TREE_CANOPY_STROKE_WIDTH),
        line_cap: LineCap::Butt,
        line_join: LineJoin::Miter,
    };
    painter.fill_path(&path, &fill, FillRule::Winding);
    painter.stroke_path(&path, &stroke_paint, &stroke);
}

/// The tones of a crown in water colours: every lobe is dark on the side
/// away from the light, and has a pale spot towards it. They stay within
/// the lobe, so nothing has to be cut. Printed in ink there are none.
fn paint_crown_tones(
    painter: &mut dyn Painter,
    cx: f64, cy: f64, tx: i32, ty: i32, scale: f64,
) {
    if painter.set_broad(false) {
        return;
    }
    let dark = Paint::solid(CROWN_DARK);
    let light = Paint::solid(CROWN_LIGHT);
    let lobes = canopy_lobes(cx, cy, tx, ty, scale);
    let mut spots = |by: f64, size: f64, paint: &Paint| {
        for &(x, y, r) in &lobes {
            let r2 = (r * size) as f32;
            painter.fill_ellipse((x + by * r) as f32, (y + by * r) as f32, r2, r2, paint);
        }
    };
    spots(0.24, 0.62, &dark);
    spots(-0.26, 0.60, &light);
    spots(-0.34, 0.34, &light);
}

fn paint_volume_marks(
    painter: &mut dyn Painter,
    cx: f64, cy: f64, tx: i32, ty: i32, scale: f64,
) {
    // One stroke_path per arc. `stroke-dasharray` /
    // `stroke-opacity` from the legacy `<path>` are ignored by
    // `transform/png` (see module docs). `stroke-linecap=round`
    // IS honoured by `stroke_for`.
    let arcs = volume_arc_shapes(
        cx, cy, tx, ty, TREE_VOLUME_SALT,
        TREE_VOLUME_MARK_COUNT,
        TREE_VOLUME_MARK_AREA_RADIUS * scale,
        TREE_VOLUME_MARK_RADIUS_MIN * scale,
        TREE_VOLUME_MARK_RADIUS_MAX * scale,
        TREE_VOLUME_MARK_SWEEP_MIN,
        TREE_VOLUME_MARK_SWEEP_MAX,
    );
    let stroke_paint = paint_for_hex(TREE_CANOPY_STROKE);
    let stroke = Stroke {
        width: round_legacy_2(TREE_VOLUME_STROKE_WIDTH),
        line_cap: LineCap::Round,
        line_join: LineJoin::Miter,
    };
    for arc in arcs {
        let path = arc_path_ops(arc.cx, arc.cy, arc.r, arc.a0, arc.a1);
        painter.stroke_path(&path, &stroke_paint, &stroke);
    }
}

/// Per-arc record. Mirrors `well::ArcShape` / fountain's
/// `ArcShape` in shape; duplicated locally because the well
/// version is private and the fountain copy is module-local too.
#[derive(Clone, Copy, Debug, PartialEq)]
struct ArcShape {
    cx: f64,
    cy: f64,
    r: f64,
    a0: f64,
    a1: f64,
}

#[allow(clippy::too_many_arguments)]
fn volume_arc_shapes(
    cx: f64, cy: f64,
    tx: i32, ty: i32, salt: i32,
    n_marks: i32,
    area_radius: f64,
    mark_radius_min: f64, mark_radius_max: f64,
    sweep_min: f64, sweep_max: f64,
) -> Vec<ArcShape> {
    let mut out = Vec::with_capacity(n_marks as usize);
    for i in 0..n_marks {
        let u = well::hash_unit(tx, ty, salt + i * 17 + 3);
        let ang = well::hash_norm(tx, ty, salt + i * 19 + 5) * PI;
        let r_pos = area_radius * u.sqrt();
        let mx = cx + ang.cos() * r_pos;
        let my = cy + ang.sin() * r_pos;
        let u_r = well::hash_unit(tx, ty, salt + i * 23 + 7);
        let mr =
            mark_radius_min + (mark_radius_max - mark_radius_min) * u_r;
        let sweep_start =
            well::hash_norm(tx, ty, salt + i * 29 + 11) * PI;
        let u_sw = well::hash_unit(tx, ty, salt + i * 31 + 13);
        let sweep_len = sweep_min + (sweep_max - sweep_min) * u_sw;
        out.push(ArcShape {
            cx: mx,
            cy: my,
            r: mr,
            a0: sweep_start,
            a1: sweep_start + sweep_len,
        });
    }
    out
}

// ── Path-op builders mirroring fragment.rs / path_parser.rs ──

const KAPPA: f32 = 0.552_284_8;

/// KAPPA-cubic ellipse path matching `fragment.rs::ellipse_path`
/// at `:.1` precision (matches `<circle r=":.1">`).
fn ellipse_path_ops_1(cx: f64, cy: f64, rx: f64, ry: f64) -> PathOps {
    let cx = round_legacy_1(cx);
    let cy = round_legacy_1(cy);
    let rx = round_legacy_1(rx);
    let ry = round_legacy_1(ry);
    let ox = rx * KAPPA;
    let oy = ry * KAPPA;
    let mut p = PathOps::with_capacity(6);
    p.move_to(Vec2::new(cx + rx, cy));
    p.cubic_to(
        Vec2::new(cx + rx, cy + oy),
        Vec2::new(cx + ox, cy + ry),
        Vec2::new(cx, cy + ry),
    );
    p.cubic_to(
        Vec2::new(cx - ox, cy + ry),
        Vec2::new(cx - rx, cy + oy),
        Vec2::new(cx - rx, cy),
    );
    p.cubic_to(
        Vec2::new(cx - rx, cy - oy),
        Vec2::new(cx - ox, cy - ry),
        Vec2::new(cx, cy - ry),
    );
    p.cubic_to(
        Vec2::new(cx + ox, cy - ry),
        Vec2::new(cx + rx, cy - oy),
        Vec2::new(cx + rx, cy),
    );
    p.close();
    p
}

/// Open ripple arc: `M sx,sy A r,r 0 large sweep ex,ey` at
/// `:.1` precision. Mirrors `well::arc_path` plus the cubic
/// approximation in `path_parser::append_arc`.
fn arc_path_ops(cx: f64, cy: f64, r: f64, a0: f64, a1: f64) -> PathOps {
    let sx = round_legacy_1(cx + a0.cos() * r);
    let sy = round_legacy_1(cy + a0.sin() * r);
    let ex = round_legacy_1(cx + a1.cos() * r);
    let ey = round_legacy_1(cy + a1.sin() * r);
    let r_f = round_legacy_1(r);
    let sweep_len = a1 - a0;
    let large = sweep_len.abs() > PI;
    let sweep = sweep_len >= 0.0;

    let mut p = PathOps::new();
    p.move_to(Vec2::new(sx, sy));
    append_arc_to_path_ops(&mut p, (sx, sy), r_f, large, sweep, ex, ey);
    p
}

/// Re-parse a `M{x:.1},{y:.1} L{x:.1},{y:.1} … Z M…Z` polygon
/// path into PathOps. Mirrors what `parse_path_d` does on the
/// legacy PNG path for the canopy / shadow `<path>` strings
/// emitted by `bush::polygon_to_svg_path`. Multi-subpath safe
/// (each new `M` starts a fresh subpath).
fn polygon_d_to_path_ops(d: &str) -> PathOps {
    let mut p = PathOps::new();
    let mut tokens = d.split_whitespace();
    while let Some(tok) = tokens.next() {
        let first = match tok.chars().next() {
            Some(c) => c,
            None => continue,
        };
        match first {
            'M' => {
                if let Some((x, y)) = parse_xy_after(tok, 'M') {
                    p.move_to(Vec2::new(x, y));
                }
            }
            'L' => {
                if let Some((x, y)) = parse_xy_after(tok, 'L') {
                    p.line_to(Vec2::new(x, y));
                }
            }
            'Z' | 'z' => {
                p.close();
            }
            _ => {}
        }
    }
    p
}

fn parse_xy_after(tok: &str, letter: char) -> Option<(f32, f32)> {
    let rest = tok.strip_prefix(letter)?;
    let comma = rest.find(',')?;
    let x: f32 = rest[..comma].trim().parse().ok()?;
    let y: f32 = rest[comma + 1..].trim().parse().ok()?;
    Some((x, y))
}

/// Append cubic-bezier segments approximating an SVG circular
/// arc to `path`. Mirrors `transform/png/path_parser::append_arc`
/// exactly (same +90° perpendicular sign convention, same chord-
/// fits-radius scaling, same ≤90° split + tan-based control
/// magnitude). NHC only emits circular arcs (rx == ry, no x-axis
/// rotation), the path_parser's hot path.
fn append_arc_to_path_ops(
    path: &mut PathOps,
    start: (f32, f32),
    r: f32,
    large: bool,
    sweep: bool,
    end_x: f32,
    end_y: f32,
) {
    use std::f32::consts::{FRAC_PI_2, PI as PI_F32};
    let (x1, y1) = start;
    if r <= 0.0 {
        path.line_to(Vec2::new(end_x, end_y));
        return;
    }
    let dx = end_x - x1;
    let dy = end_y - y1;
    let chord = (dx * dx + dy * dy).sqrt();
    if chord < 1e-6 {
        return;
    }
    let r = r.max(chord * 0.5);
    let h_sq = r * r - (chord * 0.5).powi(2);
    let h = if h_sq > 0.0 { h_sq.sqrt() } else { 0.0 };
    let perp_x = -dy / chord;
    let perp_y = dx / chord;
    let sign = if large == sweep { -1.0 } else { 1.0 };
    let mid_x = (x1 + end_x) * 0.5;
    let mid_y = (y1 + end_y) * 0.5;
    let cx = mid_x + sign * h * perp_x;
    let cy = mid_y + sign * h * perp_y;
    let a1 = (y1 - cy).atan2(x1 - cx);
    let a2 = (end_y - cy).atan2(end_x - cx);
    let mut delta = a2 - a1;
    if sweep && delta < 0.0 {
        delta += 2.0 * PI_F32;
    } else if !sweep && delta > 0.0 {
        delta -= 2.0 * PI_F32;
    }
    let n = ((delta.abs() / FRAC_PI_2).ceil() as usize).max(1);
    let seg = delta / n as f32;
    let alpha = (4.0 / 3.0) * (seg * 0.25).tan();
    for i in 0..n {
        let a = a1 + seg * i as f32;
        let b = a1 + seg * (i + 1) as f32;
        let cos_a = a.cos();
        let sin_a = a.sin();
        let cos_b = b.cos();
        let sin_b = b.sin();
        let p1x = cx + r * cos_a - r * alpha * sin_a;
        let p1y = cy + r * sin_a + r * alpha * cos_a;
        let p2x = cx + r * cos_b + r * alpha * sin_b;
        let p2y = cy + r * sin_b - r * alpha * cos_b;
        let p3x = cx + r * cos_b;
        let p3y = cy + r * sin_b;
        path.cubic_to(
            Vec2::new(p1x, p1y),
            Vec2::new(p2x, p2y),
            Vec2::new(p3x, p3y),
        );
    }
}

/// Mirror the legacy `{:.1}` truncation + reparse for `:.1`
/// elements (canopy / shadow / trunk / volume-mark arcs).
fn round_legacy_1(v: f64) -> f32 {
    let s = format!("{:.1}", v);
    s.parse::<f64>().unwrap_or(v) as f32
}

/// Mirror the legacy `{:.2}` truncation + reparse for `:.2`
/// elements (volume-mark stroke-width).
fn round_legacy_2(v: f64) -> f32 {
    let s = format!("{:.2}", v);
    s.parse::<f64>().unwrap_or(v) as f32
}

fn parse_hex_rgb(s: &str) -> (u8, u8, u8) {
    s.strip_prefix('#')
        .filter(|t| t.len() == 6)
        .and_then(|t| {
            let r = u8::from_str_radix(&t[0..2], 16).ok()?;
            let g = u8::from_str_radix(&t[2..4], 16).ok()?;
            let b = u8::from_str_radix(&t[4..6], 16).ok()?;
            Some((r, g, b))
        })
        .unwrap_or((0, 0, 0))
}

fn paint_for_hex(hex: &str) -> Paint {
    let (r, g, b) = parse_hex_rgb(hex);
    Paint::solid(Color::rgb(r, g, b))
}

#[cfg(test)]
mod tests {
    use super::*;
    // ── Painter-path tests ─────────────────────────────────────

    use crate::painter::test_util::{MockPainter, PainterCall};
    use crate::painter::{
        FillRule as PFillRule, Paint as PPaint, Painter as PainterTrait,
        PathOps as PPathOps, Rect as PRect, Stroke as PStroke,
        Vec2 as PVec2,
    };

    /// Records every Painter call. Modelled on the well + fountain
    /// port CaptureCalls fixtures.
    #[derive(Debug, Default)]
    struct CaptureCalls {
        calls: Vec<Call>,
        group_depth: i32,
        max_group_depth: i32,
    }

    #[derive(Debug, Clone, PartialEq)]
    enum Call {
        FillRect(i32, i32, i32, i32),
        StrokeRect(i32, i32, i32, i32),
        FillPath(usize, i32, i32),
        StrokePath(usize, i32, i32),
        BeginGroup(u32),
        EndGroup,
        Stamp(u32, u8),
    }

    fn first_move_to(path: &PPathOps) -> (i32, i32) {
        for op in &path.ops {
            if let crate::painter::PathOp::MoveTo(v) = op {
                return (
                    (v.x * 10.0).round() as i32,
                    (v.y * 10.0).round() as i32,
                );
            }
        }
        (0, 0)
    }

    impl PainterTrait for CaptureCalls {
        fn fill_rect(&mut self, rect: PRect, _: &PPaint) {
            self.calls.push(Call::FillRect(
                (rect.x * 100.0).round() as i32,
                (rect.y * 100.0).round() as i32,
                (rect.w * 100.0).round() as i32,
                (rect.h * 100.0).round() as i32,
            ));
        }
        fn stroke_rect(&mut self, rect: PRect, _: &PPaint, _: &PStroke) {
            self.calls.push(Call::StrokeRect(
                (rect.x * 100.0).round() as i32,
                (rect.y * 100.0).round() as i32,
                (rect.w * 100.0).round() as i32,
                (rect.h * 100.0).round() as i32,
            ));
        }
        fn fill_circle(&mut self, _: f32, _: f32, _: f32, _: &PPaint) {}
        fn fill_ellipse(
            &mut self, _: f32, _: f32, _: f32, _: f32, _: &PPaint,
        ) {
        }
        fn fill_polygon(
            &mut self, _: &[PVec2], _: &PPaint, _: PFillRule,
        ) {
        }
        fn stroke_polyline(
            &mut self, _: &[PVec2], _: &PPaint, _: &PStroke,
        ) {
        }
        fn fill_path(&mut self, path: &PPathOps, _: &PPaint, _: PFillRule) {
            let (mx, my) = first_move_to(path);
            self.calls.push(Call::FillPath(path.ops.len(), mx, my));
        }
        fn stroke_path(&mut self, path: &PPathOps, _: &PPaint, _: &PStroke) {
            let (mx, my) = first_move_to(path);
            self.calls.push(Call::StrokePath(path.ops.len(), mx, my));
        }
        fn begin_group(&mut self, opacity: f32) {
            self.group_depth += 1;
            if self.group_depth > self.max_group_depth {
                self.max_group_depth = self.group_depth;
            }
            self.calls.push(Call::BeginGroup(
                (opacity * 100.0).round() as u32,
            ));
        }
        fn end_group(&mut self) {
            self.group_depth -= 1;
            self.calls.push(Call::EndGroup);
        }
        fn push_clip(&mut self, _: &PPathOps, _: PFillRule) {}
        fn pop_clip(&mut self) {}
        fn push_transform(&mut self, _: crate::painter::Transform) {}
        fn pop_transform(&mut self) {}
        fn stamp_cached_sprite(&mut self, key: crate::painter::SpriteCacheKey, _: PRect, _: f32, _: f32, builder: &mut dyn FnMut(&mut dyn PainterTrait)) {
            self.calls.push(Call::Stamp(key.variant, key.size_class));
            builder(self);
        }
    }

    impl CaptureCalls {
        fn fill_rect_count(&self) -> usize {
            self.calls
                .iter()
                .filter(|c| matches!(c, Call::FillRect(_, _, _, _)))
                .count()
        }
        fn stroke_rect_count(&self) -> usize {
            self.calls
                .iter()
                .filter(|c| matches!(c, Call::StrokeRect(_, _, _, _)))
                .count()
        }
        fn fill_path_count(&self) -> usize {
            self.calls
                .iter()
                .filter(|c| matches!(c, Call::FillPath(_, _, _)))
                .count()
        }
        fn stroke_path_count(&self) -> usize {
            self.calls
                .iter()
                .filter(|c| matches!(c, Call::StrokePath(_, _, _)))
                .count()
        }
        fn group_count(&self) -> usize {
            self.calls
                .iter()
                .filter(|c| matches!(c, Call::BeginGroup(_)))
                .count()
        }
    }

    #[test]
    fn paint_empty_emits_no_calls() {
        let mut painter = CaptureCalls::default();
        paint_tree(&mut painter, &[], &[]);
        assert!(painter.calls.is_empty());
    }

    /// Fixtures are NO group-opacity per plan §2.14 —
    /// `paint_tree` MUST NOT open / close any group envelope
    /// for free trees OR groves.
    #[test]
    fn paint_emits_no_group_envelope() {
        // Free tree.
        let mut a = CaptureCalls::default();
        paint_tree(&mut a, &[(2, 3)], &[]);
        assert_eq!(a.group_count(), 0, "free tree must not begin_group");
        assert_eq!(a.group_depth, 0);
        assert_eq!(a.max_group_depth, 0);

        // Grove.
        let mut b = CaptureCalls::default();
        let grove: Vec<(i32, i32)> = vec![(0, 0), (1, 0), (2, 0)];
        paint_tree(&mut b, &[], &[grove]);
        assert_eq!(b.group_count(), 0, "grove must not begin_group");
        assert_eq!(b.group_depth, 0);
        assert_eq!(b.max_group_depth, 0);
    }

    /// Free tree paints (in order): trunk fill+stroke, shadow
    /// fill, canopy fill+stroke, then N volume-mark strokes. NO
    /// rects.
    #[test]
    fn paint_free_tree_uses_only_paths() {
        let mut painter = CaptureCalls::default();
        paint_tree(&mut painter, &[(2, 3)], &[]);
        assert_eq!(painter.fill_rect_count(), 0);
        assert_eq!(painter.stroke_rect_count(), 0);
        // fills: trunk + shadow + canopy = 3.
        assert_eq!(painter.fill_path_count(), 3);
        // strokes: trunk + canopy + N volume marks.
        assert_eq!(
            painter.stroke_path_count(),
            2 + TREE_VOLUME_MARK_COUNT as usize,
        );
    }

    /// The light and the shade of a crown, but not on paper.
    #[test]
    fn a_crown_has_tones_only_in_colour() {
        use crate::painter::ink::InkPainter;
        let ellipses = |ink: bool| {
            let mut p = MockPainter::default();
            if ink {
                paint_tree(&mut InkPainter::new(&mut p), &[(2, 3)], &[]);
            } else {
                paint_tree(&mut InkPainter::soft(&mut p), &[(2, 3)], &[]);
            }
            p.calls.iter().filter(|c| matches!(c, PainterCall::FillEllipse(..))).count()
        };
        assert_eq!(ellipses(true), 0);
        assert!(ellipses(false) >= 18);
    }

    /// Groves drop the trunk: shadow fill + canopy fill+stroke +
    /// N*tile_count volume marks. NO rects.
    #[test]
    fn paint_grove_drops_trunk() {
        let grove: Vec<(i32, i32)> = vec![(0, 0), (1, 0), (2, 0)];
        let n_tiles = grove.len();
        let mut painter = CaptureCalls::default();
        paint_tree(&mut painter, &[], &[grove]);
        assert_eq!(painter.fill_rect_count(), 0);
        assert_eq!(painter.stroke_rect_count(), 0);
        // fills: shadow + canopy = 2 (no trunks).
        assert_eq!(painter.fill_path_count(), 2);
        // strokes: canopy + per-tile volume marks.
        assert_eq!(
            painter.stroke_path_count(),
            1 + n_tiles * (TREE_VOLUME_MARK_COUNT as usize),
        );
    }

    /// Painter-path determinism for both free trees and groves.
    #[test]
    fn paint_deterministic_for_same_input() {
        let trees = vec![(5, 7)];
        let groves: Vec<Vec<(i32, i32)>> =
            vec![vec![(1, 1), (1, 2), (1, 3)]];

        let mut a = CaptureCalls::default();
        let mut b = CaptureCalls::default();
        paint_tree(&mut a, &trees, &groves);
        paint_tree(&mut b, &trees, &groves);
        assert_eq!(a.calls, b.calls);
    }

    /// Different positions drive different hash streams, so the
    /// call sequence differs for free trees.
    #[test]
    fn paint_position_sensitive_free_tree() {
        let mut a = CaptureCalls::default();
        let mut b = CaptureCalls::default();
        paint_tree(&mut a, &[(5, 7)], &[]);
        paint_tree(&mut b, &[(99, 99)], &[]);
        assert_ne!(a.calls, b.calls);
    }

    /// Multi-tile / multi-grove input emits per-stamp call
    /// sequences in order.
    #[test]
    fn paint_emits_one_stamp_per_tree_then_per_grove() {
        let trees = vec![(0, 0), (3, 3)];
        let groves: Vec<Vec<(i32, i32)>> = vec![
            vec![(5, 5), (6, 5), (7, 5)],
            vec![(10, 10), (11, 10), (12, 10), (13, 10)],
        ];
        let mut painter = CaptureCalls::default();
        paint_tree(&mut painter, &trees, &groves);

        let n_tree = trees.len();
        let n_grove_tiles: usize =
            groves.iter().map(|g| g.len()).sum();
        // fills: 3 per free tree (trunk+shadow+canopy) + 2 per
        // grove (shadow+canopy).
        assert_eq!(
            painter.fill_path_count(),
            3 * n_tree + 2 * groves.len(),
        );
        // strokes: 2 per free tree + N*tile marks +
        //          1 per grove + N*per-tile marks for grove.
        let marks = TREE_VOLUME_MARK_COUNT as usize;
        let expected_strokes = n_tree * (2 + marks)
            + groves.len()
            + n_grove_tiles * marks;
        assert_eq!(painter.stroke_path_count(), expected_strokes);
    }

    /// Empty grove inside `groves` is silently skipped.
    #[test]
    fn paint_skips_empty_grove() {
        let groves: Vec<Vec<(i32, i32)>> = vec![vec![]];
        let mut painter = CaptureCalls::default();
        paint_tree(&mut painter, &[], &groves);
        assert!(painter.calls.is_empty());
    }

    /// Bucket id always falls in `[0, TREE_SHAPE_BUCKET_COUNT)`.
    #[test]
    fn bucket_for_tile_stays_in_range() {
        for tx in -40..40 {
            for ty in -40..40 {
                let b = bucket_for_tile(tx, ty);
                assert!(
                    b < TREE_SHAPE_BUCKET_COUNT,
                    "bucket {b} out of range for ({tx}, {ty})",
                );
            }
        }
    }

    // ── Size-tier tests ───────────────────────────────────────

    /// Worst-case painted extent from the canopy centre, covering
    /// canopy + shadow lobes, the trunk, and the volume-mark area.
    /// Used to prove the per-tier atlas never clips the silhouette.
    fn max_extent_from_center(bx: i32, by: i32, scale: f64) -> f64 {
        let mut e = 0.0_f64;
        for &(x, y, r) in &canopy_lobes(0.0, 0.0, bx, by, scale) {
            e = e.max((x * x + y * y).sqrt() + r);
        }
        for &(x, y, r) in &shadow_lobes(0.0, 0.0, bx, by, scale) {
            e = e.max((x * x + y * y).sqrt() + r);
        }
        e = e.max((TREE_TRUNK_OFFSET_Y + TREE_TRUNK_RADIUS) * scale);
        e = e.max(
            (TREE_VOLUME_MARK_AREA_RADIUS + TREE_VOLUME_MARK_RADIUS_MAX)
                * scale,
        );
        e
    }

    /// Tier id always lands in {0, 1, 2}.
    #[test]
    fn size_tier_stays_in_range() {
        for tx in -40..40 {
            for ty in -40..40 {
                assert!(size_tier(tx, ty) < 3);
            }
        }
    }

    /// Tier is a stable function of the tile — same input, same
    /// tier across calls (per-floor determinism).
    #[test]
    fn size_tier_deterministic() {
        for &(tx, ty) in &[(0, 0), (5, 7), (99, 12), (-3, 8)] {
            assert_eq!(size_tier(tx, ty), size_tier(tx, ty));
        }
    }

    /// Over a large tile field the tier mix tracks the intended
    /// 35 % / 40 % / 25 % weighting (loose bounds — the hash is
    /// uniform but not perfectly balanced on a finite grid).
    #[test]
    fn size_tier_distribution_roughly_weighted() {
        let mut counts = [0usize; 3];
        let span = 120;
        for tx in 0..span {
            for ty in 0..span {
                counts[size_tier(tx, ty) as usize] += 1;
            }
        }
        let total = (span * span) as f64;
        let f0 = counts[0] as f64 / total;
        let f1 = counts[1] as f64 / total;
        let f2 = counts[2] as f64 / total;
        assert!((0.30..0.40).contains(&f0), "shrub frac {f0:.3}");
        assert!((0.35..0.45).contains(&f1), "medium frac {f1:.3}");
        assert!((0.20..0.30).contains(&f2), "mature frac {f2:.3}");
    }

    /// A mature canopy clearly dwarfs a shrub on the same tile.
    #[test]
    fn mature_canopy_extends_beyond_shrub() {
        for &(tx, ty) in &[(3, 4), (10, 2), (7, 19), (1, 1)] {
            let shrub = max_extent_from_center(tx, ty, tier_scale(0));
            let mature = max_extent_from_center(tx, ty, tier_scale(2));
            assert!(
                mature > shrub * 1.5,
                "mature {mature:.2} should dwarf shrub {shrub:.2}",
            );
        }
    }

    /// Each tier's atlas is big enough that the scaled silhouette
    /// (plus centre-offset jitter) never clips against the sprite
    /// boundary, for every shape bucket.
    #[test]
    fn tier_atlas_fits_canopy() {
        for tier in 0..3u32 {
            let scale = tier_scale(tier);
            let half = f64::from(tier_atlas(tier)) / 2.0;
            for bucket in 0..TREE_SHAPE_BUCKET_COUNT {
                let (bx, by) = bucket_pos(bucket);
                let (dx, dy) = center_offset(bx, by, scale);
                let co = (dx * dx + dy * dy).sqrt();
                let need = co + max_extent_from_center(bx, by, scale);
                assert!(
                    need <= half,
                    "tier {tier} bucket {bucket}: extent {need:.2} \
                     exceeds atlas half {half:.2}",
                );
            }
        }
    }

    /// A free tree stamps a sprite keyed on BOTH its shape bucket
    /// (variant) and size tier (size_class), so tier participates
    /// in the cache key.
    #[test]
    fn free_tree_stamp_encodes_bucket_and_tier() {
        let (tx, ty) = (5, 7);
        let mut p = CaptureCalls::default();
        paint_tree(&mut p, &[(tx, ty)], &[]);
        let stamp = p
            .calls
            .iter()
            .find_map(|c| match c {
                Call::Stamp(v, s) => Some((*v, *s)),
                _ => None,
            })
            .expect("free tree must stamp a sprite");
        assert_eq!(
            stamp,
            (bucket_for_tile(tx, ty), size_tier(tx, ty) as u8),
        );
    }

    /// A bucket template is a pure function of the bucket id.
    #[test]
    fn tree_template_deterministic_per_bucket() {
        let mut a = CaptureCalls::default();
        let mut b = CaptureCalls::default();
        paint_tree_template(&mut a, 42, 1);
        paint_tree_template(&mut b, 42, 1);
        assert_eq!(a.calls, b.calls);
    }

    /// Distinct buckets drive distinct silhouettes.
    #[test]
    fn tree_template_differs_across_buckets() {
        let mut a = CaptureCalls::default();
        let mut b = CaptureCalls::default();
        paint_tree_template(&mut a, 7, 1);
        paint_tree_template(&mut b, 200, 1);
        assert_ne!(a.calls, b.calls);
    }

    /// Same bucket, different size tier → distinct silhouettes
    /// (the canopy / shadow / trunk geometry is scaled).
    #[test]
    fn tree_template_differs_across_tiers() {
        let mut a = CaptureCalls::default();
        let mut b = CaptureCalls::default();
        paint_tree_template(&mut a, 42, 0);
        paint_tree_template(&mut b, 42, 2);
        assert_ne!(a.calls, b.calls);
    }

    /// Two free trees on tiles that hash to the same bucket render
    /// an identical call stream — the bucketed silhouette is
    /// shared and the only per-anchor differentiator (the HSL
    /// filter) is not part of the geometry the mock records.
    #[test]
    fn same_bucket_tiles_share_silhouette() {
        use std::collections::HashMap;
        // Silhouette now depends on BOTH the shape bucket and the
        // size tier, so a shared silhouette requires a collision on
        // the `(bucket, tier)` pair.
        let mut seen: HashMap<(u32, u32), (i32, i32)> = HashMap::new();
        let mut pair: Option<((i32, i32), (i32, i32))> = None;
        'outer: for tx in 0..200 {
            for ty in 0..200 {
                let bk = (bucket_for_tile(tx, ty), size_tier(tx, ty));
                match seen.get(&bk) {
                    Some(&prev) if prev != (tx, ty) => {
                        pair = Some((prev, (tx, ty)));
                        break 'outer;
                    }
                    Some(_) => {}
                    None => {
                        seen.insert(bk, (tx, ty));
                    }
                }
            }
        }
        let ((ax, ay), (bx, by)) = pair
            .expect("a (bucket, tier) collision must exist in 200x200 tiles");
        let mut a = CaptureCalls::default();
        let mut b = CaptureCalls::default();
        paint_tree(&mut a, &[(ax, ay)], &[]);
        paint_tree(&mut b, &[(bx, by)], &[]);
        assert_eq!(
            a.calls, b.calls,
            "same-bucket trees ({ax},{ay}) vs ({bx},{by}) must share silhouette",
        );
    }

    /// End-to-end on the PNG backend: a free tree paints a green
    /// canopy at its tile centre (not the atlas-local origin) and
    /// leaves the rest of the canvas untouched. Exercises the
    /// `stamp_cached_sprite` anchor translation + the
    /// `push_filter` HSL tint through SkiaPainter.
    #[test]
    fn free_tree_paints_canopy_at_tile_center() {
        use crate::painter::SkiaPainter;
        use tiny_skia::{Color as SkColor, Pixmap};
        let mut canvas = Pixmap::new(160, 160).unwrap();
        canvas.fill(SkColor::WHITE);
        {
            let mut painter = SkiaPainter::new(&mut canvas);
            // Tile (2, 2) → canopy centre near world (80, 80).
            paint_tree(&mut painter, &[(2, 2)], &[]);
        }
        let centre = canvas.pixel(80, 80).unwrap();
        let (r, g, b) = (centre.red(), centre.green(), centre.blue());
        assert!(
            (r, g, b) != (255, 255, 255),
            "canopy centre should be painted, got ({r}, {g}, {b})",
        );
        assert!(
            g >= r && g >= b,
            "canopy should stay green-dominant after HSL shift, got ({r}, {g}, {b})",
        );
        // The atlas-local origin region must stay white — proves
        // the sprite blit anchored at the tile centre instead of
        // painting at local (0, 0).
        let corner = canvas.pixel(5, 5).unwrap();
        assert_eq!(
            (corner.red(), corner.green(), corner.blue()),
            (255, 255, 255),
            "tree must not leak to the atlas-local origin",
        );
    }

    /// `polygon_d_to_path_ops` round-trips a single-subpath
    /// `M…L…L…Z` correctly: 1 move_to + (N-1) line_to + close.
    #[test]
    fn polygon_d_to_path_ops_single_subpath() {
        let d = "M1.0,2.0 L3.0,4.0 L5.0,6.0 Z";
        let p = polygon_d_to_path_ops(d);
        assert_eq!(p.ops.len(), 4);
        assert!(matches!(p.ops[0], crate::painter::PathOp::MoveTo(_)));
        assert!(matches!(p.ops[1], crate::painter::PathOp::LineTo(_)));
        assert!(matches!(p.ops[2], crate::painter::PathOp::LineTo(_)));
        assert!(matches!(p.ops[3], crate::painter::PathOp::Close));
    }

    /// Multi-subpath: each `M` starts a fresh subpath in the
    /// PathOps stream.
    #[test]
    fn polygon_d_to_path_ops_multi_subpath() {
        let d = "M1.0,2.0 L3.0,4.0 Z M5.0,6.0 L7.0,8.0 Z";
        let p = polygon_d_to_path_ops(d);
        assert_eq!(p.ops.len(), 6);
        assert!(matches!(p.ops[0], crate::painter::PathOp::MoveTo(_)));
        assert!(matches!(p.ops[2], crate::painter::PathOp::Close));
        assert!(matches!(p.ops[3], crate::painter::PathOp::MoveTo(_)));
        assert!(matches!(p.ops[5], crate::painter::PathOp::Close));
    }
}
