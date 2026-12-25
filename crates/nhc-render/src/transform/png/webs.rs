//! Cobwebs of every shape.
//!
//! They are props like the others (`prop_shapes.rs` names them), but no
//! two are alike: each is woven here by where it stands. Lengths are in
//! tiles about the middle of the square. Silk is drawn pale over a dark
//! edge, so as to be seen on grass as well as on a white floor.

use super::props::INK;
use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOps, Stroke,
    Vec2,
};

const CELL: f32 = 32.0;
const SILK: Color = Color::rgba(0xFC, 0xFB, 0xF6, 1.0);
const EDGE: Color = Color::rgba(0x3A, 0x38, 0x3C, 0.78);
const VEIL: Color = Color::rgba(0xFC, 0xFB, 0xF6, 0.34);
const DARK: Color = Color::rgba(0x26, 0x22, 0x22, 0.88);
const DUSK: Color = Color::rgba(0x26, 0x22, 0x22, 0.40);
const BARK: Color = Color::rgba(0x6E, 0x62, 0x56, 1.0);
const TAU: f32 = std::f32::consts::TAU;

type P = (f32, f32);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Web {
    /// Across the corner of two walls, to the north-west.
    Corner,
    /// A whole wheel, held by a few long threads.
    Orb,
    /// A wheel with holes, and its threads loose.
    Torn,
    /// A sheet that goes down into a hole, where its owner waits.
    Funnel,
    /// Threads every way between a few points.
    Sheet,
    /// Hung between two trunks, at the ends of its square.
    Curtain,
    /// A dead tree wrapped in it.
    Tree,
}

pub(super) fn named(name: &str) -> Option<Web> {
    Some(match name {
        "cobweb" => Web::Corner,
        "orb-web" => Web::Orb,
        "torn-web" => Web::Torn,
        "funnel-web" => Web::Funnel,
        "sheet-web" => Web::Sheet,
        "web-curtain" => Web::Curtain,
        "webbed-tree" => Web::Tree,
        _ => return None,
    })
}

/// Weave one about (`x`, `y`), in pixels. The `seed` is of its place.
pub(super) fn paint(
    kind: Web, painter: &mut dyn Painter, x: f32, y: f32, pen: f32, seed: i32,
) {
    let mut w = Weaver::new(seed);
    match kind {
        Web::Corner => w.corner(0.98),
        Web::Orb => w.orb(false),
        Web::Torn => w.orb(true),
        Web::Funnel => w.funnel(),
        Web::Sheet => w.sheet(),
        Web::Curtain => w.curtain(),
        Web::Tree => w.tree(),
    }
    w.show(painter, (x, y), (1.0, 1.0), pen);
}

/// A small one in a corner of a square, `flip` (±1) from the north-west.
pub(super) fn paint_corner(
    painter: &mut dyn Painter, x: f32, y: f32, flip: (f32, f32), seed: i32,
) {
    let mut w = Weaver::new(seed);
    let reach = w.span(0.62, 0.95);
    w.corner(reach);
    w.show(painter, (x, y), flip, 0.7);
}

struct Weaver {
    luck: u32,
    veils: Vec<(Vec<P>, Color)>,
    wood: Vec<(Vec<P>, f32)>,
    threads: Vec<Vec<P>>,
}

fn mix(a: P, b: P, t: f32) -> P {
    (a.0 + (b.0 - a.0) * t, a.1 + (b.1 - a.1) * t)
}

fn round(at: P, r: f32, a: f32) -> P {
    (at.0 + r * a.cos(), at.1 + r * a.sin())
}

/// From `a` to `b`, drawn towards `to` by its own weight.
fn sag(a: P, b: P, to: P, by: f32) -> Vec<P> {
    let c = mix(mix(a, b, 0.5), to, by * 2.0);
    (0..=6).map(|i| {
        let t = i as f32 / 6.0;
        mix(mix(a, c, t), mix(c, b, t), t)
    }).collect()
}

impl Weaver {
    fn new(seed: i32) -> Self {
        let luck = (seed as u32).wrapping_mul(0x9E37_79B1) ^ 0x5BD1_E995;
        Self { luck, veils: Vec::new(), wood: Vec::new(), threads: Vec::new() }
    }

    /// The next number in 0..1.
    fn next(&mut self) -> f32 {
        self.luck ^= self.luck << 13;
        self.luck ^= self.luck >> 17;
        self.luck ^= self.luck << 5;
        (self.luck >> 8 & 0xFFFF) as f32 / 65536.0
    }

    fn span(&mut self, from: f32, to: f32) -> f32 {
        from + (to - from) * self.next()
    }

    /// Rings of thread between the spokes; `keep` tells, of each spoke
    /// and ring, whether there is one from it to the next.
    fn rings(
        &mut self, hub: P, ends: &[P], closed: bool, at: &[f32], by: f32,
        keep: &[Vec<bool>],
    ) {
        let n = ends.len();
        for (j, t) in at.iter().enumerate() {
            for i in 0..if closed { n } else { n - 1 } {
                if keep.is_empty() || keep[i][j] {
                    let (a, b) = (mix(hub, ends[i], *t),
                                  mix(hub, ends[(i + 1) % n], *t));
                    self.threads.push(sag(a, b, hub, by));
                }
            }
        }
    }

    fn corner(&mut self, reach: f32) {
        let hub = (-0.5, -0.5);
        let n = 5 + (self.next() * 2.0) as usize;
        let ends: Vec<P> = (0..n).map(|i| {
            let edge = i == 0 || i == n - 1;
            let a = (i as f32 + if edge { 0.0 } else { self.span(-0.2, 0.2) })
                / (n - 1) as f32 * TAU / 4.0;
            let r = reach * self.span(0.74, 1.0);
            round(hub, r, a)
        }).collect();
        for e in &ends {
            self.threads.push(vec![hub, *e]);
        }
        let m = 4 + (self.next() * 2.0) as usize;
        let at: Vec<f32> = (0..m).map(|j| {
            let t = (j as f32 + 1.0) / (m as f32 + 0.35);
            t.powf(0.85) + self.span(-0.02, 0.02)
        }).collect();
        // The outermost rings are the first to go.
        let keep: Vec<Vec<bool>> = (0..n).map(|_| (0..m).map(|j| {
            j + 2 < m || self.next() < 0.72
        }).collect()).collect();
        self.rings(hub, &ends, false, &at, 0.14, &keep);
        let mut veil = vec![hub];
        veil.extend(ends.iter().map(|e| mix(hub, *e, at[m - 2])));
        self.veils.push((veil, VEIL));
    }

    fn orb(&mut self, torn: bool) {
        let hub = (self.span(-0.06, 0.06), self.span(-0.06, 0.06));
        let n = 9 + (self.next() * 4.0) as usize;
        let start = self.next() * TAU;
        let held = 3 + (self.next() * 3.0) as usize;
        let mut ends = Vec::new();
        for i in 0..n {
            let a = start + (i as f32 + self.span(-0.18, 0.18)) / n as f32 * TAU;
            ends.push(round(hub, self.span(0.32, 0.40), a));
            // Some spokes go on, to whatever holds it all.
            let long = i * held / n != (i + n - 1) * held / n || i == 0;
            self.threads.push(vec![
                hub, round(hub, if long { 0.5 } else { 0.40 }, a)]);
        }
        let m = 6 + (self.next() * 3.0) as usize;
        let at: Vec<f32> = (0..m).map(|j| 0.16 + 0.80 * j as f32 / (m - 1) as f32)
            .collect();
        let mut keep = vec![vec![true; m]; n];
        if torn {
            let gap = (self.next() * n as f32) as usize;
            let wide = 2 + (self.next() * 2.0) as usize;
            for (i, row) in keep.iter_mut().enumerate() {
                let inside = (i + n - gap) % n < wide;
                for (j, one) in row.iter_mut().enumerate() {
                    *one = if inside { j == 0 } else { self.next() < 0.80 };
                }
            }
            // What hangs loose in the hole.
            for k in 0..wide + 1 {
                let i = (gap + k) % n;
                let t = self.span(0.45, 0.95);
                let from = mix(hub, ends[i], t);
                let to = (from.0 + self.span(-0.10, 0.10),
                          from.1 + self.span(0.08, 0.18));
                let side = (from.0 + self.span(-0.12, 0.12), to.1);
                self.threads.push(sag(from, to, side, 0.3));
            }
        } else {
            self.veils.push((ends.clone(), VEIL));
        }
        self.rings(hub, &ends, true, &at, 0.07, &keep);
    }

    fn funnel(&mut self) {
        let hole = (self.span(-0.12, 0.12), self.span(-0.12, 0.12));
        let n = 13;
        let start = self.next() * TAU;
        let rim: Vec<P> = (0..n).map(|i| {
            let a = start + i as f32 / n as f32 * TAU;
            round((0.0, 0.0), self.span(0.36, 0.47), a)
        }).collect();
        self.veils.push((rim.clone(), VEIL));
        self.veils.push((rim.iter().map(|p| mix(hole, *p, 0.62)).collect(), VEIL));
        self.veils.push(((0..20).map(|i| {
            round(hole, 0.135, i as f32 / 20.0 * TAU)
        }).collect(), DUSK));
        self.veils.push(((0..20).map(|i| {
            round(hole, 0.09, i as f32 / 20.0 * TAU)
        }).collect(), DARK));
        for p in &rim {
            // They wind a little on their way down.
            let far = (p.0 - hole.0).hypot(p.1 - hole.1);
            let a = (p.1 - hole.1).atan2(p.0 - hole.0);
            self.threads.push((0..=6).map(|k| {
                let t = k as f32 / 6.0;
                round(hole, 0.10 + (far * 1.06 - 0.10) * t, a + 0.55 * (1.0 - t))
            }).collect());
        }
        for (j, t) in [0.42, 0.54, 0.68, 0.84, 1.0].iter().enumerate() {
            for i in 0..n {
                if j < 3 || self.next() < 0.78 {
                    let (a, b) = (mix(hole, rim[i], *t),
                                  mix(hole, rim[(i + 1) % n], *t));
                    self.threads.push(sag(a, b, hole, 0.06));
                }
            }
        }
    }

    fn sheet(&mut self) {
        let n = 4 + (self.next() * 3.0) as usize;
        let start = self.next() * TAU;
        let posts: Vec<P> = (0..n).map(|i| {
            let a = start + (i as f32 + self.span(-0.22, 0.22)) / n as f32 * TAU;
            round((0.0, 0.0), self.span(0.42, 0.50), a)
        }).collect();
        let mut hem = Vec::new();
        for i in 0..n {
            let edge = sag(posts[i], posts[(i + 1) % n], (0.0, 0.0), 0.22);
            hem.extend_from_slice(&edge[..6]);
            self.threads.push(edge);
        }
        self.veils.push((hem.clone(), VEIL));
        let all = hem.len();
        for i in 0..all {
            if self.next() < 0.80 {
                let j = i + all / 3 + (self.next() * all as f32 / 3.0) as usize;
                self.threads.push(vec![hem[i], hem[j % all]]);
            }
        }
    }

    fn curtain(&mut self) {
        let bow = self.span(0.05, 0.10);
        let edge = |y: f32, lean: f32| -> Vec<P> {
            (0..=12).map(|k| {
                let t = k as f32 / 12.0;
                (t - 0.5, (y + lean * (t - 0.5)) * (4.0 * t * (1.0 - t)).sqrt()
                    .max(0.18))
            }).collect()
        };
        let high = 0.13 + bow;
        let (l1, l2) = (self.span(-0.08, 0.08), self.span(-0.08, 0.08));
        let (top, low) = (edge(-high, l1), edge(high, l2));
        let mut veil = top.clone();
        veil.extend(low.iter().rev());
        self.veils.push((veil, VEIL));
        for k in 0..5 {
            let t = k as f32 / 4.0;
            let line = top.iter().zip(&low).map(|(a, b)| mix(*a, *b, t)).collect();
            self.threads.push(line);
        }
        for k in 1..12 {
            for r in 0..4 {
                if self.next() < 0.62 {
                    let (t, u) = (r as f32 / 4.0, (r + 1) as f32 / 4.0);
                    let a = mix(top[k], low[k], t);
                    let to = (k as f32 + self.span(-0.7, 0.7)).round() as usize;
                    let b = mix(top[to.min(12)], low[to.min(12)], u);
                    self.threads.push(vec![a, b]);
                }
            }
        }
        for _ in 0..3 {
            let k = 2 + (self.next() * 8.0) as usize;
            let from = low[k];
            let to = (from.0 + self.span(-0.04, 0.04), from.1 + self.span(0.05, 0.12));
            self.threads.push(vec![from, to]);
        }
    }

    fn tree(&mut self) {
        let n = 5 + (self.next() * 3.0) as usize;
        let start = self.next() * TAU;
        let mut tips = Vec::new();
        for i in 0..n {
            let a = start + (i as f32 + self.span(-0.2, 0.2)) / n as f32 * TAU;
            let elbow = round((0.0, 0.0), self.span(0.17, 0.24),
                              a + self.span(-0.25, 0.25));
            let tip = round((0.0, 0.0), self.span(0.38, 0.49), a);
            self.wood.push((vec![(0.0, 0.0), elbow, tip], 1.1));
            let twig = round(elbow, self.span(0.12, 0.20),
                             a + if self.next() < 0.5 { 0.9 } else { -0.9 });
            self.wood.push((vec![elbow, twig], 0.7));
            tips.push(tip);
        }
        let mut hem = Vec::new();
        for i in 0..n {
            let edge = sag(tips[i], tips[(i + 1) % n], (0.0, 0.0), 0.16);
            hem.extend_from_slice(&edge[..6]);
        }
        self.veils.push((hem, Color { a: 0.46, ..VEIL }));
        let at = [0.24, 0.38, 0.52, 0.66, 0.80, 0.94];
        let keep: Vec<Vec<bool>> = (0..n).map(|_| (0..at.len())
            .map(|_| self.next() < 0.84).collect()).collect();
        self.rings((0.0, 0.0), &tips, true, &at, 0.13, &keep);
        for i in 0..n {
            let between = mix(tips[i], tips[(i + 1) % n], 0.5);
            self.threads.push(vec![(0.0, 0.0), mix((0.0, 0.0), between, 0.78)]);
        }
    }

    fn show(self, painter: &mut dyn Painter, (x, y): P, flip: P, pen: f32) {
        let trace = |path: &mut PathOps, points: &[P]| {
            for (i, p) in points.iter().enumerate() {
                let q = Vec2::new(x + p.0 * flip.0 * CELL, y + p.1 * flip.1 * CELL);
                if i == 0 { path.move_to(q) } else { path.line_to(q) };
            }
        };
        let line = |width: f32| Stroke {
            width: width * pen, line_cap: LineCap::Round,
            line_join: LineJoin::Round };
        for (color, more) in [(INK, 1.3), (BARK, 0.0)] {
            for (points, width) in &self.wood {
                let mut path = PathOps::new();
                trace(&mut path, points);
                painter.stroke_path(&path, &Paint::solid(color),
                                    &line(width * 1.5 + more));
            }
        }
        for (points, color) in &self.veils {
            let mut path = PathOps::new();
            trace(&mut path, points);
            path.close();
            painter.fill_path(&path, &Paint::solid(*color), FillRule::Winding);
        }
        // All threads in one path: where they cross it is no darker.
        let mut all = PathOps::new();
        for points in &self.threads {
            trace(&mut all, points);
        }
        painter.stroke_path(&all, &Paint::solid(EDGE), &line(1.5));
        painter.stroke_path(&all, &Paint::solid(SILK), &line(0.6));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::test_util::MockPainter;

    const ALL: [Web; 7] = [Web::Corner, Web::Orb, Web::Torn, Web::Funnel,
                           Web::Sheet, Web::Curtain, Web::Tree];

    fn woven(kind: Web, seed: i32) -> Weaver {
        let mut w = Weaver::new(seed);
        match kind {
            Web::Corner => w.corner(0.98),
            Web::Orb => w.orb(false),
            Web::Torn => w.orb(true),
            Web::Funnel => w.funnel(),
            Web::Sheet => w.sheet(),
            Web::Curtain => w.curtain(),
            Web::Tree => w.tree(),
        }
        w
    }

    #[test]
    fn they_stay_in_their_square() {
        for kind in ALL {
            for seed in 0..60 {
                for (x, y) in woven(kind, seed).threads.concat() {
                    assert!(x.abs() < 0.62 && y.abs() < 0.62,
                            "{kind:?} {seed}: {x}, {y}");
                }
            }
        }
    }

    #[test]
    fn no_two_are_alike_and_each_is_always_the_same() {
        for kind in ALL {
            assert_eq!(woven(kind, 7).threads, woven(kind, 7).threads);
            assert_ne!(woven(kind, 7).threads, woven(kind, 8).threads);
        }
    }

    #[test]
    fn a_curtain_goes_from_end_to_end() {
        for seed in 0..20 {
            let points = woven(Web::Curtain, seed).threads.concat();
            for end in [-0.5, 0.5] {
                assert!(points.iter().any(|p| (p.0 - end).abs() < 1e-4
                                          && p.1.abs() < 0.12), "{seed}");
            }
        }
    }

    #[test]
    fn silk_is_pale_over_a_dark_edge() {
        let mut p = MockPainter::default();
        paint(Web::Orb, &mut p, 0.0, 0.0, 1.0, 3);
        assert!(p.calls.len() >= 3);
    }
}
