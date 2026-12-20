//! The walls of a deck, and what runs along it.
//!
//! A ship has a double skin with ribs between its plates, and thin
//! double walls inside. Pipes, ducts, cables, stripes and tracks follow
//! an open line; `WallMaterial.tone` gives their width in tenths of a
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

/// The treatments that are painted here.
pub(super) fn is_deck(treatment: WallTreatment) -> bool {
    treatment.0 >= WallTreatment::Hull.0 && treatment.0 <= WallTreatment::Track.0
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
        for t in WallTreatment::Hull.0..=WallTreatment::Track.0 {
            let t = WallTreatment(t);
            assert!(is_deck(t) && t.variant_name().is_some());
            let mut p = MockPainter::default();
            draw(&bend(), t, 0, DARK, &mut p);
            assert!(p.calls.len() >= 2, "{t:?}");
        }
        assert!(!is_deck(WallTreatment::DrystoneLowWall));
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
