//! Stone bridges seen from above.
//!
//! They are props like the others (`prop_shapes.rs` names them), but a
//! bridge of stone is neither stretched nor repeated: its paving, its
//! piers and its ends depend on how long it is. So each is drawn here
//! for its size. The way goes along `u`, from bank to bank, and `v`
//! goes across it; both are in tiles, from the bridge's corner.

use super::props::{INK, STONE, STONE_DARK};
use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOps, Stroke,
    Vec2,
};

const CELL: f32 = 32.0;
const PALE: Color = Color::rgba(0xE6, 0xE2, 0xD8, 1.0);
const WARM: Color = Color::rgba(0xCB, 0xBF, 0xAA, 1.0);
const COOL: Color = Color::rgba(0xBE, 0xC0, 0xBE, 1.0);
const MOSS: Color = Color::rgba(0x8A, 0xA0, 0x62, 0.75);
const SHADE: Color = Color::rgba(0x20, 0x2C, 0x34, 0.28);
/// Thickness of a parapet.
const WALL: f32 = 0.13;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Bridge {
    /// Straight, between two parapets.
    Plain,
    /// It rises to its middle, and opens at both ends.
    Humpback,
    /// On piers with cutwaters, where one can step aside.
    Piers,
    /// Great slabs from pier to pier, and no parapet.
    Slabs,
    /// What is left of one.
    Ruined,
    /// Wide parapets with statues along them.
    Statues,
}

pub(super) fn named(name: &str) -> Option<Bridge> {
    Some(match name {
        "stone-bridge" => Bridge::Plain,
        "humpback-bridge" => Bridge::Humpback,
        "pier-bridge" => Bridge::Piers,
        "slab-bridge" => Bridge::Slabs,
        "ruined-bridge" => Bridge::Ruined,
        "statue-bridge" => Bridge::Statues,
        _ => return None,
    })
}

/// A number in 0..1 that is always the same for the same place.
fn chance(a: i32, b: i32, c: i32) -> f32 {
    let mut h = (a as u32).wrapping_mul(0x9E37_79B1)
        ^ (b as u32).wrapping_mul(0x85EB_CA77)
        ^ (c as u32).wrapping_mul(0xC2B2_AE3D);
    h ^= h >> 15;
    h = h.wrapping_mul(0x2C1B_3C6D);
    h ^= h >> 12;
    h = h.wrapping_mul(0x297A_2D39);
    h ^= h >> 15;
    (h & 0xFFFF) as f32 / 65536.0
}

struct Site<'a> {
    painter: &'a mut dyn Painter,
    /// Corner, in pixels.
    x: f32,
    y: f32,
    long: f32,
    deep: f32,
    pen: f32,
    seed: i32,
}

/// Draw one of `long` by `deep` tiles with its corner at (`x`, `y`).
#[allow(clippy::too_many_arguments)]
pub(super) fn paint(
    kind: Bridge, painter: &mut dyn Painter, x: f32, y: f32, long: f32,
    deep: f32, pen: f32, seed: i32,
) {
    let mut s = Site { painter, x, y, long, deep, pen, seed };
    match kind {
        Bridge::Plain => s.plain(),
        Bridge::Humpback => s.humpback(),
        Bridge::Piers => s.piers(),
        Bridge::Slabs => s.slabs(),
        Bridge::Ruined => s.ruined(),
        Bridge::Statues => s.statues(),
    }
}

impl Site<'_> {
    fn path(&self, points: &[(f32, f32)], closed: bool) -> PathOps {
        let mut path = PathOps::new();
        for (i, (u, v)) in points.iter().enumerate() {
            let p = Vec2::new(self.x + u * CELL, self.y + v * CELL);
            if i == 0 { path.move_to(p) } else { path.line_to(p) };
        }
        if closed {
            path.close();
        }
        path
    }

    fn shape(&mut self, points: &[(f32, f32)], fill: Color, width: f32) {
        let path = self.path(points, true);
        self.painter.fill_path(&path, &Paint::solid(fill), FillRule::Winding);
        if width > 0.0 {
            self.painter.stroke_path(&path, &Paint::solid(INK),
                                     &stroke(width * self.pen));
        }
    }

    fn rect(&mut self, (u0, v0): (f32, f32), (u1, v1): (f32, f32),
            fill: Color, width: f32) {
        self.shape(&[(u0, v0), (u1, v0), (u1, v1), (u0, v1)], fill, width);
    }

    fn line(&mut self, points: &[(f32, f32)], width: f32) {
        let path = self.path(points, false);
        self.painter.stroke_path(&path, &Paint::solid(INK),
                                 &stroke(width * self.pen));
    }

    fn disc(&mut self, u: f32, v: f32, r: f32, fill: Color) {
        let (x, y) = (self.x + u * CELL, self.y + v * CELL);
        self.painter.fill_circle(x, y, r * CELL + 0.6, &Paint::solid(INK));
        self.painter.fill_circle(x, y, r * CELL - 0.4, &Paint::solid(fill));
    }

    /// Shade on the water at both sides of what is between two edges.
    fn shade(&mut self, v0: f32, v1: f32) {
        self.rect((0.12, v0 - 0.12), (self.long - 0.12, v1 + 0.12), SHADE, 0.0);
    }

    /// Courses of stones across the way, `course` long each, with their
    /// joints broken. `kept` says which stones are there.
    fn paving(&mut self, v0: f32, v1: f32, course: f32,
              kept: impl Fn(f32, f32) -> bool) {
        let rows = (self.long / course).round().max(1.0) as i32;
        let across = ((v1 - v0) / 0.36).round().max(2.0);
        let (du, dv) = (self.long / rows as f32, (v1 - v0) / across);
        for i in 0..rows {
            let u = i as f32 * du;
            let shift = if i % 2 == 0 { 0.0 } else { dv / 2.0 };
            for j in 0..=across as i32 {
                let from = (v0 + j as f32 * dv - shift).max(v0);
                let to = (v0 + (j + 1) as f32 * dv - shift).min(v1);
                if to - from < 0.02 || !kept(u + du / 2.0, (from + to) / 2.0) {
                    continue;
                }
                let roll = chance(i, j, self.seed);
                let fill = match (roll * 10.0) as i32 {
                    0 | 1 => WARM,
                    2 => COOL,
                    3 | 4 => PALE,
                    _ => STONE,
                };
                // The stones at a broken edge stand out.
                let (cu, cv) = (u + du / 2.0, (from + to) / 2.0);
                let edge = [(-du, 0.0), (du, 0.0), (0.0, -0.3), (0.0, 0.3)]
                    .iter()
                    .any(|(i, j)| !kept(cu + i, cv + j));
                self.rect((u, from), (u + du, to), fill,
                          if edge { 1.0 } else { 0.4 });
            }
        }
    }

    /// A parapet of blocks along a line.
    fn parapet(&mut self, line: &[(f32, f32)], thick: f32) {
        for pair in line.windows(2) {
            let ((ax, ay), (bx, by)) = (pair[0], pair[1]);
            let far = (bx - ax).hypot(by - ay);
            if far < 1e-3 {
                continue;
            }
            let (nx, ny) = (-(by - ay) / far * thick / 2.0,
                            (bx - ax) / far * thick / 2.0);
            let blocks = (far / 0.42).round().max(1.0) as i32;
            for i in 0..blocks {
                let at = |t: f32| (ax + (bx - ax) * t, ay + (by - ay) * t);
                let (p, q) = (at(i as f32 / blocks as f32),
                              at((i + 1) as f32 / blocks as f32));
                self.shape(&[(p.0 + nx, p.1 + ny), (q.0 + nx, q.1 + ny),
                             (q.0 - nx, q.1 - ny), (p.0 - nx, p.1 - ny)],
                           PALE, 0.9);
            }
        }
    }

    /// The posts at the four corners.
    fn posts(&mut self, v0: f32, v1: f32, r: f32) {
        for u in [r, self.long - r] {
            for v in [v0, v1] {
                self.rect((u - r, v - r), (u + r, v + r), STONE_DARK, 1.2);
                let s = r * 0.5;
                self.rect((u - s, v - s), (u + s, v + s), PALE, 0.5);
            }
        }
    }

    /// Where the parapets of a bridge go.
    fn sides(&self) -> (f32, f32) {
        (0.13, self.deep - 0.13)
    }

    /// Places for the piers, evenly from bank to bank.
    fn spans(&self) -> Vec<f32> {
        let n = (self.long / 2.2).round().max(2.0) as i32;
        (1..n).map(|i| self.long * i as f32 / n as f32).collect()
    }

    fn plain(&mut self) {
        let (a, b) = self.sides();
        self.shade(a - WALL / 2.0, b + WALL / 2.0);
        self.paving(a, b, 0.30, |_, _| true);
        for v in [a, b] {
            self.parapet(&[(0.0, v), (self.long, v)], WALL);
        }
        self.posts(a, b, 0.13);
    }

    fn humpback(&mut self) {
        let (long, deep) = (self.long, self.deep);
        let mid = long / 2.0;
        // Drawn in at the middle, open at the ends.
        let pinch = 0.10 + 0.05 * deep.min(2.0);
        let edge = |u: f32| {
            let t = ((u - mid).abs() / mid).powi(3);
            0.06 + pinch * (1.0 - t)
        };
        let steps = (long * 4.0) as i32;
        let along: Vec<f32> =
            (0..=steps).map(|i| long * i as f32 / steps as f32).collect();
        let side = |out: f32| {
            let mut line: Vec<(f32, f32)> =
                along.iter().map(|&u| (u, edge(u) - out)).collect();
            line.extend(along.iter().rev().map(|&u| (u, deep - edge(u) + out)));
            line
        };
        let shade = side(0.16);
        self.shape(&shade, SHADE, 0.0);
        let deck = side(0.0);
        self.shape(&deck, STONE, 0.0);
        // The courses are seen shorter as the way climbs, and it is
        // lighter the higher it gets.
        let rows = (long / 0.24).round() as i32 / 2 * 2;
        let at = |i: i32| {
            let t = i as f32 / rows as f32 * 2.0 - 1.0;
            mid + mid * t.signum() * t.abs().powf(0.8)
        };
        for i in 0..rows {
            let (u0, u1) = (at(i), at(i + 1));
            let high = 1.0 - ((u0 + u1) / 2.0 - mid).abs() / mid;
            let fill = blend(STONE_DARK, PALE, 0.25 + 0.75 * high);
            let (a, b) = (edge(u0), edge(u1));
            self.shape(&[(u0, a), (u1, b), (u1, deep - b), (u0, deep - a)],
                       fill, 0.4);
            let joints = (deep / 0.36).round() as i32;
            for j in 1..joints {
                let v = deep * (j as f32 + (i % 2) as f32 * 0.5 - 0.25)
                    / joints as f32;
                if v > b.max(a) + 0.08 && v < deep - b.max(a) - 0.08 {
                    self.line(&[(u0, v), (u1, v)], 0.35);
                }
            }
        }
        self.line(&[(mid, edge(mid)), (mid, deep - edge(mid))], 1.4);
        for flip in [false, true] {
            let line: Vec<(f32, f32)> = along.iter().step_by(2)
                .map(|&u| (u, if flip { deep - edge(u) } else { edge(u) }))
                .collect();
            self.parapet(&line, WALL);
        }
    }

    fn piers(&mut self) {
        let (a, b) = (0.26, self.deep - 0.26);
        self.shade(a - WALL / 2.0, b + WALL / 2.0);
        let spans = self.spans();
        for &u in &spans {
            // The cutwater, and the refuge over it.
            for (v, tip) in [(a, a - 0.36), (b, b + 0.36)] {
                self.shape(&[(u - 0.46, v), (u - 0.16, (v + 2.0 * tip) / 3.0),
                             (u, tip), (u + 0.16, (v + 2.0 * tip) / 3.0),
                             (u + 0.46, v)],
                           STONE_DARK, 1.2);
            }
        }
        self.paving(a, b, 0.30, |_, _| true);
        for (v, out) in [(a, -0.13), (b, 0.13)] {
            let mut line = vec![(0.0, v)];
            for &u in &spans {
                self.shape(&[(u - 0.26, v), (u, v + out), (u + 0.26, v)],
                           STONE, 0.0);
                line.extend([(u - 0.26, v), (u, v + out), (u + 0.26, v)]);
            }
            line.push((self.long, v));
            self.parapet(&line, 0.11);
        }
    }

    fn slabs(&mut self) {
        let (a, b) = (0.16, self.deep - 0.16);
        self.shade(a, b);
        let n = (self.long / 1.3).round().max(2.0) as i32;
        let mut ends = vec![0.0];
        for i in 1..n {
            let off = (chance(i, 7, self.seed) - 0.5) * 0.4;
            ends.push((i as f32 + off) * self.long / n as f32);
        }
        ends.push(self.long);
        // The piles of stones that they lie on.
        for (i, &u) in ends[1..n as usize].iter().enumerate() {
            for (k, v) in [(0, a - 0.02), (1, b + 0.02)] {
                let r = 0.13 + 0.05 * chance(i as i32, k, self.seed);
                self.disc(u - 0.12, v, r, STONE_DARK);
                self.disc(u + 0.13, v, r * 0.9, COOL);
            }
        }
        for i in 0..n as usize {
            let j = |k: i32| {
                (chance(i as i32, k, self.seed) - 0.5) * 0.14
            };
            let (u0, u1) = (ends[i] + 0.02, ends[i + 1] - 0.02);
            let fill = [STONE, WARM, PALE, COOL]
                [(chance(i as i32, 9, self.seed) * 4.0) as usize];
            let mid = (u0 + u1) / 2.0;
            self.shape(&[(u0, a + j(1)), (mid, a + j(2)), (u1, a + j(3)),
                         (u1, b + j(4)), (mid, b + j(5)), (u0, b + j(6))],
                       fill, 1.3);
            // What the rain has cut in them.
            let v = a + (b - a) * (0.3 + 0.4 * chance(i as i32, 11, self.seed));
            self.line(&[(u0 + 0.2, v), (mid, v + 0.05), (u1 - 0.3, v - 0.02)],
                      0.4);
        }
    }

    fn ruined(&mut self) {
        let (a, b) = self.sides();
        let (deep, seed) = (self.deep, self.seed);
        // How far the water has bitten into each side; the middle holds.
        let bite = move |u: f32, side: i32| {
            let at = |i: i32| {
                let c = chance(i, side, seed);
                if c < 0.5 { 0.0 } else { (c - 0.4) * 0.55 * deep }
            };
            let (i, t) = (u.floor() as i32, u.fract());
            at(i) * (1.0 - t) + at(i + 1) * t
        };
        let whole = move |u: f32, v: f32| {
            v - a >= bite(u, 0) - 0.05 && b - v >= bite(u, 1) - 0.05
        };
        self.shade(a + 0.24 * deep, b - 0.24 * deep);
        self.paving(a, b, 0.30, whole);
        let blocks = (self.long / 0.42).round() as i32;
        let each = self.long / blocks as f32;
        for i in 0..blocks {
            let u = i as f32 * each;
            for (side, v) in [(0, a), (1, b)] {
                if bite(u, side) < 0.03 && bite(u + each, side) < 0.03 {
                    self.parapet(&[(u, v), (u + each, v)], WALL);
                } else if chance(i, 20 + side, seed) < 0.3 {
                    // One that fell, in the water.
                    let out = if side == 0 { -0.02 } else { 0.02 };
                    let k = (chance(i, 30, seed) - 0.5) * 0.12;
                    let v = v + out;
                    self.shape(&[(u, v - 0.06 + k), (u + 0.2, v - 0.08 - k),
                                 (u + 0.22, v + 0.07 - k), (u + 0.02, v + 0.08 + k)],
                               STONE_DARK, 0.8);
                }
            }
        }
        // Moss, and cracks.
        for i in 0..self.long as i32 {
            let u = i as f32 + chance(i, 40, seed);
            let v = a + (b - a) * (0.2 + 0.6 * chance(i, 41, seed));
            if !whole(u, v) || u > self.long - 0.2 {
                continue;
            }
            let r = 0.07 + 0.08 * chance(i, 42, seed);
            let blot: Vec<(f32, f32)> = (0..9).map(|k| {
                let t = std::f32::consts::TAU * k as f32 / 9.0;
                let r = r * (0.7 + 0.6 * chance(i, 50 + k, seed));
                (u + r * 1.3 * t.cos(), v + r * t.sin())
            }).collect();
            self.shape(&blot, MOSS, 0.0);
        }
    }

    fn statues(&mut self) {
        let (a, b) = (0.17, self.deep - 0.17);
        self.shade(a - 0.1, b + 0.1);
        self.paving(a, b, 0.30, |_, _| true);
        // A carpet of larger stones along the middle, if there is room.
        if self.deep > 1.4 {
            let (mid, half) = (self.deep / 2.0, 0.22);
            let n = (self.long / 0.6).round() as i32;
            let each = self.long / n as f32;
            for i in 0..n {
                let u = i as f32 * each;
                self.shape(&[(u, mid), (u + each / 2.0, mid - half),
                             (u + each, mid), (u + each / 2.0, mid + half)],
                           WARM, 0.6);
            }
        }
        for v in [a, b] {
            self.parapet(&[(0.0, v), (self.long, v)], 0.18);
        }
        let mut at = vec![0.24];
        at.extend(self.spans());
        at.push(self.long - 0.24);
        for u in at {
            for v in [a, b] {
                let r = 0.21;
                self.rect((u - r, v - r), (u + r, v + r), STONE_DARK, 1.2);
                self.disc(u, v, 0.14, PALE);
                // Shoulders and a head.
                self.rect((u - 0.11, v - 0.05), (u + 0.11, v + 0.05),
                          COOL, 0.6);
                self.disc(u, v, 0.055, STONE);
            }
        }
    }
}

fn blend(a: Color, b: Color, t: f32) -> Color {
    let mix = |x: u8, y: u8| {
        (f32::from(x) + (f32::from(y) - f32::from(x)) * t).round() as u8
    };
    Color::rgba(mix(a.r, b.r), mix(a.g, b.g), mix(a.b, b.b), 1.0)
}

fn stroke(width: f32) -> Stroke {
    Stroke { width, line_cap: LineCap::Round, line_join: LineJoin::Round }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::test_util::{MockPainter, PainterCall};
    use crate::painter::PathOp;

    const ALL: [Bridge; 6] = [
        Bridge::Plain, Bridge::Humpback, Bridge::Piers, Bridge::Slabs,
        Bridge::Ruined, Bridge::Statues,
    ];

    fn drawn(kind: Bridge, long: f32, deep: f32) -> MockPainter {
        let mut p = MockPainter::default();
        paint(kind, &mut p, 0.0, 0.0, long, deep, 1.0, 5);
        p
    }

    #[test]
    fn a_bridge_goes_from_bank_to_bank_and_little_beyond_its_sides() {
        for kind in ALL {
            for (long, deep) in [(2.0, 1.0), (5.0, 2.0), (8.0, 2.0)] {
                let (mut low, mut high) = (f32::MAX, f32::MIN);
                for call in &drawn(kind, long, deep).calls {
                    let PainterCall::FillPath(path, ..) = call else {
                        continue;
                    };
                    for op in &path.ops {
                        let (PathOp::MoveTo(q) | PathOp::LineTo(q)) = op else {
                            continue;
                        };
                        low = low.min(q.x);
                        high = high.max(q.x);
                        assert!(q.y > -0.2 * CELL && q.y < (deep + 0.2) * CELL,
                                "{kind:?} {}", q.y);
                    }
                }
                assert!(low.abs() < 2.0, "{kind:?} {low}");
                assert!((high - long * CELL).abs() < 2.0, "{kind:?} {high}");
            }
        }
    }

    #[test]
    fn each_is_unlike_the_others() {
        let counts: Vec<usize> =
            ALL.iter().map(|&k| drawn(k, 6.0, 2.0).calls.len()).collect();
        for (i, n) in counts.iter().enumerate() {
            assert!(!counts[..i].contains(n), "{counts:?}");
        }
    }

    #[test]
    fn a_longer_bridge_has_more_stones_and_not_larger_ones() {
        for kind in ALL {
            assert!(drawn(kind, 8.0, 2.0).calls.len()
                    > drawn(kind, 4.0, 2.0).calls.len(), "{kind:?}");
        }
    }
}
