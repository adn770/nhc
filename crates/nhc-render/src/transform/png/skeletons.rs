//! The bones of great beasts, as they lie in the wild.
//!
//! Each is one drawing about the middle of its square, that a map makes
//! as large as the beast was. The head is always at (`HEAD`, 0), to the
//! west, so that a place can be laid out about it. Lengths are in tiles.

use super::props::INK;
use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOps, Stroke,
    Vec2,
};

const CELL: f32 = 32.0;
const BONE: Color = Color::rgba(0xF1, 0xE8, 0xCE, 1.0);
const OLD: Color = Color::rgba(0xD3, 0xC4, 0x9C, 1.0);
const SHADE: Color = Color::rgba(0x2A, 0x24, 0x1C, 0.20);
const HEAD: f32 = -0.40;

type P = (f32, f32);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Skeleton {
    Beast,
    Serpent,
    Dragon,
    Whale,
}

pub(super) fn named(name: &str) -> Option<Skeleton> {
    Some(match name {
        "beast-skeleton" => Skeleton::Beast,
        "serpent-skeleton" => Skeleton::Serpent,
        "dragon-skeleton" => Skeleton::Dragon,
        "whale-skeleton" => Skeleton::Whale,
        _ => return None,
    })
}

/// Draw one about (`x`, `y`), in pixels; `turn` is what the painter has
/// been turned by, for the shade to fall as all others do.
pub(super) fn paint(
    kind: Skeleton, painter: &mut dyn Painter, x: f32, y: f32, turn: f32,
    pen: f32,
) {
    let (sin, cos) = turn.sin_cos();
    let (dx, dy) = (0.011, 0.013);
    let mut d = Digger {
        painter, x, y, pen,
        fall: (dx * cos + dy * sin, dy * cos - dx * sin),
        pieces: Vec::new(),
    };
    match kind {
        Skeleton::Beast => d.beast(),
        Skeleton::Serpent => d.serpent(),
        Skeleton::Dragon => d.dragon(),
        Skeleton::Whale => d.whale(),
    }
    d.show();
}

struct Digger<'a> {
    painter: &'a mut dyn Painter,
    x: f32,
    y: f32,
    pen: f32,
    fall: P,
    pieces: Vec<(Vec<P>, Color)>,
}

fn add(a: P, u: P, along: f32, across: f32) -> P {
    (a.0 + u.0 * along - u.1 * across, a.1 + u.1 * along + u.0 * across)
}

fn unit(a: P, b: P) -> P {
    let (x, y) = (b.0 - a.0, b.1 - a.1);
    let n = x.hypot(y).max(1e-6);
    (x / n, y / n)
}

/// A smooth line through some points.
fn smooth(points: &[P], each: usize) -> Vec<P> {
    let n = points.len();
    let mut out = Vec::new();
    for i in 0..n - 1 {
        let (a, b) = (points[i.saturating_sub(1)], points[i]);
        let (c, d) = (points[i + 1], points[(i + 2).min(n - 1)]);
        for k in 0..each {
            let t = k as f32 / each as f32;
            let f = |a: f32, b: f32, c: f32, d: f32| {
                0.5 * (2.0 * b + (c - a) * t
                    + (2.0 * a - 5.0 * b + 4.0 * c - d) * t * t
                    + (3.0 * b - a - 3.0 * c + d) * t * t * t)
            };
            out.push((f(a.0, b.0, c.0, d.0), f(a.1, b.1, c.1, d.1)));
        }
    }
    out.push(points[n - 1]);
    out
}

/// `count` places spread evenly on a line, with the way it goes there.
fn along(line: &[P], count: usize) -> Vec<(P, P)> {
    let far = |a: P, b: P| (b.0 - a.0).hypot(b.1 - a.1);
    let total: f32 = line.windows(2).map(|w| far(w[0], w[1])).sum();
    let (mut out, mut gone) = (Vec::new(), 0.0);
    for w in line.windows(2) {
        let len = far(w[0], w[1]);
        while out.len() < count {
            let next = total * (out.len() as f32 + 0.5) / count as f32;
            if next > gone + len {
                break;
            }
            let u = unit(w[0], w[1]);
            out.push((add(w[0], u, next - gone, 0.0), u));
        }
        gone += len;
    }
    out
}

impl Digger<'_> {
    fn bone(&mut self, points: Vec<P>) {
        self.pieces.push((points, BONE));
    }

    /// Something that tapers along a curve.
    fn horn(&mut self, curve: &[P], from: f32, to: f32) {
        let line = smooth(curve, 6);
        let n = line.len();
        let (mut left, mut right) = (Vec::new(), Vec::new());
        for i in 0..n {
            let u = unit(line[i.saturating_sub(1)], line[(i + 1).min(n - 1)]);
            let w = from + (to - from) * i as f32 / (n - 1) as f32;
            left.push(add(line[i], u, 0.0, w));
            right.push(add(line[i], u, 0.0, -w));
        }
        right.reverse();
        left.extend(right);
        self.bone(left);
    }

    /// A long bone, with a knob at each end.
    fn limb(&mut self, a: P, b: P, w: f32) {
        let u = unit(a, b);
        let len = (b.0 - a.0).hypot(b.1 - a.1);
        let mut out = Vec::new();
        for (s, w0) in [(1.0, w), (-1.0, w)] {
            let at = |l: f32, c: f32| {
                let l = if s > 0.0 { l } else { len - l };
                add(a, u, l, c * s)
            };
            out.extend([
                at(w * 1.6, w0), at(len - w * 1.8, w0),
                at(len - w * 1.2, w0 * 2.0), at(len - w * 0.2, w0 * 2.0),
                at(len, w0 * 0.9), at(len - w * 0.5, 0.0),
            ]);
        }
        self.bone(out);
    }

    fn claws(&mut self, at: P, u: P, size: f32) {
        for k in [-1.0, 0.0, 1.0] {
            let to = add(at, u, size, size * 0.55 * k);
            self.horn(&[at, add(at, u, size * 0.6, size * 0.5 * k), to],
                      size * 0.13, size * 0.03);
        }
    }

    /// The bones of a back: `wide` at its thickest, thin at both ends.
    fn spine(&mut self, line: &[P], count: usize, wide: f32, tail: f32) {
        for (i, (at, u)) in along(line, count).into_iter().enumerate() {
            let t = i as f32 / (count - 1).max(1) as f32;
            let w = if t < 0.35 { wide * (0.7 + 0.3 * t / 0.35) } else {
                wide + (tail - wide) * (t - 0.35) / 0.65
            };
            let l = w * 0.62;
            self.bone(vec![
                add(at, u, -l, -w * 0.45), add(at, u, -l * 0.3, -w),
                add(at, u, l * 0.5, -w), add(at, u, l, -w * 0.45),
                add(at, u, l, w * 0.45), add(at, u, l * 0.5, w),
                add(at, u, -l * 0.3, w), add(at, u, -l, w * 0.45),
            ]);
        }
    }

    /// Pairs of ribs from `from` to `to` (0..1) of a line, bent back.
    fn ribs(&mut self, line: &[P], (from, to): (f32, f32), count: usize,
            long: f32, w: f32, broken: &[(usize, bool)]) {
        let spots = along(line, 100);
        for i in 0..count {
            let t = i as f32 / (count - 1) as f32;
            let k = ((from + (to - from) * t) * 99.0) as usize;
            let (at, u) = spots[k];
            let mut l = long * (0.55 + 0.45 * (t * 0.85 + 0.12)
                .mul_add(std::f32::consts::PI, 0.0).sin());
            for (side, left) in [(-1.0, false), (1.0, true)] {
                let whole = !broken.contains(&(i, left));
                let full = l;
                if !whole {
                    l *= 0.45;
                }
                self.horn(&[
                    add(at, u, 0.0, side * w),
                    add(at, u, full * 0.06, side * l * 0.40),
                    add(at, u, l * 0.24, side * l * 0.78),
                    add(at, u, l * 0.56, side * l),
                ], w, if whole { w * 0.35 } else { w * 0.8 });
                l = full;
            }
        }
    }

    /// Half an outline, mirrored about its axis; it looks along -x.
    fn mirrored(&mut self, half: &[P], at: P, size: f32, color: Color) {
        let mut all: Vec<P> = half.iter()
            .map(|p| (at.0 + p.0 * size, at.1 + p.1 * size)).collect();
        all.extend(half.iter().rev()
            .map(|p| (at.0 + p.0 * size, at.1 - p.1 * size)));
        self.pieces.push((all, color));
    }

    fn eyes(&mut self, at: P, size: f32, x: f32, y: f32, r: (f32, f32)) {
        for side in [-1.0, 1.0] {
            let ring = (0..12).map(|k| {
                let a = std::f32::consts::TAU * k as f32 / 12.0;
                (at.0 + (x + r.0 * a.cos()) * size,
                 at.1 + (y * side + r.1 * a.sin()) * size)
            }).collect();
            self.pieces.push((ring, INK));
        }
    }

    fn beast(&mut self) {
        let back = smooth(&[(HEAD + 0.07, 0.0), (-0.22, 0.035), (-0.04, 0.05),
                            (0.14, 0.01), (0.28, -0.05), (0.40, -0.03),
                            (0.47, 0.05)], 12);
        for (a, b, c) in [
            ((-0.20, -0.03), (-0.15, -0.23), (-0.27, -0.33)),
            ((-0.20, 0.09), (-0.11, 0.27), (-0.23, 0.36)),
            ((0.19, -0.07), (0.27, -0.24), (0.17, -0.34)),
            ((0.19, 0.04), (0.30, 0.18), (0.22, 0.31)),
        ] {
            self.limb(a, b, 0.014);
            self.limb(b, c, 0.011);
            self.claws(c, unit(b, c), 0.065);
        }
        self.ribs(&back, (0.18, 0.55), 7, 0.19, 0.010, &[(2, true), (5, false)]);
        // The hips.
        for s in [-1.0, 1.0] {
            let half = [(0.12, -0.01), (0.14, 0.05), (0.17, 0.085), (0.21, 0.095),
                        (0.235, 0.075), (0.225, 0.045), (0.255, 0.02),
                        (0.245, -0.01)];
            self.pieces.push((half.iter().map(|p| (p.0, p.1 * s - 0.012))
                .collect(), OLD));
        }
        self.spine(&back, 22, 0.022, 0.006);
        let at = (HEAD, 0.0);
        for s in [-1.0, 1.0] {
            self.horn(&[(HEAD + 0.05, 0.05 * s), (HEAD + 0.07, 0.12 * s),
                        (HEAD, 0.17 * s), (HEAD - 0.08, 0.155 * s)],
                      0.018, 0.003);
        }
        self.mirrored(&[(-0.95, 0.0), (-0.92, 0.22), (-0.70, 0.27),
                        (-0.35, 0.26), (-0.05, 0.50), (0.30, 0.58),
                        (0.60, 0.42), (0.72, 0.0)], at, 0.105, BONE);
        self.eyes(at, 0.105, 0.05, 0.32, (0.16, 0.11));
        self.eyes(at, 0.105, -0.74, 0.10, (0.09, 0.05));
    }

    fn serpent(&mut self) {
        let back = smooth(&[
            (HEAD + 0.05, 0.0), (-0.24, 0.06), (-0.16, 0.24), (0.00, 0.34),
            (0.17, 0.26), (0.18, 0.06), (0.06, -0.07), (0.02, -0.24),
            (0.17, -0.37), (0.34, -0.30), (0.40, -0.12), (0.45, 0.08)], 14);
        self.ribs(&back, (0.05, 0.86), 36, 0.075, 0.0055,
                  &[(4, true), (9, false), (15, true), (16, true),
                    (22, false), (29, true)]);
        self.spine(&back, 58, 0.017, 0.005);
        let at = (HEAD, 0.0);
        for s in [-1.0, 1.0] {
            self.horn(&[(HEAD - 0.07, 0.035 * s), (HEAD - 0.105, 0.04 * s),
                        (HEAD - 0.125, 0.025 * s)], 0.008, 0.002);
        }
        self.mirrored(&[(-0.90, 0.0), (-0.86, 0.26), (-0.55, 0.40),
                        (0.0, 0.62), (0.45, 0.72), (0.72, 0.52), (0.60, 0.22),
                        (0.66, 0.0)], at, 0.095, BONE);
        self.eyes(at, 0.095, -0.18, 0.32, (0.20, 0.10));
        self.eyes(at, 0.095, -0.72, 0.11, (0.06, 0.05));
    }

    fn dragon(&mut self) {
        let back = smooth(&[
            (HEAD + 0.05, 0.0), (-0.28, -0.05), (-0.16, -0.02), (-0.02, 0.03),
            (0.13, 0.02), (0.26, -0.05), (0.38, -0.02), (0.44, 0.09),
            (0.36, 0.17)], 12);
        for s in [-1.0, 1.0] {
            // A wing: arm, forearm and four long fingers.
            let (a, b, c) = ((-0.10, 0.04 * s), (0.01, 0.20 * s), (-0.10, 0.34 * s));
            for (to, by) in [((-0.22, 0.45), 0.05), ((-0.02, 0.48), 0.03),
                             ((0.16, 0.45), 0.02), ((0.27, 0.34), 0.0)] {
                let to: P = (to.0, to.1 * s);
                let mid = ((c.0 + to.0) / 2.0, (c.1 + to.1) / 2.0 + by * s);
                self.horn(&[c, mid, to], 0.008, 0.002);
            }
            self.limb(a, b, 0.013);
            self.limb(b, c, 0.011);
            // And a leg.
            let (k, f) = ((0.26, 0.13 * s), (0.19, 0.24 * s));
            self.limb((0.17, 0.03 * s), k, 0.012);
            self.limb(k, f, 0.009);
            self.claws(f, unit(k, f), 0.055);
        }
        self.ribs(&back, (0.24, 0.52), 7, 0.13, 0.008, &[(1, false), (4, true)]);
        self.spine(&back, 34, 0.020, 0.005);
        // The point of the tail.
        self.bone(vec![(0.38, 0.150), (0.375, 0.215), (0.29, 0.225),
                       (0.345, 0.165)]);
        let at = (HEAD, 0.0);
        for s in [-1.0, 1.0] {
            self.horn(&[(HEAD + 0.03, 0.035 * s), (HEAD + 0.09, 0.075 * s),
                        (HEAD + 0.16, 0.08 * s)], 0.012, 0.002);
        }
        self.mirrored(&[(-1.05, 0.0), (-1.0, 0.18), (-0.80, 0.24),
                        (-0.45, 0.17), (-0.10, 0.40), (0.30, 0.52),
                        (0.42, 0.30), (0.55, 0.0)], at, 0.095, BONE);
        self.eyes(at, 0.095, 0.02, 0.24, (0.16, 0.08));
        self.eyes(at, 0.095, -0.85, 0.09, (0.07, 0.04));
    }

    fn whale(&mut self) {
        let back = smooth(&[(HEAD + 0.10, 0.0), (-0.14, 0.01), (0.04, 0.02),
                            (0.22, 0.0), (0.36, -0.04), (0.47, -0.02)], 12);
        for s in [-1.0, 1.0] {
            self.limb((-0.17, 0.06 * s), (-0.09, 0.22 * s), 0.013);
            self.claws((-0.09, 0.22 * s), unit((-0.17, 0.06 * s), (-0.09, 0.22 * s)),
                       0.10);
        }
        self.ribs(&back, (0.10, 0.62), 11, 0.26, 0.011,
                  &[(1, true), (4, false), (7, true), (8, true)]);
        self.spine(&back, 24, 0.028, 0.009);
        // Two long jaws, with the narrow roof of the mouth between.
        for s in [-1.0, 1.0] {
            self.horn(&[(HEAD + 0.12, 0.10 * s), (HEAD + 0.03, 0.135 * s),
                        (HEAD - 0.05, 0.10 * s), (HEAD - 0.105, 0.02 * s)],
                      0.014, 0.006);
        }
        let at = (HEAD + 0.05, 0.0);
        self.mirrored(&[(-1.05, 0.0), (-0.95, 0.07), (-0.40, 0.16),
                        (0.05, 0.38), (0.30, 0.72), (0.62, 0.66),
                        (0.70, 0.30), (0.62, 0.0)], at, 0.125, BONE);
        self.eyes(at, 0.125, 0.34, 0.50, (0.10, 0.07));
        self.eyes(at, 0.125, -0.20, 0.07, (0.12, 0.03));
    }

    fn path(&self, points: &[P], by: P) -> PathOps {
        let mut path = PathOps::new();
        for (i, p) in points.iter().enumerate() {
            let q = Vec2::new(self.x + (p.0 + by.0) * CELL,
                              self.y + (p.1 + by.1) * CELL);
            if i == 0 { path.move_to(q) } else { path.line_to(q) };
        }
        path.close();
        path
    }

    /// The shade of all of it first, in one piece; then bone by bone.
    fn show(self) {
        let mut all = PathOps::new();
        for (points, _) in &self.pieces {
            let mut points = points.clone();
            let turn: f32 = (0..points.len()).map(|i| {
                let (a, b) = (points[i], points[(i + 1) % points.len()]);
                a.0 * b.1 - b.0 * a.1
            }).sum();
            if turn < 0.0 {
                points.reverse();
            }
            all.ops.extend(self.path(&points, self.fall).ops);
        }
        self.painter.fill_path(&all, &Paint::solid(SHADE), FillRule::Winding);
        for (points, color) in &self.pieces {
            let path = self.path(points, (0.0, 0.0));
            self.painter.fill_path(&path, &Paint::solid(*color),
                                   FillRule::Winding);
            self.painter.stroke_path(&path, &Paint::solid(INK), &Stroke {
                width: 0.8 * self.pen, line_cap: LineCap::Round,
                line_join: LineJoin::Round });
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::test_util::MockPainter;

    const ALL: [&str; 4] = ["beast-skeleton", "serpent-skeleton",
                            "dragon-skeleton", "whale-skeleton"];

    fn dug(name: &str) -> Vec<(Vec<P>, Color)> {
        let mut painter = MockPainter::default();
        let mut d = Digger { painter: &mut painter, x: 0.0, y: 0.0, pen: 1.0,
                             fall: (0.0, 0.0), pieces: Vec::new() };
        match named(name).unwrap() {
            Skeleton::Beast => d.beast(),
            Skeleton::Serpent => d.serpent(),
            Skeleton::Dragon => d.dragon(),
            Skeleton::Whale => d.whale(),
        }
        d.pieces
    }

    #[test]
    fn they_lie_within_their_square() {
        for name in ALL {
            for (points, _) in dug(name) {
                for (x, y) in points {
                    assert!(x.abs() < 0.56 && y.abs() < 0.56, "{name}: {x}, {y}");
                }
            }
        }
    }

    #[test]
    fn each_has_its_eyes_at_the_head() {
        for name in ALL {
            let eyes: Vec<P> = dug(name).into_iter()
                .filter(|(_, c)| *c == INK).flat_map(|(p, _)| p).collect();
            assert!(!eyes.is_empty(), "{name}");
            assert!(eyes.iter().all(|p| (p.0 - HEAD).abs() < 0.13
                                    && p.1.abs() < 0.10), "{name}");
        }
        assert!(named("skull").is_none());
    }
}
