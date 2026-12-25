//! `Family::Liquid` painter — water and lava substrates.
//!
//! Phase 2.6 of `plans/nhc_pure_ir_v5_migration_plan.md`. The
//! Liquid family ships opaque substrate fills for Water and Lava;
//! surface motion (Ripples for Water, LavaCracks for Lava) lives on
//! StampOp decorator bits (Phase 2.9), painted as static texture on
//! top of the substrate. v5 has no animations.

use crate::painter::ground::{blot, blots, bounds, inside, round, Dice};
use crate::painter::material::{fill_region, Material};
use crate::painter::water::{self, Hand, Kind, Line, Near};
use crate::painter::{Color, FillRule, Paint, Painter, PathOp, PathOps, Vec2};

use super::earth::MARK;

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

/// Liquid sub-pattern: open water, with a shoreline and waves.
pub(crate) const SHORE: u8 = 1;
/// Open water in water colours, as on the hex maps.
const WASH: Color = Color::rgb(0xA8, 0xCB, 0xD9);
/// This far from any shore the water is deep: darker, with large waves.
const DEEP: f32 = 110.0;
const DEEP_TONE: Color = Color::rgba(0x3c, 0x78, 0xa8, 0.02);
/// The liquids of rooms in water colours. Water is deeper there, and in
/// the shade; lava is the one thing on a map that glows.
const POOLS: [LiquidPalette; 6] = [
    pool_tones(0x8F_B8_CB, 0xC4_DD_E2, 0x3D_62_78),
    pool_tones(0xE2_86_48, 0xF8_CB_72, 0x9E_40_28),
    pool_tones(0xBC_CB_62, 0xE2_E8_A4, 0x6E_7C_34),
    pool_tones(0x93_B5_70, 0xC8_D9_A6, 0x4C_6A_3E),
    pool_tones(0x5A_4F_48, 0x86_79_6E, 0x33_2A_25),
    pool_tones(0x9A_A2_80, 0xC6_CB_AC, 0x5A_60_48),
];

const fn pool_tones(base: u32, highlight: u32, shadow: u32) -> LiquidPalette {
    const fn of(c: u32) -> Color {
        Color::rgb((c >> 16) as u8, (c >> 8) as u8, c as u8)
    }
    LiquidPalette { base: of(base), highlight: of(highlight), shadow: of(shadow) }
}
/// How far apart the uneven spots of a pool are.
const POOLED: f32 = 90.0;
/// The ink of a shore.
const BANK: Color = Color::rgb(0x3D, 0x62, 0x78);
/// How far out the lines along a shore are, and how pale the water is
/// within them; in marks, like those of the ground.
const SHALLOWS: &[(f32, f32)] = &[(15.0, 0.22), (7.0, 0.45)];
/// A shore breaks off and goes on.
const HAND: Hand = Hand { on: (6.0, 34.0), off: (1.5, 6.0), gaps: 0.6 };
/// How far apart the waves are, and how large.
const WAVES: f32 = 64.0;
const WAVE_SIZE: (f32, f32) = (1.7, 2.6);

pub fn paint<P: Painter + ?Sized>(painter: &mut P, region_path: &PathOps, material: &Material) {
    let tones = palette(material.style);
    if material.sub_pattern == SHORE && material.style == 0 {
        open_water(painter, region_path, material.seed);
    } else if material.style < 6 && !painter.set_broad(false) {
        pool(painter, region_path, material, &POOLS[material.style as usize]);
    } else {
        fill_region(painter, region_path, tones.base);
    }
}

/// A pool in a room: a deeper wash, uneven, paler by its rim, and darker
/// where it dried. No waves: the squares are small, and things stand
/// in it.
fn pool<P: Painter + ?Sized>(
    painter: &mut P, region: &PathOps, material: &Material, tones: &LiquidPalette,
) {
    let base = tones.base;
    let Some((x0, y0, x1, y1)) = bounds(region) else { return };
    fill_region(painter, region, base);
    painter.push_clip(region, FillRule::EvenOdd);
    // As in the grounds: faint tones need something under them.
    fill_region(painter, region, base);
    let span = |a: f32, b: f32| (a / POOLED).floor() as i32..(b / POOLED).ceil() as i32;
    for j in span(y0, y1) {
        for i in span(x0, x1) {
            let at = Vec2::new((i as f32 + 0.5) * POOLED, (j as f32 + 0.5) * POOLED);
            let mut dice = Dice::new(material.seed, &[72, i, j]);
            if material.style == 1 {
                // A crust forms and breaks up again.
                for (size, tone) in [(0.5, tones.shadow), (0.4, tones.highlight)] {
                    for _ in 0..3 {
                        let tone = tone.with_alpha(0.06);
                        blot(painter, at, POOLED * size, tone, &mut dice);
                    }
                }
            } else {
                blots(painter, at, POOLED * 0.8, &mut dice);
            }
        }
    }
    if material.style == 1 {
        crust(painter, region, (x0, y0, x1, y1), tones, material.seed);
    }
    // Only water goes on beyond the map; the brim of the rest is whole.
    let rim = if material.style == 0 { uncut(region) } else { region.clone() };
    let light = tones.highlight.with_alpha(0.5);
    painter.stroke_path(&rim, &Paint::solid(light), &round(14.0));
    let dark = tones.shadow.with_alpha(0.6);
    painter.stroke_path(&rim, &Paint::solid(dark), &round(2.2));
    painter.pop_clip();
}

/// How far apart the plates of a crust are.
const PLATES: f32 = 30.0;
const CRUST: Color = Color::rgb(0x7A, 0x3A, 0x2C);

/// What has cooled on lava: plates that drift, lit from below at their
/// edges, with open fire between them.
fn crust<P: Painter + ?Sized>(
    painter: &mut P, region: &PathOps, (x0, y0, x1, y1): (f32, f32, f32, f32),
    tones: &LiquidPalette, seed: u64,
) {
    let rings = lines(region);
    let rim = Near::new(rings.iter().flat_map(|l| water::even(l, 6.0)), PLATES);
    let span = |a: f32, b: f32| (a / PLATES).floor() as i32..(b / PLATES).ceil() as i32;
    for j in span(y0, y1) {
        for i in span(x0, x1) {
            let mut dice = Dice::new(seed, &[76, i, j]);
            // They gather in some parts and leave others open.
            let (ci, cj) = (i.div_euclid(3), j.div_euclid(3));
            let many = Dice::new(seed, &[77, ci, cj]).between(0.15, 0.85);
            let at = Vec2::new(
                (i as f32 + dice.between(0.35, 0.65)) * PLATES,
                (j as f32 + dice.between(0.35, 0.65)) * PLATES,
            );
            let r = PLATES * dice.between(0.22, 0.46);
            let wet = rings.iter().filter(|l| inside(l, at)).count() % 2 == 1;
            if dice.unit() > many || !wet || rim.within(at, r * 1.27 + 3.0) {
                continue;
            }
            let sides = 5 + (dice.unit() * 4.0) as i32;
            let mut plate = PathOps::new();
            for n in 0..sides {
                let turn = (n as f32 + dice.between(-0.3, 0.3)) / sides as f32
                    * std::f32::consts::TAU;
                let far = r * dice.between(0.75, 1.1);
                let p = Vec2::new(at.x + far * 1.15 * turn.cos(), at.y + far * turn.sin());
                if n == 0 { plate.move_to(p); } else { plate.line_to(p); }
            }
            plate.close();
            let glow = Paint::solid(tones.highlight.with_alpha(0.55));
            painter.stroke_path(&plate, &glow, &round(5.0));
            let cooled = CRUST.with_alpha(dice.between(0.6, 0.85));
            painter.fill_path(&plate, &Paint::solid(cooled), FillRule::Winding);
            painter.stroke_path(&plate, &Paint::solid(tones.shadow), &round(1.0));
        }
    }
}

/// The lines of a path, one for each time the pen is put down.
pub(crate) fn lines(path: &PathOps) -> Vec<Line> {
    let mut out: Vec<Line> = Vec::new();
    for op in &path.ops {
        match *op {
            PathOp::MoveTo(p) => out.push(vec![p]),
            PathOp::LineTo(p) | PathOp::QuadTo(_, p) | PathOp::CubicTo(_, _, p) => {
                if let Some(line) = out.last_mut() {
                    line.push(p);
                }
            }
            PathOp::Close => {
                if let Some(line) = out.last_mut() {
                    line.push(line[0]);
                }
            }
        }
    }
    out.retain(|l| l.len() > 1);
    out
}

fn open_water<P: Painter + ?Sized>(painter: &mut P, region: &PathOps, seed: u64) {
    let Some((x0, y0, x1, y1)) = bounds(region) else { return };
    // Printed in ink the water is one flat grey.
    let ink = painter.set_broad(false);
    fill_region(painter, region, WASH);
    let (rings, shores) = (lines(region), lines(&uncut(region)));
    painter.push_clip(region, FillRule::EvenOdd);
    let wash = (!ink).then_some(WASH);
    let deep = Near::new(shores.iter().flat_map(|l| water::even(l, 20.0)), DEEP);
    let span = |a: f32, b: f32, mesh: f32| {
        (a / mesh).floor() as i32..(b / mesh).ceil() as i32
    };
    if !ink {
        // As in the grounds: faint tones need something under them.
        fill_region(painter, region, WASH);
        for j in span(y0, y1, POOLED) {
            for i in span(x0, x1, POOLED) {
                let at = Vec2::new((i as f32 + 0.5) * POOLED, (j as f32 + 0.5) * POOLED);
                let mut dice = Dice::new(seed, &[74, i, j]);
                blots(painter, at, POOLED * 0.8, &mut dice);
                if !deep.within(at, DEEP) && rings.iter().any(|r| inside(r, at)) {
                    blot(painter, at, POOLED * 1.1, DEEP_TONE, &mut dice);
                }
            }
        }
    }
    water::shallows(painter, &shores, wash, SHALLOWS, MARK, seed);
    let banks = Course::new(&shores);
    let near = Near::new(shores.iter().flat_map(|l| water::even(l, 6.0)), WAVES / 2.0);
    let wet = |p: Vec2| {
        rings.iter().filter(|r| inside(r, p)).count() % 2 == 1 && !near.within(p, 7.0)
    };
    let mut waves = PathOps::new();
    let mut large = PathOps::new();
    for j in span(y0, y1, WAVES) {
        for i in span(x0, x1, WAVES) {
            let mut dice = Dice::new(seed, &[70, i, j]);
            if dice.unit() > 0.8 {
                continue;
            }
            let mut kind = water::kind(dice.unit());
            // Far from the shore some waves are large.
            let at = Vec2::new((i as f32 + 0.5) * WAVES, (j as f32 + 0.5) * WAVES);
            let far = !deep.within(at, DEEP);
            let big = if far && dice.unit() < 0.35 { dice.between(1.4, 2.1) } else { 1.0 };
            // By a bank the water goes along it.
            let turn = if far { 0.0 } else { banks.at(at) };
            if turn.abs() > 0.6 && matches!(kind, Kind::Curls | Kind::Scales) {
                kind = Kind::Swell;
            }
            let (sin, cos) = turn.sin_cos();
            // It is moved about, and made smaller, till it has room.
            for tries in 0..6 {
                let k = dice.between(WAVE_SIZE.0, WAVE_SIZE.1) * big * (1.0 - 0.09 * tries as f32);
                let x = (i as f32 + dice.between(0.1, 0.9)) * WAVES;
                let y = (j as f32 + dice.between(0.1, 0.9)) * WAVES;
                let drawn: Vec<Line> = water::wave(kind, &mut dice)
                    .iter()
                    .map(|l| l.iter().map(|q| {
                        let (dx, dy) = (q.x * k, q.y * k);
                        Vec2::new(x + dx * cos - dy * sin, y + dx * sin + dy * cos)
                    }).collect())
                    .collect();
                if drawn.iter().flatten().all(|p| wet(*p)) {
                    let into = if big > 1.0 { &mut large } else { &mut waves };
                    drawn.iter().for_each(|l| water::trace(into, l));
                    break;
                }
            }
        }
    }
    for (path, wide) in [(waves, 1.2), (large, 1.7)] {
        if !path.is_empty() {
            painter.stroke_path(&path, &Paint::solid(water::WAVE), &round(wide));
        }
    }
    painter.pop_clip();
    let mut banks = [PathOps::new(), PathOps::new()];
    for (n, shore) in shores.iter().enumerate() {
        let mut dice = Dice::new(seed, &[71, n as i32]);
        water::broken(&mut banks, shore, &HAND, MARK, &mut dice);
    }
    water::ink(painter, &banks, BANK, (1.1, 2.0));
}

/// Which way the banks run. A pond, whose shore is closed, has none.
struct Course(Vec<(Vec2, f32)>);

impl Course {
    fn new(shores: &[Line]) -> Course {
        let mut all = Vec::new();
        for line in shores.iter().filter(|l| l.first() != l.last()) {
            let line = water::even(line, 24.0);
            for pair in line.windows(2) {
                let mid = Vec2::new((pair[0].x + pair[1].x) / 2.0, (pair[0].y + pair[1].y) / 2.0);
                let slope = (pair[1].y - pair[0].y).atan2(pair[1].x - pair[0].x);
                all.push((mid, slope));
            }
        }
        Course(all)
    }

    /// How a wave leans at a point: as the banks about it, the nearer
    /// the more, and never upside down.
    fn at(&self, p: Vec2) -> f32 {
        // Doubled, an angle is the same both ways along a line.
        let (mut x, mut y) = (0.0f32, 0.0f32);
        for (q, slope) in &self.0 {
            let near = (q.x - p.x).powi(2) + (q.y - p.y).powi(2);
            let weight = 1.0 / (400.0 + near).powi(2);
            x += weight * (2.0 * slope).cos();
            y += weight * (2.0 * slope).sin();
        }
        if x == 0.0 && y == 0.0 { 0.0 } else { y.atan2(x) / 2.0 }
    }
}

/// Sides longer than this, along an axis, were cut by the edge of the
/// map; a shore never runs so straight.
const CUT: f32 = 4.0;

/// The outline of ``region`` as open lines, with no line where the edge
/// of the map cut it: the water goes on beyond.
pub(crate) fn uncut(region: &PathOps) -> PathOps {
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
        match &p.calls[0] {
            PainterCall::FillPath(_, paint, _) => {
                assert_eq!(paint.color, POOLS[0].base);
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
        match &p.calls[0] {
            PainterCall::FillPath(_, paint, _) => {
                assert_eq!(paint.color, POOLS[1].base);
                // Fire, and not a rose: far more yellow than blue in it.
                assert!(paint.color.r > paint.color.g + 60);
                assert!(paint.color.g > paint.color.b + 40);
            }
            other => panic!("expected FillPath, got {other:?}"),
        }
    }

    #[test]
    fn plates_drift_on_lava_and_on_nothing_else() {
        let plates = |style: u8| {
            let mut p = MockPainter::default();
            let mut lake = PathOps::new();
            lake.move_to(Vec2::new(0.0, 0.0))
                .line_to(Vec2::new(400.0, 0.0))
                .line_to(Vec2::new(400.0, 300.0))
                .line_to(Vec2::new(0.0, 300.0))
                .close();
            paint(&mut p, &lake, &Material::new(Family::Liquid, style, 0, 0, 5));
            p.calls.iter().filter_map(|c| match c {
                PainterCall::FillPath(path, _, _) => bounds(path),
                _ => None,
            }).filter(|b| b.2 - b.0 < 60.0).collect::<Vec<_>>()
        };
        assert!(plates(1).len() > 15);
        assert!(plates(1).iter().all(|b| b.0 > 0.0 && b.1 > 0.0
            && b.2 < 400.0 && b.3 < 300.0));
        assert!(plates(0).is_empty());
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
        let along_edge = |p: &Vec2| p.y == 0.0 && p.x > 41.0 && p.x < 79.0;
        for c in &p.calls {
            if let PainterCall::StrokePath(sp, _, _) = c {
                for op in &sp.ops {
                    if let PathOp::LineTo(v) = op {
                        assert!(!along_edge(v), "a shore along the edge of the map");
                    }
                }
            }
        }
        let open = lines(&uncut(&river));
        assert!(open.iter().all(|l| l.windows(2).all(|w| w[0].y + w[1].y > 0.0)));
    }

    #[test]
    fn open_water_has_a_broken_shore_and_waves() {
        let mut p = MockPainter::default();
        paint(&mut p, &pond(), &Material::new(Family::Liquid, 0, SHORE, 0, 3));
        let strokes = |color: Color| -> Vec<PathOps> {
            p.calls
                .iter()
                .filter_map(|c| match c {
                    PainterCall::StrokePath(sp, paint, _) if paint.color == color => {
                        Some(sp.clone())
                    }
                    _ => None,
                })
                .collect()
        };
        let pieces = |ps: &[PathOps]| ps.iter().map(|p| lines(p).len()).sum::<usize>();
        assert!(pieces(&strokes(BANK)) > 4, "the shore is in pieces");
        assert!(pieces(&strokes(water::WAVE)) > 1, "and waves on the water");
        assert_eq!(p.clip_depth, 0);
    }

    #[test]
    fn waves_lean_with_the_banks_and_never_stand_on_their_head() {
        let down = vec![Vec2::new(0.0, 0.0), Vec2::new(200.0, 200.0)];
        let back: Line = down.iter().rev().copied().collect();
        for bank in [down, back] {
            let turn = Course::new(&[bank]).at(Vec2::new(100.0, 60.0));
            assert!((turn - std::f32::consts::FRAC_PI_4).abs() < 0.01, "{turn}");
        }
        let (a, b) = (Vec2::new(0.0, 0.0), Vec2::new(90.0, 90.0));
        let pond = vec![a, b, Vec2::new(0.0, 90.0), a];
        assert_eq!(Course::new(&[pond]).at(Vec2::new(20.0, 60.0)), 0.0);
    }

    #[test]
    fn a_wide_lake_is_deep_and_has_large_waves() {
        let ring = |r: f32| {
            let mut p = PathOps::new();
            for n in 0..40 {
                let a = 0.01 + n as f32 * std::f32::consts::TAU / 40.0;
                let q = Vec2::new(500.0 + r * a.cos(), 500.0 + r * a.sin());
                if n == 0 { p.move_to(q) } else { p.line_to(q) };
            }
            p.close();
            p
        };
        let count = |r: f32| {
            let mut p = MockPainter::default();
            paint(&mut p, &ring(r), &Material::new(Family::Liquid, 0, SHORE, 0, 3));
            let deep = p.calls.iter().filter(|c| matches!(
                c, PainterCall::FillEllipse(_, _, _, _, paint) if paint.color == DEEP_TONE
            )).count();
            let large = p.calls.iter().filter(|c| matches!(
                c, PainterCall::StrokePath(_, paint, s)
                    if paint.color == water::WAVE && s.width > 1.5
            )).count();
            (deep, large)
        };
        assert_eq!(count(90.0), (0, 0), "a pond is shallow");
        let (deep, large) = count(480.0);
        assert!(deep > 0 && large == 1, "{deep} {large}");
    }

    #[test]
    fn water_in_a_room_has_a_rim_and_no_waves() {
        let mut p = MockPainter::default();
        paint(&mut p, &pond(), &Material::new(Family::Liquid, 0, 0, 0, 3));
        assert!(p.calls.iter().all(|c| !matches!(
            c, PainterCall::StrokePath(_, paint, _) if paint.color == water::WAVE
        )));
        assert!(p.calls.iter().any(|c| matches!(c, PainterCall::StrokePath(..))));
        assert_eq!(p.clip_depth, 0);
    }

    #[test]
    fn printed_in_ink_it_is_flat() {
        let mut p = MockPainter::default();
        let mut ink = crate::painter::ink::InkPainter::new(&mut p);
        paint(&mut ink, &pond(), &Material::new(Family::Liquid, 0, 0, 0, 3));
        assert_eq!(p.calls.len(), 1);
    }
}
