//! The texture of a ground: fine marks, tone upon tone, as a hand lays
//! them on a wash. The maps of hexes and the plans of the sites are drawn
//! with the same ones, each at its own scale.
//!
//! The marks go by the whole picture and not by its pieces, so that they
//! run on from one piece to the next; and they come and go. All the marks
//! of a kind are one path, so a large map takes no more strokes than a
//! small one.

use std::collections::HashMap;

use super::{Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOp, PathOps, Stroke, Vec2};
use crate::rng::SplitMix64;

use Grain::*;

/// Chance, the same for the same seed on every machine.
pub struct Dice(SplitMix64);

impl Dice {
    pub fn new(seed: u64, about: &[i32]) -> Dice {
        let mut state = seed;
        for &a in about {
            let mixed = state ^ (a as i64 as u64).wrapping_mul(0x9e37_79b9);
            state = SplitMix64::from_seed(mixed).next_u64();
        }
        Dice(SplitMix64::from_seed(state))
    }

    /// From 0 to 1.
    pub fn unit(&mut self) -> f32 {
        (self.0.next_u64() >> 40) as f32 / (1u64 << 24) as f32
    }

    pub fn between(&mut self, a: f32, b: f32) -> f32 {
        a + (b - a) * self.unit()
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Grain {
    /// Uneven stains, darker than the wash.
    Stains,
    Dots,
    /// Blades of grass, one or two together.
    Blades,
    /// Small open curves, like the crowns of a wood from afar.
    Leaves,
    /// Short lines side by side, as the shade on a rock.
    Hatch,
    /// Level lines, as on still water.
    Level,
    /// Stars of four points: glitter.
    Glints,
    /// Lines beside each other that sway together: sand, wind, swell.
    /// The number is how steeply they fall to the right.
    Flow(f32),
    /// Lines of the same height.
    Contours,
    /// Dried mud.
    Cracks,
}

/// One kind of mark on the ground of a land.
pub struct Coat {
    pub grain: Grain,
    pub tone: Color,
    /// How wide its lines are.
    pub wide: f32,
    /// How far apart the marks are.
    pub apart: f32,
    /// How much of the ground has them, from 0 to 1.
    pub share: f32,
}

pub const fn coat(
    grain: Grain,
    (r, g, b, a): (u8, u8, u8, f32),
    wide: f32,
    apart: f32,
    share: f32,
) -> Coat {
    Coat { grain, tone: Color::rgba(r, g, b, a), wide, apart, share }
}

/// A field that goes slowly up and down between 0 and 1.
pub struct Swell {
    seed: u64,
    about: i32,
    known: HashMap<(i32, i32), f32>,
}

impl Swell {
    pub fn new(seed: u64, about: i32) -> Swell {
        Swell { seed, about, known: HashMap::new() }
    }

    pub fn at(&mut self, x: f32, y: f32) -> f32 {
        let (i, j) = (x.floor() as i32, y.floor() as i32);
        let ease = |t: f32| t * t * (3.0 - 2.0 * t);
        let (u, v) = (ease(x - x.floor()), ease(y - y.floor()));
        let (seed, about) = (self.seed, self.about);
        let mut of = |i, j| {
            *self
                .known
                .entry((i, j))
                .or_insert_with(|| Dice::new(seed, &[about, i, j]).unit())
        };
        let top = of(i, j) * (1.0 - u) + of(i + 1, j) * u;
        let bottom = of(i, j + 1) * (1.0 - u) + of(i + 1, j + 1) * u;
        top * (1.0 - v) + bottom * v
    }
}

/// Whether a point is inside a ring.
pub fn inside(ring: &[Vec2], p: Vec2) -> bool {
    let mut odd = false;
    let mut a = ring[ring.len() - 1];
    for &b in ring {
        if (a.y > p.y) != (b.y > p.y)
            && p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x
        {
            odd = !odd;
        }
        a = b;
    }
    odd
}

/// What the marks of one coat are drawn into.
#[derive(Default)]
pub struct Marks {
    pub path: PathOps,
    /// The lines of the path, by their two ends.
    #[cfg(test)]
    pub ends: Vec<(Vec2, Vec2)>,
}

impl Marks {
    fn line(&mut self, a: Vec2, b: Vec2) {
        self.path.move_to(a);
        self.path.line_to(b);
        #[cfg(test)]
        self.ends.push((a, b));
    }

    fn bow(&mut self, a: Vec2, over: Vec2, b: Vec2) {
        self.path.move_to(a);
        self.path.quad_to(over, b);
        #[cfg(test)]
        self.ends.push((a, b));
    }
}

/// Where a net of marks lies on the picture, and how large it is drawn.
#[derive(Clone, Copy)]
pub struct Net {
    pub seed: u64,
    /// The length of a unit.
    pub k: f32,
    pub origin: Vec2,
}

impl Net {
    /// A place on the picture, by its units from the origin.
    pub fn point(&self, x: f32, y: f32) -> Vec2 {
        Vec2::new(self.origin.x + x * self.k, self.origin.y + y * self.k)
    }
}

/// Whether a mark may lie on a point.
type On<'a> = &'a dyn Fn(Vec2) -> bool;

/// The marks of one coat, laid cell by cell over a net.
pub struct Weave<'a> {
    net: Net,
    coat: &'a Coat,
    /// Which of the coats of its ground it is.
    n: i32,
    thick: Swell,
    lie: Swell,
    pub marks: Marks,
}

impl<'a> Weave<'a> {
    pub fn new(net: Net, coat: &'a Coat, n: i32) -> Weave<'a> {
        let (thick, lie) = (Swell::new(net.seed, 20 + n), Swell::new(net.seed, 30));
        Weave { net, coat, n, thick, lie, marks: Marks::default() }
    }

    /// The side of a cell, in units.
    pub fn step(&self) -> f32 {
        match self.coat.grain {
            // These are followed in small steps.
            Flow(_) => 2.6,
            Contours => 2.8,
            _ => self.coat.apart,
        }
    }

    pub fn cell(&mut self, (i, j): (i32, i32), on: On) {
        let (net, coat, step) = (self.net, self.coat, self.step());
        let (x, y) = (i as f32 * step, j as f32 * step);
        // Where the marks thin out, and where there are none.
        let here = self.thick.at(x / 17.0, y / 13.0);
        let bare = here - (0.75 - coat.share * 0.6);
        match coat.grain {
            Flow(_) | Contours => {
                if bare >= 0.0 {
                    self.cross((x, y), step, on);
                }
            }
            Cracks => self.crack((i, j), on, bare),
            _ => {
                let mut dice = Dice::new(net.seed, &[40 + self.n, i, j]);
                if bare < dice.between(-0.12, 0.12) {
                    return;
                }
                let half = step * 0.5;
                let p = net.point(
                    x + half * dice.between(0.1, 1.9),
                    y + half * dice.between(0.1, 1.9),
                );
                self.mark(p, on, &mut dice);
            }
        }
    }

    /// The height of a point, for the lines that go by it.
    fn height(&mut self, x: f32, y: f32) -> f32 {
        let (coat, lie) = (self.coat, &mut self.lie);
        match coat.grain {
            Flow(fall) => {
                (y - fall * x + 9.0 * lie.at(x / 24.0, y / 30.0)) / coat.apart
            }
            _ => {
                // Two nets across each other: the squares of one alone
                // would show.
                let (x, y) = (x / coat.apart, y / coat.apart);
                5.0 * lie.at(0.88 * x - 0.48 * y, 0.48 * x + 0.88 * y)
                    + 4.0 * lie.at(0.7 * x + 0.9 * y + 50.0, 0.7 * y - 0.9 * x)
            }
        }
    }

    /// The lines of whole heights through a cell.
    fn cross(
        &mut self,
        (x, y): (f32, f32),
        step: f32,
        on: On,
    ) {
        let net = self.net;
        let corners =
            [(x, y), (x + step, y), (x + step, y + step), (x, y + step)];
        let h = corners.map(|(x, y)| self.height(x, y));
        let low = h.iter().copied().fold(f32::MAX, f32::min).ceil() as i32;
        let high = h.iter().copied().fold(f32::MIN, f32::max).floor() as i32;
        for level in low..=high {
            let level = level as f32;
            let mut cut: Vec<Vec2> = Vec::with_capacity(4);
            for n in 0..4 {
                let (a, b) = (h[n], h[(n + 1) % 4]);
                if (a < level) != (b < level) {
                    let (p, q) = (corners[n], corners[(n + 1) % 4]);
                    cut.push(mix(
                        net.point(p.0, p.1),
                        net.point(q.0, q.1),
                        (level - a) / (b - a),
                    ));
                }
            }
            for ends in cut.chunks_exact(2) {
                if ends.iter().all(|p| on(*p)) {
                    self.marks.line(ends[0], ends[1]);
                }
            }
        }
    }

    /// Two sides of a plate of dried mud: bricks, with their corners
    /// moved.
    fn crack(
        &mut self,
        (i, j): (i32, i32),
        on: On,
        bare: f32,
    ) {
        let net = self.net;
        let (seed, coat) = (self.net.seed, self.coat);
        let corner = |i: i32, j: i32| {
            let mut dice = Dice::new(seed, &[50, i, j]);
            let half = if (i + j).rem_euclid(2) == 0 { 0.22 } else { -0.22 };
            net.point(
                (i as f32 + dice.between(-0.3, 0.3)) * coat.apart,
                (j as f32 + half + dice.between(-0.25, 0.25)) * coat.apart,
            )
        };
        let a = corner(i, j);
        let mut dice = Dice::new(seed, &[51, i, j]);
        for (b, there) in [
            (corner(i + 1, j), true),
            (corner(i, j + 1), (i + j).rem_euclid(2) == 0),
        ] {
            if bare > dice.between(-0.1, 0.25)
                && there
                && on(a)
                && on(b)
            {
                self.marks.line(a, b);
            }
        }
    }

    fn mark(
        &mut self,
        p: Vec2,
        on: On,
        dice: &mut Dice,
    ) {
        let (k, coat) = (self.net.k, self.coat);
        let to = |x: f32, y: f32| Vec2::new(p.x + x * k, p.y + y * k);
        let all = |points: &[Vec2]| points.iter().all(|q| on(*q));
        match coat.grain {
            Dots => {
                if all(&[p]) {
                    self.marks.line(p, to(0.05, 0.0));
                }
            }
            Blades => {
                let (lean, tall) = (dice.between(-0.7, 0.7), dice.between(1.5, 2.6));
                let ends = [p, to(lean, -tall)];
                if all(&ends) {
                    self.marks.line(ends[0], ends[1]);
                    let next = [to(1.0, 0.1), to(1.4 + lean, 0.3 - tall * 0.8)];
                    if dice.unit() < 0.5 && all(&next) {
                        self.marks.line(next[0], next[1]);
                    }
                }
            }
            Leaves => {
                let (w, turn) = (dice.between(1.1, 1.9), dice.between(-0.4, 0.4));
                let ends = [to(-w, turn), to(w, -turn)];
                if all(&ends) {
                    self.marks.bow(ends[0], to(0.0, -w * 1.7), ends[1]);
                }
            }
            Hatch => {
                let long = dice.between(2.6, 4.4);
                for n in 0..3 + (dice.unit() * 2.0) as i32 {
                    let (x, l) = (n as f32 * 1.3, long * (1.0 - 0.18 * n as f32));
                    let ends = [to(x, 0.4 * x), to(x - l * 0.55, 0.4 * x + l)];
                    if all(&ends) {
                        self.marks.line(ends[0], ends[1]);
                    }
                }
            }
            Level => {
                let w = dice.between(1.0, 3.6);
                let ends = [to(-w, 0.0), to(w, 0.0)];
                if all(&ends) {
                    self.marks.line(ends[0], ends[1]);
                }
            }
            Glints => {
                let s = dice.between(0.9, 1.7);
                let ends = [to(-s, 0.0), to(s, 0.0), to(0.0, -s), to(0.0, s)];
                if all(&ends) {
                    self.marks.line(ends[0], ends[1]);
                    self.marks.line(ends[2], ends[3]);
                }
            }
            Stains => {
                let r = coat.apart * dice.between(0.45, 0.95);
                let ring: Vec<Vec2> = (0..9)
                    .map(|n| {
                        let a = n as f32 * std::f32::consts::TAU / 9.0;
                        let mut r = r * dice.between(0.75, 1.15);
                        // Drawn in till it is on its own land.
                        while r > 0.5 && !all(&[to(r * 1.25 * a.cos(), r * a.sin())]) {
                            r *= 0.8;
                        }
                        to(r * 1.25 * a.cos(), r * a.sin())
                    })
                    .collect();
                let half = |n: usize| mix(ring[n % 9], ring[(n + 1) % 9], 0.5);
                self.marks.path.move_to(half(8));
                for n in 0..9 {
                    self.marks.path.quad_to(ring[n], half(n));
                }
                self.marks.path.close();
            }
            Flow(_) | Contours | Cracks => {}
        }
    }}

impl Marks {
    /// Lay them on the picture; `k` is the length of a unit.
    pub fn draw<P: Painter + ?Sized>(&self, p: &mut P, coat: &Coat, k: f32) {
        if self.path.ops.is_empty() {
            return;
        }
        let paint = Paint::solid(coat.tone);
        if coat.grain == Stains {
            p.fill_path(&self.path, &paint, FillRule::Winding);
        } else {
            p.stroke_path(&self.path, &paint, &round(coat.wide * k));
        }
    }
}

pub fn round(width: f32) -> Stroke {
    Stroke { width, line_cap: LineCap::Round, line_join: LineJoin::Round }
}

/// Washes are not even: pale and dark blots about a point, one over
/// another, so that no edge shows.
pub fn blots<P: Painter + ?Sized>(p: &mut P, at: Vec2, size: f32, dice: &mut Dice) {
    for tone in [Color::rgb(0xff, 0xff, 0xff), Color::rgb(0x60, 0x50, 0x30)] {
        blot(p, at, size, tone.with_alpha(0.013), dice);
    }
}

/// One of those blots.
pub fn blot<P: Painter + ?Sized>(
    p: &mut P, at: Vec2, size: f32, tone: Color, dice: &mut Dice,
) {
    let r = size * dice.between(0.6, 0.9);
    let x = at.x + size * dice.between(-0.4, 0.4);
    let y = at.y + size * dice.between(-0.4, 0.4);
    for n in 1..=6 {
        let r = r * n as f32 / 6.0;
        p.fill_ellipse(x, y, r * 1.2, r, &Paint::solid(tone));
    }
}

/// The box a path lies in.
pub fn bounds(path: &PathOps) -> Option<(f32, f32, f32, f32)> {
    let mut all: Option<(f32, f32, f32, f32)> = None;
    for op in &path.ops {
        let p = match *op {
            PathOp::MoveTo(p) | PathOp::LineTo(p) => p,
            PathOp::QuadTo(_, p) | PathOp::CubicTo(_, _, p) => p,
            PathOp::Close => continue,
        };
        let (x0, y0, x1, y1) = all.unwrap_or((p.x, p.y, p.x, p.y));
        all = Some((x0.min(p.x), y0.min(p.y), x1.max(p.x), y1.max(p.y)));
    }
    all
}

fn mix(a: Vec2, b: Vec2, t: f32) -> Vec2 {
    Vec2::new(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_swell_is_even_and_stays_between_its_bounds() {
        let mut swell = Swell::new(7, 1);
        let mut last = swell.at(-3.0, 0.4);
        for n in 1..600 {
            let next = swell.at(-3.0 + n as f32 * 0.01, 0.4);
            assert!((0.0..=1.0).contains(&next) && (next - last).abs() < 0.03);
            last = next;
        }
    }
}
