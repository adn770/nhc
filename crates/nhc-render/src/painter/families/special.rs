//! `Family::Special` painter — depth-substrate hazards.
//!
//! Phase 2.7 of `plans/nhc_pure_ir_v5_migration_plan.md`. The
//! Special family covers Chasm, Pit, Abyss, Void substrates: areas
//! where the floor is replaced by depth. Each style picks a darker
//! base than the next so a visual scale of "depth" reads at a
//! glance — Chasm is hazardous-dark, Pit deeper, Abyss almost
//! black, Void is the deepest "cosmic void" tier with a faint
//! indigo cast.
//!
//! Naming caveat: this `Void` style is the thematic cosmic-abyss
//! substrate, not `SurfaceType::VOID` (empty / unrendered tiles).
//! Empty tiles never reach a painter — they are simply not
//! painted. A region only ends up with `Special, style=Void` if a
//! generator deliberately fills it as cosmic-void terrain.
//!
//! In water colours each has walls that go down in ledges and are lost
//! in the dark; printed in ink it is one flat tone.

use crate::painter::ground::{bounds, inside, round, Dice};
use crate::painter::material::{fill_region, Material};
use crate::painter::water::even;
use crate::painter::{Color, FillRule, Paint, Painter, PathOps, Vec2};

use super::liquid::lines;

#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct SpecialPalette {
    pub base: Color,
    pub highlight: Color,
    pub shadow: Color,
}

const CHASM: SpecialPalette = SpecialPalette {
    base: Color::rgba(0x4D, 0x4D, 0x4D, 1.0),
    highlight: Color::rgba(0x9A, 0x92, 0x88, 1.0),
    shadow: Color::rgba(0x2E, 0x2C, 0x30, 1.0),
};

const PIT: SpecialPalette = SpecialPalette {
    base: Color::rgba(0x33, 0x2E, 0x28, 1.0),
    highlight: Color::rgba(0x86, 0x76, 0x64, 1.0),
    shadow: Color::rgba(0x1A, 0x14, 0x10, 1.0),
};

const ABYSS: SpecialPalette = SpecialPalette {
    base: Color::rgba(0x10, 0x10, 0x14, 1.0),
    highlight: Color::rgba(0x5C, 0x5A, 0x68, 1.0),
    shadow: Color::rgba(0x00, 0x00, 0x00, 1.0),
};

/// Void — the deepest tier of the depth scale: cosmic void below
/// even the Abyss. Faint indigo cast keeps it distinguishable
/// from a flat black Abyss.
const VOID: SpecialPalette = SpecialPalette {
    base: Color::rgba(0x08, 0x05, 0x14, 1.0),
    highlight: Color::rgba(0x44, 0x38, 0x66, 1.0),
    shadow: Color::rgba(0x00, 0x00, 0x06, 1.0),
};

const SENTINEL: SpecialPalette = SpecialPalette {
    base: Color::rgba(0xFF, 0x00, 0xFF, 1.0),
    highlight: Color::rgba(0xFF, 0x00, 0xFF, 1.0),
    shadow: Color::rgba(0xFF, 0x00, 0xFF, 1.0),
};

pub(crate) fn palette(style: u8) -> SpecialPalette {
    match style {
        0 => CHASM,
        1 => PIT,
        2 => ABYSS,
        3 => VOID,
        _ => SENTINEL,
    }
}

pub fn paint<P: Painter + ?Sized>(painter: &mut P, region_path: &PathOps, material: &Material) {
    let tones = palette(material.style);
    if material.style > 3 || painter.set_broad(false) {
        fill_region(painter, region_path, tones.base);
    } else {
        depths(painter, region_path, &tones, material.seed);
    }
}

/// How far in each ledge of a wall reaches, and how light it is there.
const LEDGES: [(f32, f32); 3] = [(40.0, 0.35), (25.0, 0.5), (11.0, 0.8)];
/// How far apart the clefts of a wall are.
const CLEFTS: f32 = 11.0;

/// A hole seen from above. The wall on the far side shows the most.
fn depths<P: Painter + ?Sized>(
    painter: &mut P, region: &PathOps, tones: &SpecialPalette, seed: u64,
) {
    fill_region(painter, region, tones.shadow);
    let Some((x0, y0, x1, y1)) = bounds(region) else { return };
    // A narrow one has no room for the whole of its walls.
    let k = ((x1 - x0).min(y1 - y0) / 130.0).clamp(0.3, 1.0);
    let rings = lines(region);
    let within = |p: Vec2| rings.iter().filter(|r| inside(r, p)).count() % 2 == 1;
    painter.push_clip(region, FillRule::EvenOdd);
    let mut clefts = PathOps::new();
    for (n, rim) in rings.iter().enumerate() {
        let mut dice = Dice::new(seed, &[91, n as i32]);
        let rim = even(rim, CLEFTS);
        // The way in from each point, and how much of the wall shows.
        let mut ways: Vec<(Vec2, Vec2, f32)> = rim.windows(2).filter_map(|w| {
            let (dx, dy) = (w[1].x - w[0].x, w[1].y - w[0].y);
            let long = dx.hypot(dy);
            if long < 0.1 {
                return None;
            }
            let mut way = Vec2::new(-dy / long, dx / long);
            if !within(Vec2::new(w[0].x + way.x * 2.0, w[0].y + way.y * 2.0)) {
                way = Vec2::new(-way.x, -way.y);
            }
            Some((w[0], way, 0.65 + 0.6 * way.y.max(0.0)))
        }).collect();
        ways.extend(ways.first().copied());
        let along = |a: Vec2, way: Vec2, far: f32| {
            Vec2::new(a.x + way.x * far, a.y + way.y * far)
        };
        for (deep, light) in LEDGES {
            let tone = Paint::solid(mix(tones.shadow, tones.highlight, light));
            let mut edge: Vec<Vec2> = ways.iter().map(|(at, way, shows)| {
                along(*at, *way, deep * k * shows * dice.between(0.8, 1.2))
            }).collect();
            if let (Some(first), Some(last)) = (edge.first().copied(), edge.last_mut()) {
                *last = first;
            }
            // Piece by piece: the whole might cross itself.
            for i in 1..edge.len() {
                let mut piece = PathOps::new();
                piece.move_to(ways[i - 1].0)
                    .line_to(ways[i].0)
                    .line_to(edge[i])
                    .line_to(edge[i - 1])
                    .close();
                painter.fill_path(&piece, &tone, FillRule::Winding);
                painter.stroke_path(&piece, &tone, &round(0.8));
            }
        }
        for (at, way, shows) in &ways {
            if dice.unit() < 0.7 {
                let far = dice.between(9.0, 36.0) * k * shows;
                let end = along(*at, *way, far);
                clefts.move_to(*at)
                    .line_to(Vec2::new(end.x + dice.between(-3.0, 3.0), end.y));
            }
        }
    }
    if !clefts.is_empty() {
        painter.stroke_path(&clefts, &Paint::solid(tones.shadow), &round(1.1));
    }
    painter.stroke_path(region, &Paint::solid(tones.shadow), &round(3.0));
    painter.pop_clip();
}

/// A tone between two others.
fn mix(a: Color, b: Color, k: f32) -> Color {
    let of = |a: u8, b: u8| (a as f32 + (b as f32 - a as f32) * k).round() as u8;
    Color::rgb(of(a.r, b.r), of(a.g, b.g), of(a.b, b.b))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::material::Family;
    use crate::painter::test_util::{MockPainter, PainterCall};
    use crate::painter::Vec2;

    fn one_tile_path() -> PathOps {
        let mut p = PathOps::new();
        p.move_to(Vec2::new(0.0, 0.0))
            .line_to(Vec2::new(32.0, 0.0))
            .line_to(Vec2::new(32.0, 32.0))
            .line_to(Vec2::new(0.0, 32.0))
            .close();
        p
    }

    fn brightness(c: Color) -> u32 {
        c.r as u32 + c.g as u32 + c.b as u32
    }

    #[test]
    fn each_style_has_a_distinct_base_colour() {
        let mut seen = Vec::new();
        for style in 0..4u8 {
            let p = palette(style);
            let key = (p.base.r, p.base.g, p.base.b);
            assert!(!seen.contains(&key), "style {style} reuses base {key:?}");
            seen.push(key);
        }
    }

    #[test]
    fn each_style_has_distinct_highlight_and_shadow_from_base() {
        for style in 0..4u8 {
            let p = palette(style);
            assert_ne!(p.base, p.highlight, "style {style}: highlight==base");
            assert_ne!(p.base, p.shadow, "style {style}: shadow==base");
        }
    }

    /// Chasm → Pit → Abyss → Void reads as a depth scale: each
    /// step is darker than the previous. Void is the deepest
    /// "cosmic void" tier, distinct from `SurfaceType::VOID`
    /// (empty / unrendered tiles, which never reach a painter).
    #[test]
    fn depth_scale_descends_from_chasm_to_void() {
        let chasm = brightness(CHASM.base);
        let pit = brightness(PIT.base);
        let abyss = brightness(ABYSS.base);
        let void_ = brightness(VOID.base);
        assert!(chasm > pit, "Chasm ({chasm}) must be brighter than Pit ({pit})");
        assert!(pit > abyss, "Pit ({pit}) must be brighter than Abyss ({abyss})");
        assert!(abyss > void_, "Abyss ({abyss}) must be brighter than Void ({void_})");
    }

    #[test]
    fn a_hole_is_dark_and_its_walls_go_down_in_ledges() {
        let path = one_tile_path();
        for style in 0..4u8 {
            let mut p = MockPainter::default();
            paint(&mut p, &path, &Material::new(Family::Special, style, 0, 0, 0));
            let tones: Vec<u32> = p.calls.iter().filter_map(|c| match c {
                PainterCall::FillPath(_, paint, _) => Some(brightness(paint.color)),
                _ => None,
            }).collect();
            assert_eq!(tones[0], brightness(palette(style).shadow), "style {style}");
            // What is painted last is nearest to the rim, and lightest.
            assert!(tones.windows(2).all(|w| w[0] <= w[1]), "style {style}");
            let mut tiers = tones.clone();
            tiers.dedup();
            assert_eq!(tiers.len(), 4, "style {style}");
        }
    }

    #[test]
    fn the_wall_goes_all_the_way_round() {
        let mut p = MockPainter::default();
        paint(&mut p, &one_tile_path(), &Material::new(Family::Special, 0, 0, 0, 0));
        // Of the first ledge: every piece begins where another ends.
        let first: Vec<&PathOps> = p.calls[1..].iter().filter_map(|c| match c {
            PainterCall::FillPath(path, _, _) => Some(path),
            _ => None,
        }).collect();
        let first = &first[..first.len() / 3];
        let at = |path: &PathOps, n: usize| match path.ops[n] {
            crate::painter::PathOp::MoveTo(v) | crate::painter::PathOp::LineTo(v) => v,
            _ => unreachable!(),
        };
        assert_eq!(at(first[0], 0), at(first[first.len() - 1], 1));
        assert_eq!(at(first[0], 3), at(first[first.len() - 1], 2));
    }

    #[test]
    fn the_far_wall_shows_more_than_the_near_one() {
        let mut p = MockPainter::default();
        paint(&mut p, &one_tile_path(), &Material::new(Family::Special, 0, 0, 0, 0));
        // The first ledge of all, along the top and along the bottom.
        let (mut top, mut low) = (0.0f32, 0.0f32);
        for c in &p.calls[1..] {
            if let PainterCall::FillPath(path, _, _) = c {
                let (_, y0, _, y1) = bounds(path).unwrap();
                if y0 == 0.0 && y1 < 16.0 {
                    top = top.max(y1);
                } else if y1 == 32.0 && y0 > 16.0 {
                    low = low.max(32.0 - y0);
                }
            }
        }
        assert!(top > low, "{top} {low}");
    }
}
