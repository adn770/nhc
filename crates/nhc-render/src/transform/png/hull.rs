//! The walls of a deck, and what runs along it.
//!
//! A ship has a double skin with ribs between its plates, and thin
//! double walls inside. Pipes, ducts, cables, stripes and tracks follow
//! an open line, and so do the chains, roots, fissures and carved bands
//! of older places; `WallMaterial.tone` gives their width in tenths of a
//! square.

use crate::ir::WallTreatment;
use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, PathOp, PathOps, Painter,
    Stroke, Vec2,
};

const CELL: f32 = 32.0;
pub(super) const HULL_WIDTH: f32 = 13.0;
pub(super) const BULKHEAD_WIDTH: f32 = 6.5;
const DARK: Color = Color::rgba(0x1E, 0x24, 0x2A, 1.0);
const BARK: Color = Color::rgba(0x7A, 0x5C, 0x3E, 1.0);
const SHADE: Color = Color::rgba(0x1E, 0x24, 0x2A, 0.35);
const BOX: Color = Color::rgba(0x62, 0x82, 0x50, 1.0);
const BOX_TOP: Color = Color::rgba(0x86, 0xA4, 0x68, 1.0);
const PALE: Color = Color::rgba(0xF4, 0xEE, 0xDF, 1.0);

/// The treatments that are painted here.
pub(super) fn is_deck(treatment: WallTreatment) -> bool {
    treatment.0 >= WallTreatment::Hull.0 && treatment.0 <= WallTreatment::ClippedHedge.0
}

fn stroke(
    painter: &mut dyn Painter, path: &PathOps, color: Color, width: f32, cap: LineCap,
) {
    painter.stroke_path(
        path, &Paint::solid(color),
        &Stroke { width, line_cap: cap, line_join: LineJoin::Round });
}

/// The lines of a path, closed ones back at their start.
fn lines(path: &PathOps) -> Vec<Vec<Vec2>> {
    let mut out: Vec<Vec<Vec2>> = Vec::new();
    for op in &path.ops {
        match *op {
            PathOp::MoveTo(p) => out.push(vec![p]),
            PathOp::LineTo(p) | PathOp::QuadTo(_, p) | PathOp::CubicTo(_, _, p) => {
                if let Some(l) = out.last_mut() { l.push(p) }
            }
            PathOp::Close => {
                if let Some(l) = out.last_mut() { let p = l[0]; l.push(p) }
            }
        }
    }
    out
}

/// Places every `pitch` along a line, with the way it goes there. They
/// are spread evenly, the first one half a step in.
fn steps(line: &[Vec2], pitch: f32) -> Vec<(Vec2, Vec2)> {
    let total: f32 = line.windows(2).map(|w| dist(w[0], w[1])).sum();
    let n = (total / pitch).round().max(1.0);
    let step = total / n;
    let (mut out, mut next, mut gone) = (Vec::new(), step / 2.0, 0.0);
    for w in line.windows(2) {
        let len = dist(w[0], w[1]);
        while len > 1e-4 && next <= gone + len {
            let t = (next - gone) / len;
            let u = Vec2::new((w[1].x - w[0].x) / len, (w[1].y - w[0].y) / len);
            out.push((
                Vec2::new(w[0].x + u.x * len * t, w[0].y + u.y * len * t), u));
            next += step;
        }
        gone += len;
    }
    out
}

fn dist(a: Vec2, b: Vec2) -> f32 {
    ((a.x - b.x).powi(2) + (a.y - b.y).powi(2)).sqrt()
}

/// `along` the way and `across` it from a place.
fn off(at: Vec2, u: Vec2, along: f32, across: f32) -> Vec2 {
    Vec2::new(
        at.x + u.x * along - u.y * across, at.y + u.y * along + u.x * across)
}

/// Short lines across every line of the path.
fn rungs(path: &PathOps, pitch: f32, half: f32, slant: f32) -> PathOps {
    let mut out = PathOps::new();
    for line in lines(path) {
        for (at, u) in steps(&line, pitch) {
            out.move_to(off(at, u, -slant, -half));
            out.line_to(off(at, u, slant, half));
        }
    }
    out
}

/// A plate across each end of the lines.
fn ends(path: &PathOps, half: f32) -> PathOps {
    let mut out = PathOps::new();
    for line in lines(path) {
        let n = line.len();
        if n < 2 {
            continue;
        }
        for (at, to) in [(line[0], line[1]), (line[n - 1], line[n - 2])] {
            let len = dist(at, to).max(1e-4);
            let u = Vec2::new((to.x - at.x) / len, (to.y - at.y) / len);
            out.move_to(off(at, u, 0.0, -half));
            out.line_to(off(at, u, 0.0, half));
        }
    }
    out
}

/// The path moved aside.
fn aside(path: &PathOps, by: f32) -> PathOps {
    let mut out = PathOps::new();
    for line in lines(path) {
        let n = line.len();
        for i in 0..n {
            let (a, b) = (line[i.saturating_sub(1)], line[(i + 1).min(n - 1)]);
            let len = dist(a, b).max(1e-4);
            let u = Vec2::new((b.x - a.x) / len, (b.y - a.y) / len);
            let p = off(line[i], u, 0.0, by);
            if i == 0 { out.move_to(p) } else { out.line_to(p) };
        }
    }
    out
}

/// The length of a line.
fn length(line: &[Vec2]) -> f32 {
    line.windows(2).map(|w| dist(w[0], w[1])).sum()
}

/// A number from 0 to 1 that is always the same at a place.
fn chance(at: Vec2, salt: u32) -> f32 {
    let mut h = (at.x * 8.0).round() as i32 as u32;
    h = h.wrapping_mul(0x9E37_79B1) ^ ((at.y * 8.0).round() as i32 as u32);
    h = h.wrapping_mul(0x85EB_CA77) ^ salt.wrapping_mul(0xC2B2_AE3D);
    h ^= h >> 15;
    h = h.wrapping_mul(0x27D4_EB2F);
    h ^= h >> 13;
    (h % 10_000) as f32 / 10_000.0
}

/// A body along a line: how wide it is at each part of the way, and how
/// far it strays, both as told by functions of 0 to 1 and the place.
fn body(
    line: &[Vec2], pitch: f32, wide: &dyn Fn(f32) -> f32,
    stray: &dyn Fn(Vec2, u32) -> f32,
) -> PathOps {
    let mut out = PathOps::new();
    let n = line.len();
    if n < 2 {
        return out;
    }
    let mut spots = vec![(line[0], way(line[0], line[1]))];
    spots.extend(steps(line, pitch));
    spots.push((line[n - 1], way(line[n - 2], line[n - 1])));
    let last = (spots.len() - 1) as f32;
    let side = |i: usize, by: f32, salt: u32| {
        let (at, u) = spots[i];
        let half = wide(i as f32 / last) / 2.0;
        off(at, u, 0.0, by * half * (1.0 + stray(at, salt)) + half * stray(at, 9))
    };
    out.move_to(side(0, -1.0, 1));
    for i in 1..spots.len() {
        out.line_to(side(i, -1.0, 1));
    }
    for i in (0..spots.len()).rev() {
        out.line_to(side(i, 1.0, 2));
    }
    out.close();
    out
}

fn way(a: Vec2, b: Vec2) -> Vec2 {
    let len = dist(a, b).max(1e-4);
    Vec2::new((b.x - a.x) / len, (b.y - a.y) / len)
}

/// An oval lying along the way.
fn oval(out: &mut PathOps, at: Vec2, u: Vec2, long: f32, wide: f32) {
    for i in 0..14 {
        let a = i as f32 / 14.0 * std::f32::consts::TAU;
        let p = off(at, u, a.cos() * long / 2.0, a.sin() * wide / 2.0);
        if i == 0 { out.move_to(p) } else { out.line_to(p) };
    }
    out.close();
}

fn chain(path: &PathOps, w: f32, light: Color, painter: &mut dyn Painter) {
    let (mut flat, mut edge) = (PathOps::new(), PathOps::new());
    for line in lines(path) {
        for (i, (at, u)) in steps(&line, w * 0.95).into_iter().enumerate() {
            if i % 2 == 0 {
                oval(&mut flat, at, u, w * 1.5, w);
            } else {
                edge.move_to(off(at, u, -w * 0.6, 0.0));
                edge.line_to(off(at, u, w * 0.6, 0.0));
            }
        }
    }
    stroke(painter, &flat, DARK, w * 0.34 + 1.4, LineCap::Round);
    stroke(painter, &flat, light, w * 0.34 - 0.4, LineCap::Round);
    stroke(painter, &edge, DARK, w * 0.4 + 1.0, LineCap::Round);
}

/// Thick where the line begins, and thin where it ends.
fn root(path: &PathOps, w: f32, painter: &mut dyn Painter) {
    let stray = |at: Vec2, salt: u32| (chance(at, salt) - 0.5) * 0.7;
    let mut all = Vec::new();
    for line in lines(path) {
        let total = length(&line);
        let spots = steps(&line, CELL * 0.8);
        let n = spots.len() as f32;
        for (i, &(at, u)) in spots.iter().enumerate() {
            let left = 1.0 - i as f32 / n;
            if i == 0 || chance(at, 3) < 0.35 {
                continue;
            }
            // Rootlets go forward and to one side.
            let to = if chance(at, 4) < 0.5 { -1.0 } else { 1.0 };
            let far = (CELL * (0.5 + chance(at, 5) * 0.7)).min(total * 0.3)
                * (0.4 + left * 0.6);
            let twig = [at, off(at, u, far * 0.5, to * far * 0.35),
                        off(at, u, far * 0.8, to * far * 0.9)];
            all.push(body(&twig, CELL * 0.2, &|t| w * 0.45 * left * (1.0 - t) + 0.8,
                          &stray));
        }
        all.push(body(&line, CELL * 0.35, &|t| w * (1.0 - t * 0.88), &stray));
    }
    for part in &all {
        stroke(painter, part, DARK, 2.2, LineCap::Round);
    }
    for part in &all {
        painter.fill_path(part, &Paint::solid(BARK), FillRule::Winding);
    }
}

/// A break in the floor, wide in the middle and closed at its ends.
fn fissure(path: &PathOps, w: f32, painter: &mut dyn Painter) {
    let mut cracks = PathOps::new();
    for line in lines(path) {
        let whole = dist(line[0], line[line.len() - 1]) < 1e-3;
        let wide = |t: f32| if whole { w * 0.8 } else {
            w * (t * std::f32::consts::PI).sin().max(0.0).powf(0.6) };
        let jagged = body(&line, CELL * 0.24, &wide,
                          &|at, salt| (chance(at, salt) - 0.5) * 1.3);
        stroke(painter, &jagged, SHADE, 3.0, LineCap::Round);
        painter.fill_path(&jagged, &Paint::solid(DARK), FillRule::Winding);
        for (at, u) in steps(&line, CELL * 0.9) {
            if chance(at, 6) < 0.3 {
                continue;
            }
            let to = if chance(at, 7) < 0.5 { -1.0 } else { 1.0 };
            let far = w * 0.4 + CELL * (0.2 + 0.4 * chance(at, 8));
            cracks.move_to(at);
            cracks.line_to(off(at, u, far * 0.5, to * far * 0.5));
            cracks.line_to(off(at, u, far * 0.6, to * far));
        }
    }
    stroke(painter, &cracks, DARK, 1.1, LineCap::Round);
}

/// Two strands over and under each other, between two lines.
fn braid(path: &PathOps, w: f32, light: Color, painter: &mut dyn Painter) {
    stroke(painter, path, PALE, w, LineCap::Butt);
    for by in [-w / 2.0, w / 2.0] {
        stroke(painter, &aside(path, by), DARK, 1.2, LineCap::Butt);
    }
    // One half of a crossing after another, so that each strand is now
    // above and now below.
    let parts = 6;
    for line in lines(path) {
        let turns = (length(&line) / (w * 1.3)).round().max(1.0) as usize;
        let spots = steps(&line, length(&line) / (turns * parts * 2) as f32);
        for half in 0..turns * 2 {
            for strand in 0..2 {
                let up = if (half + strand) % 2 == 0 { 1.0 } else { -1.0 };
                let mut bow = PathOps::new();
                for k in 0..=parts {
                    let i = (half * parts + k).min(spots.len() - 1);
                    let (at, u) = spots[i];
                    let a = k as f32 / parts as f32 * std::f32::consts::PI;
                    let p = off(at, u, 0.0, up * (a.sin() * w * 0.3));
                    if k == 0 { bow.move_to(p) } else { bow.line_to(p) };
                }
                stroke(painter, &bow, DARK, w * 0.17 + 1.4, LineCap::Butt);
                stroke(painter, &bow, light, w * 0.17 - 0.2, LineCap::Butt);
            }
        }
    }
}

/// Blocks of stone end to end, with their shade on the ground.
fn kerb(path: &PathOps, w: f32, painter: &mut dyn Painter) {
    stroke(painter, path, SHADE, w + 4.0, LineCap::Butt);
    stroke(painter, path, DARK, w + 1.6, LineCap::Butt);
    stroke(painter, path, PALE, w - 0.4, LineCap::Butt);
    stroke(painter, &rungs(path, CELL * 0.55, w / 2.0, 0.0), DARK, 0.8,
           LineCap::Butt);
}

/// Box cut low, a little lumpy all the same, and lit from above.
fn clipped_hedge(path: &PathOps, w: f32, painter: &mut dyn Painter) {
    let mut tufts = Vec::new();
    for line in lines(path) {
        for (i, (at, u)) in steps(&line, w * 0.42).into_iter().enumerate() {
            let side = (chance(at, i as u32) - 0.5) * w * 0.16;
            let r = w * (0.44 + 0.10 * chance(at, i as u32 + 7));
            tufts.push((off(at, u, 0.0, side), r));
        }
    }
    for (grow, color) in [(2.6, SHADE), (0.9, DARK), (0.0, BOX), (-2.0, BOX_TOP)] {
        let mut all = PathOps::new();
        for &(at, r) in &tufts {
            // The top is seen a little to the north of its foot.
            let up = if grow < 0.0 { -w * 0.07 } else { 0.0 };
            let r = (r + grow).max(0.8);
            for k in 0..10 {
                let a = std::f32::consts::TAU * k as f32 / 10.0;
                let p = Vec2::new(at.x + r * a.cos(), at.y + up + r * a.sin());
                if k == 0 { all.move_to(p) } else { all.line_to(p) };
            }
            all.close();
        }
        painter.fill_path(&all, &Paint::solid(color), FillRule::Winding);
    }
}

/// Strokes of each sign, from -1 to 1: along the way, and across it.
const SIGNS: [&[[f32; 4]]; 9] = [
    &[[-0.6, -1.0, -0.6, 1.0], [-0.6, -1.0, 0.6, -0.4], [-0.6, 0.0, 0.6, 0.6]],
    &[[-0.6, 1.0, 0.0, -1.0], [0.0, -1.0, 0.6, 1.0]],
    &[[0.0, -1.0, 0.0, 1.0], [-0.6, -0.4, 0.6, 0.4]],
    &[[-0.6, -1.0, 0.6, 1.0], [-0.6, 1.0, 0.6, -1.0]],
    &[[0.0, -1.0, 0.0, 1.0], [0.0, -1.0, -0.6, -0.3], [0.0, -1.0, 0.6, -0.3]],
    &[[-0.6, -1.0, -0.6, 1.0], [0.6, -1.0, 0.6, 1.0], [-0.6, -0.4, 0.6, 0.4]],
    &[[-0.4, -1.0, 0.5, 0.0], [0.5, 0.0, -0.4, 1.0]],
    &[[0.0, -1.0, 0.6, 0.0], [0.6, 0.0, 0.0, 1.0], [0.0, 1.0, -0.6, 0.0],
      [-0.6, 0.0, 0.0, -1.0]],
    &[[-0.4, -1.0, -0.4, 1.0], [-0.4, 0.0, 0.6, -0.8], [-0.4, 0.0, 0.6, 0.8]],
];

fn runes(path: &PathOps, w: f32, painter: &mut dyn Painter) {
    stroke(painter, path, PALE, w, LineCap::Butt);
    for by in [-w / 2.0, w / 2.0] {
        stroke(painter, &aside(path, by), DARK, 1.2, LineCap::Butt);
    }
    let mut signs = PathOps::new();
    for line in lines(path) {
        for (at, u) in steps(&line, w * 0.8) {
            let sign = SIGNS[(chance(at, 1) * SIGNS.len() as f32) as usize];
            for s in sign {
                signs.move_to(off(at, u, s[0] * w * 0.3, s[1] * w * 0.3));
                signs.line_to(off(at, u, s[2] * w * 0.3, s[3] * w * 0.3));
            }
        }
    }
    stroke(painter, &signs, DARK, (w * 0.09).max(1.0), LineCap::Round);
}

pub(super) fn draw(
    path: &PathOps, treatment: WallTreatment, tone: u8, light: Color,
    painter: &mut dyn Painter,
) {
    let wide = |default: f32| {
        if tone == 0 { default * CELL } else { f32::from(tone) * CELL / 10.0 }
    };
    let butt = LineCap::Butt;
    match treatment {
        WallTreatment::Hull => {
            stroke(painter, path, DARK, HULL_WIDTH, butt);
            stroke(painter, path, light, HULL_WIDTH - 5.0, butt);
            stroke(painter, &rungs(path, CELL * 0.75, HULL_WIDTH / 2.0 - 2.0, 0.0),
                   DARK, 1.5, butt);
        }
        WallTreatment::Bulkhead => {
            stroke(painter, path, DARK, BULKHEAD_WIDTH, LineCap::Square);
            stroke(painter, path, light, BULKHEAD_WIDTH - 4.4, LineCap::Square);
        }
        WallTreatment::Pipe => {
            let w = wide(0.3);
            stroke(painter, path, DARK, w, butt);
            stroke(painter, path, light, w - 2.4, butt);
            // Collars, where its lengths are joined.
            stroke(painter, &rungs(path, CELL * 1.5, w / 2.0 + 1.6, 0.0), DARK, 3.0, butt);
            stroke(painter, &ends(path, w / 2.0 + 1.6), DARK, 3.0, butt);
        }
        WallTreatment::Cable => {
            let w = wide(0.2);
            for by in [-w / 2.0, 0.0, w / 2.0] {
                stroke(painter, &aside(path, by), DARK, 1.1, LineCap::Round);
            }
            stroke(painter, &rungs(path, CELL * 2.0, w / 2.0 + 1.4, 0.0), DARK, 2.0, butt);
        }
        WallTreatment::Duct => {
            let w = wide(0.8);
            stroke(painter, path, DARK, w, butt);
            stroke(painter, path, light, w - 2.4, butt);
            stroke(painter, &rungs(path, CELL * 0.3, w / 2.0 - 1.2, 0.0), DARK, 0.7, butt);
            stroke(painter, &ends(path, w / 2.0), DARK, 2.0, butt);
        }
        WallTreatment::Stripe => {
            let w = wide(0.25);
            stroke(painter, path, DARK, w, butt);
            stroke(painter, path, light, w - 1.4, butt);
            stroke(painter, &rungs(path, CELL * 0.3, w / 2.0, w / 2.0), DARK, 2.6, butt);
        }
        WallTreatment::Chain => chain(path, wide(0.25), light, painter),
        WallTreatment::Root => root(path, wide(0.5), painter),
        WallTreatment::Fissure => fissure(path, wide(0.4), painter),
        WallTreatment::Groove => {
            // Cut into the stone: dark on one side, lit on the other.
            let w = wide(0.12);
            stroke(painter, path, SHADE, w + 1.6, butt);
            stroke(painter, path, DARK, (w * 0.5).max(1.2), butt);
        }
        WallTreatment::Braid => braid(path, wide(0.5), light, painter),
        WallTreatment::Runes => runes(path, wide(0.6), painter),
        WallTreatment::Kerb => kerb(path, wide(0.2), painter),
        WallTreatment::ClippedHedge => clipped_hedge(path, wide(0.45), painter),
        _ => {
            let w = wide(0.7);
            stroke(painter, &rungs(path, CELL * 0.45, w / 2.0, 0.0), DARK, 1.0, butt);
            for by in [-w / 3.0, w / 3.0] {
                stroke(painter, &aside(path, by), DARK, 2.0, butt);
            }
            let mut lamps = PathOps::new();
            for line in lines(path) {
                for (at, u) in steps(&line, CELL * 0.9) {
                    lamps.move_to(off(at, u, -2.0, 0.0));
                    for (a, c) in [(0.0, -2.0), (2.0, 0.0), (0.0, 2.0)] {
                        lamps.line_to(off(at, u, a, c));
                    }
                    lamps.close();
                }
            }
            painter.fill_path(&lamps, &Paint::solid(DARK), FillRule::Winding);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::test_util::MockPainter;

    fn bend() -> PathOps {
        let mut p = PathOps::new();
        p.move_to(Vec2::new(0.0, 0.0));
        p.line_to(Vec2::new(96.0, 0.0));
        p.line_to(Vec2::new(96.0, 64.0));
        p
    }

    #[test]
    fn everything_of_a_deck_is_drawn_here() {
        for t in WallTreatment::Hull.0..=WallTreatment::ClippedHedge.0 {
            let t = WallTreatment(t);
            assert!(is_deck(t) && t.variant_name().is_some());
            let mut p = MockPainter::default();
            draw(&bend(), t, 0, DARK, &mut p);
            assert!(p.calls.len() >= 2, "{t:?}");
        }
        assert!(!is_deck(WallTreatment::DrystoneLowWall));
    }

    #[test]
    fn a_body_is_as_wide_as_it_is_told() {
        let line = [Vec2::new(0.0, 0.0), Vec2::new(100.0, 0.0)];
        let shape = body(&line, 10.0, &|t| 20.0 * (1.0 - t), &|_, _| 0.0);
        let ring = &lines(&shape)[0];
        let at = |x: f32| ring.iter().filter(|p| (p.x - x).abs() < 0.1)
            .map(|p| p.y.abs()).fold(0.0, f32::max);
        assert_eq!(at(0.0), 10.0);
        assert!(at(100.0) < 0.01);
    }

    #[test]
    fn chance_is_the_same_every_time_and_spreads() {
        let at = |i: i32| chance(Vec2::new(i as f32 * 3.0, 7.0), 1);
        assert_eq!(at(4), at(4));
        let low = (0..1000).filter(|&i| at(i) < 0.5).count();
        assert!((400..600).contains(&low), "{low}");
    }

    #[test]
    fn steps_are_even_and_turn_with_the_line() {
        let found = steps(&lines(&bend())[0], 32.0);
        assert_eq!(found.len(), 5);
        assert_eq!((found[0].0.x, found[0].0.y), (16.0, 0.0));
        assert_eq!((found[4].0.x, found[4].0.y), (96.0, 48.0));
        assert_eq!((found[4].1.x, found[4].1.y), (0.0, 1.0));
    }

    #[test]
    fn pipes_are_closed_at_both_ends() {
        let plates = lines(&ends(&bend(), 4.0));
        assert_eq!(plates.len(), 2);
        assert_eq!((plates[0][0].x, plates[0][0].y.abs()), (0.0, 4.0));
        assert_eq!((plates[1][0].y, (plates[1][0].x - 96.0).abs()), (64.0, 4.0));
    }

    #[test]
    fn a_closed_wall_has_ribs_all_round() {
        let mut p = bend();
        p.close();
        assert!(lines(&p)[0].len() == 4);
    }
}
