//! Skulls and bones lying about on a floor.
//!
//! Every one is drawn on its own: a skull is seen from the front, from
//! the side, without its jaw or broken, or it is that of a horned
//! beast; bones lie crossed, alone, broken, scattered, or still
//! together as ribs or a hand. All stays inside its tile.

use std::f32::consts::{PI, TAU};

use rand::Rng;
use rand_pcg::Pcg64Mcg;

use super::props::INK;
use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOps, Stroke, Vec2,
};

const CELL: f32 = 32.0;
const BONE: Color = Color::rgba(0xF1, 0xE8, 0xCE, 1.0);
const SHADE: Color = Color::rgba(0xD3, 0xC4, 0x9C, 1.0);
const FALLEN: Color = Color::rgba(0x2A, 0x24, 0x1C, 0.16);
/// Width of an outline, in pixels.
const LINE: f32 = 0.9;

type Points = [(f32, f32)];

/// Right halves of outlines, from the top down; a skull is one tall.
const CRANIUM: &Points = &[
    (0.0, -0.50), (0.24, -0.45), (0.40, -0.26), (0.41, -0.04), (0.35, 0.12),
    (0.27, 0.20), (0.23, 0.36), (0.0, 0.41),
];
const JAW: &Points = &[
    (0.0, 0.26), (0.30, 0.18), (0.27, 0.42), (0.16, 0.57), (0.0, 0.60),
];
const BEAST: &Points = &[
    (0.0, -0.36), (0.18, -0.36), (0.27, -0.20), (0.20, 0.00), (0.13, 0.20),
    (0.15, 0.38), (0.0, 0.47),
];
/// Whole outlines of a skull from the side, looking to the right.
const SIDE: &Points = &[
    (-0.44, -0.08), (-0.34, -0.34), (-0.06, -0.47), (0.23, -0.40),
    (0.37, -0.18), (0.36, -0.02), (0.44, 0.12), (0.41, 0.28), (0.16, 0.29),
    (0.04, 0.17), (-0.18, 0.20), (-0.38, 0.12),
];
const SIDE_JAW: &Points = &[
    (-0.04, 0.14), (0.06, 0.16), (0.13, 0.33), (0.40, 0.33), (0.39, 0.47),
    (0.20, 0.50), (0.02, 0.42),
];

/// A pen that draws about a point, turned and enlarged.
struct Pen<'a> {
    painter: &'a mut dyn Painter,
    at: Vec2,
    turn: f32,
    size: f32,
}

impl Pen<'_> {
    fn p(&self, (x, y): (f32, f32)) -> Vec2 {
        let (s, c) = self.turn.sin_cos();
        Vec2::new(
            self.at.x + (x * c - y * s) * self.size,
            self.at.y + (x * s + y * c) * self.size,
        )
    }

    /// A smooth closed line through some points.
    fn round(&self, points: &Points) -> PathOps {
        let n = points.len();
        let at = |i: usize| self.p(points[i % n]);
        let mut path = PathOps::new();
        path.move_to(at(0));
        for i in 0..n {
            let (a, b, c, d) = (at(i + n - 1), at(i), at(i + 1), at(i + 2));
            path.cubic_to(between(a, b, c), between(d, c, b), c);
        }
        path.close();
        path
    }

    fn body(&mut self, points: &Points, fill: Color) {
        let path = self.round(points);
        self.painter.fill_path(&path, &Paint::solid(fill), FillRule::Winding);
        self.painter.stroke_path(&path, &Paint::solid(INK), &stroke(LINE));
    }

    fn fill(&mut self, points: &Points, fill: Color) {
        let path = self.round(points);
        self.painter.fill_path(&path, &Paint::solid(fill), FillRule::Winding);
    }

    fn hole(&mut self, x: f32, y: f32, rx: f32, ry: f32, lean: f32) {
        let (s, c) = lean.sin_cos();
        let ring: Vec<(f32, f32)> = (0..8)
            .map(|i| {
                let (b, a) = (TAU * i as f32 / 8.0).sin_cos();
                let (a, b) = (a * rx, b * ry);
                (x + a * c - b * s, y + a * s + b * c)
            })
            .collect();
        self.fill(&ring, INK);
    }

    fn line(&mut self, points: &Points, color: Color, width: f32) {
        let mut path = PathOps::new();
        for (i, p) in points.iter().enumerate() {
            let p = self.p(*p);
            if i == 0 { path.move_to(p) } else { path.line_to(p) };
        }
        self.painter.stroke_path(&path, &Paint::solid(color), &stroke(width));
    }

    /// Upright strokes between teeth.
    fn teeth(&mut self, xs: &[f32], y0: f32, y1: f32) {
        for x in xs {
            self.line(&[(*x, y0), (*x, y1)], INK, 0.55);
        }
    }

    fn disc(&mut self, p: (f32, f32), r: f32, color: Color) {
        let c = self.p(p);
        self.painter.fill_circle(c.x, c.y, r, &Paint::solid(color));
    }

    /// A long bone from `a` to `b`, `width` pixels thick, with two knobs
    /// at each whole end. The ink goes first, under the whole of it, so
    /// that the outline has no line across.
    fn bone(&mut self, a: (f32, f32), b: (f32, f32), width: f32, whole: [bool; 2]) {
        let long = (b.0 - a.0).hypot(b.1 - a.1).max(1e-3);
        let (ux, uy) = ((b.0 - a.0) / long, (b.1 - a.1) / long);
        let (r, off) = (width * 0.62, width * 0.52 / self.size);
        for (color, more) in [(INK, LINE), (BONE, 0.0)] {
            self.line(&[a, b], color, width + 2.0 * more);
            for (end, whole) in [(a, whole[0]), (b, whole[1])] {
                if whole {
                    for side in [-off, off] {
                        let knob = (end.0 - uy * side, end.1 + ux * side);
                        self.disc(knob, r + more, color);
                    }
                }
            }
        }
        // The side away from the light.
        let (down, w) = (if ux >= 0.0 { 1.0 } else { -1.0 }, width * 0.25);
        let d = down * w / self.size;
        let on = |t: f32| (a.0 + ux * long * t - uy * d, a.1 + uy * long * t + ux * d);
        self.line(&[on(0.2), on(0.8)], SHADE, w);
    }

    /// A thin bone that bends through some points.
    fn curved(&mut self, points: &Points, width: f32) {
        let last = points.len() - 1;
        let at = |i: usize| self.p(points[i.min(last)]);
        let mut path = PathOps::new();
        path.move_to(at(0));
        for i in 0..last {
            let (a, b, c, d) = (at(i.max(1) - 1), at(i), at(i + 1), at(i + 2));
            path.cubic_to(between(a, b, c), between(d, c, b), c);
        }
        for (color, wide) in [(INK, width + 1.5 * LINE), (BONE, width)] {
            self.painter.stroke_path(&path, &Paint::solid(color), &stroke(wide));
        }
    }
}

/// The handle at `b` of a smooth curve that comes from `a` and goes on
/// to `c`.
fn between(a: Vec2, b: Vec2, c: Vec2) -> Vec2 {
    Vec2::new(b.x + (c.x - a.x) / 6.0, b.y + (c.y - a.y) / 6.0)
}

fn stroke(width: f32) -> Stroke {
    Stroke { width, line_cap: LineCap::Round, line_join: LineJoin::Round }
}

fn mirrored(half: &Points) -> Vec<(f32, f32)> {
    let inner = &half[1..half.len() - 1];
    let left = inner.iter().rev().map(|(x, y)| (-x, *y));
    half.iter().copied().chain(left).collect()
}

/// Paint a skull about `at`, `scale` times the usual size.
pub(super) fn skull(
    painter: &mut dyn Painter, rng: &mut Pcg64Mcg, at: Vec2, scale: f32,
) {
    let size = CELL * 0.46 * scale * rng.gen_range(0.9..1.08);
    // Some have rolled over.
    let turn = if rng.gen_bool(0.25) {
        rng.gen_range(0.6..1.7) * if rng.gen_bool(0.5) { 1.0 } else { -1.0 }
    } else {
        rng.gen_range(-0.35..0.35)
    };
    // It darkens the floor a little.
    painter.fill_ellipse(
        at.x + 0.8, at.y + size * 0.32, size * 0.46, size * 0.22,
        &Paint::solid(FALLEN),
    );
    let mut pen = Pen { painter, at, turn, size };
    match rng.gen_range(0..10) {
        0..=2 => front(&mut pen, false),
        3..=4 => front(&mut pen, true),
        5..=6 => side(&mut pen, rng.gen_bool(0.5), rng.gen_bool(0.6)),
        7..=8 => {
            front(&mut pen, false);
            crack(&mut pen, if rng.gen_bool(0.5) { 1.0 } else { -1.0 });
        }
        _ => {
            pen.turn *= 0.5;
            beast(&mut pen);
        }
    }
}

fn front(pen: &mut Pen, jaw: bool) {
    if jaw {
        pen.body(&mirrored(JAW), SHADE);
    }
    pen.body(&mirrored(CRANIUM), BONE);
    pen.fill(
        &[(0.35, -0.24), (0.37, -0.04), (0.31, 0.10), (0.20, 0.17), (0.29, -0.04)],
        SHADE,
    );
    pen.hole(-0.17, 0.0, 0.125, 0.115, -0.25);
    pen.hole(0.17, 0.0, 0.125, 0.115, 0.25);
    pen.fill(&[(0.0, 0.11), (0.06, 0.22), (0.0, 0.20), (-0.06, 0.22)], INK);
    pen.teeth(&[-0.12, 0.0, 0.12], 0.31, 0.40);
    if jaw {
        pen.teeth(&[-0.07, 0.07], 0.43, 0.48);
    }
}

fn side(pen: &mut Pen, left: bool, jaw: bool) {
    let way = |points: &Points| -> Vec<(f32, f32)> {
        let f = if left { -1.0 } else { 1.0 };
        points.iter().map(|(x, y)| (x * f, *y)).collect()
    };
    if jaw {
        pen.body(&way(SIDE_JAW), SHADE);
    }
    pen.body(&way(SIDE), BONE);
    pen.fill(
        &way(&[(-0.38, -0.02), (-0.30, 0.10), (-0.14, 0.15), (0.02, 0.11), (-0.18, 0.05)]),
        SHADE,
    );
    let eye = way(&[(0.20, 0.0), (0.37, 0.13)]);
    pen.hole(eye[0].0, eye[0].1, 0.11, 0.115, 0.0);
    pen.hole(eye[1].0, eye[1].1, 0.035, 0.06, 0.0);
    // The arch of the cheek, and the teeth.
    pen.line(&way(&[(-0.04, 0.10), (0.10, 0.15), (0.24, 0.16)]), INK, 0.6);
    for x in [0.22, 0.31] {
        pen.line(&way(&[(x, 0.22), (x, 0.28)]), INK, 0.55);
    }
}

fn crack(pen: &mut Pen, side: f32) {
    let at = |points: &Points| -> Vec<(f32, f32)> {
        points.iter().map(|(x, y)| (x * side, *y)).collect()
    };
    pen.fill(&at(&[(0.10, -0.42), (0.24, -0.38), (0.25, -0.26), (0.12, -0.27)]), INK);
    pen.line(
        &at(&[(0.14, -0.30), (0.03, -0.24), (0.07, -0.17), (-0.03, -0.11)]),
        INK, 0.6,
    );
}

fn beast(pen: &mut Pen) {
    for f in [-1.0, 1.0] {
        let horn: Vec<_> =
            [(0.12, -0.32), (0.33, -0.30), (0.47, -0.40), (0.50, -0.58),
             (0.38, -0.44), (0.27, -0.40), (0.12, -0.38)]
                .iter().map(|(x, y)| (x * f, *y)).collect();
        pen.body(&horn, SHADE);
    }
    pen.body(&mirrored(BEAST), BONE);
    for f in [-1.0, 1.0] {
        pen.hole(0.155 * f, -0.14, 0.05, 0.085, 0.3 * f);
        pen.hole(0.05 * f, 0.33, 0.025, 0.06, 0.2 * f);
    }
    pen.line(&[(0.0, -0.22), (0.01, 0.08)], SHADE, 0.9);
}

/// Paint some bones about `at`.
pub(super) fn bones(painter: &mut dyn Painter, rng: &mut Pcg64Mcg, at: Vec2) {
    let kind = rng.gen_range(0..12);
    let turn = rng.gen_range(0.0..TAU);
    let mut pen = Pen { painter, at, turn, size: CELL };
    match kind {
        0..=2 => crossed(&mut pen, rng),
        3..=4 => alone(&mut pen, rng),
        5..=6 => broken(&mut pen, rng),
        7..=8 => scattered(&mut pen, rng),
        9..=10 => {
            pen.turn = rng.gen_range(-0.5..0.5);
            ribs(&mut pen, rng);
        }
        _ => hand(&mut pen),
    }
}

/// The ends of a bone about a point.
fn ends(c: (f32, f32), angle: f32, long: f32) -> ((f32, f32), (f32, f32)) {
    let (s, k) = angle.sin_cos();
    let (dx, dy) = (k * long / 2.0, s * long / 2.0);
    ((c.0 - dx, c.1 - dy), (c.0 + dx, c.1 + dy))
}

fn crossed(pen: &mut Pen, rng: &mut Pcg64Mcg) {
    let apart = rng.gen_range(0.9..2.0);
    for (i, angle) in [0.0, apart].into_iter().enumerate() {
        let c = (rng.gen_range(-0.04..0.04), rng.gen_range(-0.04..0.04));
        let (a, b) = ends(c, angle, rng.gen_range(0.44..0.56) - 0.06 * i as f32);
        pen.bone(a, b, 2.3, [true; 2]);
    }
}

fn alone(pen: &mut Pen, rng: &mut Pcg64Mcg) {
    let (a, b) = ends((0.0, -0.05), 0.0, rng.gen_range(0.48..0.60));
    pen.bone(a, b, 2.8, [true; 2]);
    let (a, b) = ends((rng.gen_range(-0.12..0.12), 0.16), 0.25, 0.17);
    pen.bone(a, b, 1.6, [true; 2]);
}

fn broken(pen: &mut Pen, rng: &mut Pcg64Mcg) {
    let lean = rng.gen_range(0.2..0.6);
    let (s, c) = f32::sin_cos(lean);
    pen.bone((-0.29, 0.0), (-0.05, 0.02), 2.6, [true, false]);
    pen.bone((0.07 + 0.22 * c, 0.05 + 0.22 * s), (0.07, 0.05), 2.6, [true, false]);
    // Splinters.
    for (x, y) in [(0.0, -0.09), (0.05, 0.17)] {
        pen.curved(&[(x, y), (x + 0.04, y + 0.02)], 0.7);
    }
}

fn scattered(pen: &mut Pen, rng: &mut Pcg64Mcg) {
    let many = rng.gen_range(3..=4);
    for i in 0..many {
        let (s, c) = (TAU * i as f32 / many as f32).sin_cos();
        let far = rng.gen_range(0.17..0.23);
        let (a, b) = ends(
            (c * far, s * far), rng.gen_range(0.0..PI), rng.gen_range(0.16..0.28),
        );
        pen.bone(a, b, 1.8, [true; 2]);
    }
    // One of the back.
    pen.disc((0.0, 0.0), 2.4, INK);
    pen.disc((0.0, 0.0), 1.6, BONE);
    pen.disc((0.0, 0.0), 0.6, INK);
}

fn ribs(pen: &mut Pen, rng: &mut Pcg64Mcg) {
    let lost = rng.gen_range(0..8);
    for i in 0..4 {
        let y = -0.23 + 0.135 * i as f32;
        let wide = [0.20, 0.27, 0.27, 0.21][i];
        for (n, f) in [-1.0, 1.0].into_iter().enumerate() {
            // One has broken off short.
            let points: &Points = &[
                (0.0, y), (0.6 * wide * f, y - 0.045), (wide * f, y + 0.03),
                (0.95 * wide * f, y + 0.11), (0.68 * wide * f, y + 0.15),
            ];
            let kept = if i * 2 + n == lost { 2 } else { 5 };
            pen.curved(&points[..kept], 0.9);
        }
    }
    pen.curved(&[(0.0, -0.31), (0.015, 0.0), (0.0, 0.31)], 1.7);
    for i in 0..7 {
        let y = -0.27 + 0.09 * i as f32;
        pen.line(&[(-0.028, y), (0.034, y)], INK, 0.5);
    }
}

fn hand(pen: &mut Pen) {
    pen.bone((-0.36, -0.035), (-0.09, -0.03), 1.8, [true; 2]);
    pen.bone((-0.35, 0.065), (-0.09, 0.05), 1.6, [true; 2]);
    for (i, long) in [0.20, 0.27, 0.30, 0.27, 0.20].into_iter().enumerate() {
        let angle = (i as f32 - 2.0) * 0.36;
        let (s, c) = angle.sin_cos();
        let on = |t: f32| (t * c, 0.01 + t * s);
        pen.curved(&[on(0.04), on(long * 0.55)], 1.0);
        pen.curved(&[on(long * 0.55 + 0.06), on(long + 0.05)], 0.8);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::test_util::{MockPainter, PainterCall};
    use crate::painter::PathOp;
    use rand::SeedableRng;

    /// How far from their point the drawings of some seeds reach, and
    /// how many there are that differ.
    fn drawn(draw: impl Fn(&mut MockPainter, &mut Pcg64Mcg)) -> (f32, usize) {
        let (mut far, mut kinds) = (0.0_f32, std::collections::BTreeSet::new());
        for seed in 0..300 {
            let mut p = MockPainter::default();
            draw(&mut p, &mut Pcg64Mcg::seed_from_u64(seed));
            for call in &p.calls {
                match call {
                    PainterCall::FillCircle(x, y, r, _) => {
                        far = far.max(x.abs() + r).max(y.abs() + r);
                    }
                    PainterCall::FillPath(path, ..)
                    | PainterCall::StrokePath(path, ..) => {
                        for op in &path.ops {
                            if let PathOp::MoveTo(v) | PathOp::LineTo(v)
                                | PathOp::CubicTo(_, _, v) = op
                            {
                                far = far.max(v.x.abs()).max(v.y.abs());
                            }
                        }
                    }
                    _ => {}
                }
            }
            kinds.insert(p.calls.len());
        }
        (far, kinds.len())
    }

    #[test]
    fn skulls_differ_and_stay_in_their_tile() {
        let (far, kinds) = drawn(|p, rng| skull(p, rng, Vec2::new(0.0, 0.0), 1.0));
        assert!(far < CELL * 0.40, "{far}");
        assert!(kinds >= 5, "{kinds}");
    }

    #[test]
    fn bones_differ_and_stay_in_their_tile() {
        let (far, kinds) = drawn(|p, rng| bones(p, rng, Vec2::new(0.0, 0.0)));
        assert!(far < CELL * 0.45, "{far}");
        assert!(kinds >= 5, "{kinds}");
    }
}
