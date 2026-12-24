//! `Family::Liquid` painter — water and lava substrates.
//!
//! Phase 2.6 of `plans/nhc_pure_ir_v5_migration_plan.md`. The
//! Liquid family ships opaque substrate fills for Water and Lava;
//! surface motion (Ripples for Water, LavaCracks for Lava) lives on
//! StampOp decorator bits (Phase 2.9), painted as static texture on
//! top of the substrate. v5 has no animations.

use crate::painter::material::{fill_region, Material};
use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOp, PathOps, Stroke,
    Vec2,
};

#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct LiquidPalette {
    pub base: Color,
    pub highlight: Color,
    pub shadow: Color,
}

/// Water — clean blue substrate. Highlight / shadow are reserved
/// for Phase 2.9 ``Ripples`` decorator (concentric ring stamps).
const WATER: LiquidPalette = LiquidPalette {
    base: Color::rgba(0x7B, 0xA8, 0xC8, 1.0),
    highlight: Color::rgba(0xA8, 0xC8, 0xDC, 1.0),
    shadow: Color::rgba(0x4A, 0x78, 0x88, 1.0),
};

/// Lava — molten orange-red substrate. Highlight / shadow are
/// reserved for Phase 2.9 ``LavaCracks`` decorator (bright crack
/// network with embers).
const LAVA: LiquidPalette = LiquidPalette {
    base: Color::rgba(0xD8, 0x58, 0x38, 1.0),
    highlight: Color::rgba(0xF0, 0x90, 0x40, 1.0),
    shadow: Color::rgba(0xA0, 0x40, 0x30, 1.0),
};

// Post-Phase-5 deferred-polish additions.

/// Acid — bright caustic yellow-green; reads as toxic at first
/// glance. Highlight goes paler to suggest fizz / vapour.
const ACID: LiquidPalette = LiquidPalette {
    base: Color::rgba(0xA0, 0xD8, 0x50, 1.0),
    highlight: Color::rgba(0xC8, 0xF0, 0x70, 1.0),
    shadow: Color::rgba(0x70, 0xA0, 0x30, 1.0),
};

/// Slime — opaque dark green ooze.
const SLIME: LiquidPalette = LiquidPalette {
    base: Color::rgba(0x4F, 0x80, 0x48, 1.0),
    highlight: Color::rgba(0x6F, 0xA8, 0x68, 1.0),
    shadow: Color::rgba(0x35, 0x50, 0x28, 1.0),
};

/// Tar — viscous black with a lighter sheen for the highlight.
const TAR: LiquidPalette = LiquidPalette {
    base: Color::rgba(0x20, 0x20, 0x20, 1.0),
    highlight: Color::rgba(0x40, 0x40, 0x40, 1.0),
    shadow: Color::rgba(0x08, 0x08, 0x08, 1.0),
};

/// Brackish — muddy estuary water; a green-brown swamp wash.
const BRACKISH: LiquidPalette = LiquidPalette {
    base: Color::rgba(0x6F, 0x78, 0x58, 1.0),
    highlight: Color::rgba(0x8E, 0x98, 0x70, 1.0),
    shadow: Color::rgba(0x4A, 0x50, 0x40, 1.0),
};

const SENTINEL: LiquidPalette = LiquidPalette {
    base: Color::rgba(0xFF, 0x00, 0xFF, 1.0),
    highlight: Color::rgba(0xFF, 0x00, 0xFF, 1.0),
    shadow: Color::rgba(0xFF, 0x00, 0xFF, 1.0),
};

pub(crate) fn palette(style: u8) -> LiquidPalette {
    match style {
        0 => WATER,
        1 => LAVA,
        2 => ACID,
        3 => SLIME,
        4 => TAR,
        5 => BRACKISH,
        _ => SENTINEL,
    }
}

/// Liquid sub-pattern: open water, with a shoreline and ripples.
pub(crate) const SHORE: u8 = 1;
const SHORE_WIDTH: f32 = 1.4;
const RIPPLE_WIDTH: f32 = 0.7;
const RIPPLE_CELL: f32 = 40.0;

pub fn paint<P: Painter + ?Sized>(painter: &mut P, region_path: &PathOps, material: &Material) {
    let tones = palette(material.style);
    fill_region(painter, region_path, tones.base);
    if material.sub_pattern == SHORE && material.style == 0 {
        shore(painter, region_path, material.seed, &tones);
    }
}

/// A number in 0..1 that depends on the cell and nothing else.
fn roll(seed: u64, cx: i32, cy: i32, salt: u32) -> f32 {
    let mut h = seed
        ^ (cx as u32 as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15)
        ^ (cy as u32 as u64).wrapping_mul(0xBF58_476D_1CE4_E5B9)
        ^ u64::from(salt).wrapping_mul(0x94D0_49BB_1331_11EB);
    h = (h ^ (h >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    h = (h ^ (h >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    ((h ^ (h >> 31)) >> 40) as f32 / (1u64 << 24) as f32
}

/// Ripples here and there on the water, then a line along its edge.
fn shore<P: Painter + ?Sized>(
    painter: &mut P, region: &PathOps, seed: u64, tones: &LiquidPalette,
) {
    let (mut x0, mut y0, mut x1, mut y1) = (f32::MAX, f32::MAX, f32::MIN, f32::MIN);
    for op in &region.ops {
        let p = match *op {
            PathOp::MoveTo(p) | PathOp::LineTo(p) => p,
            PathOp::QuadTo(_, p) | PathOp::CubicTo(_, _, p) => p,
            PathOp::Close => continue,
        };
        x0 = x0.min(p.x);
        y0 = y0.min(p.y);
        x1 = x1.max(p.x);
        y1 = y1.max(p.y);
    }
    if x0 > x1 {
        return;
    }
    let stroke = |width: f32| Stroke {
        width,
        line_cap: LineCap::Round,
        line_join: LineJoin::Round,
    };
    let mut ripples = PathOps::new();
    for cy in (y0 / RIPPLE_CELL).floor() as i32..(y1 / RIPPLE_CELL).ceil() as i32 {
        for cx in (x0 / RIPPLE_CELL).floor() as i32..(x1 / RIPPLE_CELL).ceil() as i32 {
            if roll(seed, cx, cy, 0) > 0.55 {
                continue;
            }
            // A low wave or two, lying with the wind.
            let x = (cx as f32 + 0.15 + 0.7 * roll(seed, cx, cy, 1)) * RIPPLE_CELL;
            let y = (cy as f32 + 0.15 + 0.7 * roll(seed, cx, cy, 2)) * RIPPLE_CELL;
            let long = 9.0 + 7.0 * roll(seed, cx, cy, 3);
            let waves = 1 + usize::from(roll(seed, cx, cy, 4) < 0.5);
            for w in 0..waves {
                let (wx, wy) = (x + 3.0 * w as f32, y + 3.2 * w as f32);
                let n = 6;
                for i in 0..=n {
                    let t = i as f32 / n as f32;
                    let p = Vec2::new(
                        wx + long * t,
                        wy - 1.6 * (t * std::f32::consts::TAU).sin(),
                    );
                    if i == 0 { ripples.move_to(p) } else { ripples.line_to(p) };
                }
            }
        }
    }
    if !ripples.ops.is_empty() {
        painter.push_clip(region, FillRule::EvenOdd);
        painter.stroke_path(&ripples, &Paint::solid(tones.shadow), &stroke(RIPPLE_WIDTH));
        painter.pop_clip();
    }
    painter.stroke_path(&uncut(region), &Paint::solid(tones.shadow), &stroke(SHORE_WIDTH));
}

/// Sides longer than this, along an axis, were cut by the edge of the
/// map; a shore never runs so straight.
const CUT: f32 = 4.0;

/// The outline of ``region`` as open lines, with no line where the edge
/// of the map cut it: the water goes on beyond.
fn uncut(region: &PathOps) -> PathOps {
    let mut out = PathOps::new();
    let mut first: Option<Vec2> = None;
    let mut last: Option<Vec2> = None;
    let mut to = |out: &mut PathOps, a: Vec2, b: Vec2| {
        let long = ((b.x - a.x).powi(2) + (b.y - a.y).powi(2)).sqrt();
        if long > CUT && (a.x == b.x || a.y == b.y) {
            out.move_to(b);
        } else {
            out.line_to(b);
        }
    };
    for op in &region.ops {
        match *op {
            PathOp::MoveTo(p) => {
                out.move_to(p);
                first = Some(p);
                last = Some(p);
            }
            PathOp::LineTo(p) | PathOp::QuadTo(_, p) | PathOp::CubicTo(_, _, p) => {
                if let Some(a) = last {
                    to(&mut out, a, p);
                }
                last = Some(p);
            }
            PathOp::Close => {
                if let (Some(a), Some(b)) = (last, first) {
                    to(&mut out, a, b);
                }
                last = first;
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::material::Family;
    use crate::painter::test_util::{MockPainter, PainterCall};
    use crate::painter::{PathOp, Vec2};

    fn one_tile_path() -> PathOps {
        let mut p = PathOps::new();
        p.move_to(Vec2::new(0.0, 0.0))
            .line_to(Vec2::new(32.0, 0.0))
            .line_to(Vec2::new(32.0, 32.0))
            .line_to(Vec2::new(0.0, 32.0))
            .close();
        p
    }

    #[test]
    fn water_and_lava_have_distinct_palettes() {
        assert_ne!(WATER.base, LAVA.base);
        assert_ne!(WATER.highlight, LAVA.highlight);
        assert_ne!(WATER.shadow, LAVA.shadow);
    }

    /// Every Liquid style picks a distinct base colour — pins
    /// the post-Phase-5 deferred-polish additions (Acid / Slime
    /// / Tar / Brackish) don't accidentally collide with each
    /// other or with Water / Lava.
    #[test]
    fn each_style_has_a_distinct_base_colour() {
        let mut seen = Vec::new();
        for style in 0..6u8 {
            let p = palette(style);
            let key = (p.base.r, p.base.g, p.base.b);
            assert!(
                !seen.contains(&key),
                "style {style} reuses base colour {key:?}"
            );
            seen.push(key);
        }
    }

    #[test]
    fn each_style_has_distinct_highlight_and_shadow_from_base() {
        for style in 0..6u8 {
            let p = palette(style);
            assert_ne!(p.base, p.highlight, "style {style}: highlight==base");
            assert_ne!(p.base, p.shadow, "style {style}: shadow==base");
        }
    }

    #[test]
    fn paint_fills_water_with_blue_substrate() {
        let mut p = MockPainter::default();
        let path = one_tile_path();
        let m = Material::new(Family::Liquid, 0, 0, 0, 0);
        paint(&mut p, &path, &m);
        assert_eq!(p.calls.len(), 1);
        match &p.calls[0] {
            PainterCall::FillPath(_, paint, _) => {
                assert_eq!(paint.color, WATER.base);
                assert!(paint.color.b > paint.color.r);
            }
            other => panic!("expected FillPath, got {other:?}"),
        }
    }

    #[test]
    fn paint_fills_lava_with_red_orange_substrate() {
        let mut p = MockPainter::default();
        let path = one_tile_path();
        let m = Material::new(Family::Liquid, 1, 0, 0, 0);
        paint(&mut p, &path, &m);
        assert_eq!(p.calls.len(), 1);
        match &p.calls[0] {
            PainterCall::FillPath(_, paint, _) => {
                assert_eq!(paint.color, LAVA.base);
                assert!(paint.color.r > paint.color.b);
            }
            other => panic!("expected FillPath, got {other:?}"),
        }
    }

    /// A pond as it comes: no side runs along an axis.
    fn pond() -> PathOps {
        let mut p = PathOps::new();
        p.move_to(Vec2::new(0.0, 2.0))
            .line_to(Vec2::new(160.0, 0.0))
            .line_to(Vec2::new(158.0, 96.0))
            .line_to(Vec2::new(3.0, 94.0))
            .close();
        p
    }

    #[test]
    fn a_river_cut_by_the_edge_of_the_map_has_no_shore_there() {
        let mut river = PathOps::new();
        river.move_to(Vec2::new(40.0, 0.0))
            .line_to(Vec2::new(80.0, 0.0))     // the top of the map
            .line_to(Vec2::new(90.0, 96.0))
            .line_to(Vec2::new(30.0, 95.0))
            .close();
        let mut p = MockPainter::default();
        paint(&mut p, &river, &Material::new(Family::Liquid, 0, SHORE, 0, 3));
        let shore = p.calls.iter().rev().find_map(|c| match c {
            PainterCall::StrokePath(sp, _, _) => Some(sp.clone()),
            _ => None,
        }).unwrap();
        let mut after_cut = false;
        for op in &shore.ops {
            match op {
                PathOp::MoveTo(v) if v.x == 80.0 && v.y == 0.0 => after_cut = true,
                PathOp::LineTo(v) if v.y == 0.0 && v.x == 80.0 => {
                    panic!("a shore along the edge of the map")
                }
                _ => {}
            }
        }
        assert!(after_cut);
    }

    #[test]
    fn open_water_has_a_shoreline_and_ripples() {
        let path = pond();
        let mut p = MockPainter::default();
        paint(&mut p, &path, &Material::new(Family::Liquid, 0, SHORE, 0, 3));
        let strokes: Vec<_> = p.calls.iter().filter_map(|c| match c {
            PainterCall::StrokePath(sp, paint, stroke) => {
                Some((sp.clone(), paint.color, stroke.width))
            }
            _ => None,
        }).collect();
        let shore = strokes.last().expect("a shoreline");
        assert_eq!(shore.0, uncut(&path), "drawn along the water's edge");
        let sides = shore.0.ops.iter()
            .filter(|op| matches!(op, PathOp::LineTo(_))).count();
        assert_eq!(sides, 4, "all the way round");
        assert_eq!(shore.1, WATER.shadow);
        assert!(strokes.len() >= 2, "and ripples on the water");
        assert_eq!(p.clip_depth, 0);
    }

    #[test]
    fn water_in_a_room_is_a_flat_wash() {
        let mut p = MockPainter::default();
        paint(&mut p, &pond(), &Material::new(Family::Liquid, 0, 0, 0, 3));
        assert_eq!(p.calls.len(), 1);
    }
}
