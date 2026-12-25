//! Water, as a pen draws it: waves of several kinds, the lines along a
//! shore, and lines that break off and go on. The maps of hexes and the
//! plans of the sites draw theirs with the same hand.

use std::collections::HashMap;
use std::f32::consts::TAU;

use super::ground::{round, Dice, Swell};
use super::{Color, Paint, Painter, PathOps, Vec2};

pub type Line = Vec<Vec2>;

/// The ink of waves.
pub const WAVE: Color = Color::rgb(0x4f, 0x7f, 0x95);
/// The ink of the lines that follow a shore.
const SHORE_LINE: Color = Color::rgb(0x62, 0x99, 0xb3);

/// The kinds of waves, and how common each is.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    /// Crests that roll in on themselves, like snails.
    Curls,
    /// Small peaks side by side.
    Crests,
    /// Arches within arches, like scales.
    Scales,
    /// Short level strokes, one below another.
    Strokes,
    /// A long low wave, broken off.
    Swell,
    /// Water that turns round and round.
    Whirl,
}

pub const KINDS: &[(Kind, f32)] = &[
    (Kind::Curls, 0.30),
    (Kind::Crests, 0.18),
    (Kind::Scales, 0.14),
    (Kind::Strokes, 0.16),
    (Kind::Swell, 0.18),
    (Kind::Whirl, 0.04),
];

/// A kind of wave; `pick` goes from 0 to 1.
pub fn kind(pick: f32) -> Kind {
    let mut left = pick;
    for &(kind, share) in KINDS {
        if left < share {
            return kind;
        }
        left -= share;
    }
    Kind::Swell
}

/// The lines of a wave about its middle, some twelve units wide. No two
/// are the same, even of one kind.
pub fn wave(kind: Kind, dice: &mut Dice) -> Vec<Line> {
    let mut out: Vec<Line> = Vec::new();
    match kind {
        Kind::Curls => {
            let many = 1 + (dice.unit() * 2.6) as i32;
            let mut r = dice.between(1.7, 2.5);
            let mut x = -2.4 * (many - 1) as f32;
            for _ in 0..many {
                out.push(curl(x, r, dice.between(1.25, 1.75)));
                x += 2.9 * r;
                r *= dice.between(0.68, 1.02);
            }
            if dice.unit() < 0.6 {
                let (from, long) = (dice.between(-6.5, -2.0), dice.between(3.0, 7.0));
                out.push(ripple(from, 1.7, long, 0.4));
            }
        }
        Kind::Crests => {
            let many = 2 + (dice.unit() * 3.0) as i32;
            let mut x = -1.8 * many as f32;
            let mut line: Line = Vec::new();
            for _ in 0..many {
                let (wide, deep) = (dice.between(2.8, 4.4), dice.between(1.1, 1.9));
                for n in 0..=6 {
                    let t = n as f32 / 6.0;
                    let y = deep * (4.0 * t * (1.0 - t)) - deep * 0.6;
                    line.push(Vec2::new(x + wide * t, y));
                }
                x += wide;
                // Now and then the pen is lifted between two.
                if dice.unit() < 0.3 {
                    out.push(std::mem::take(&mut line));
                    x += 0.9;
                }
            }
            if line.len() > 1 {
                out.push(line);
            }
        }
        Kind::Scales => {
            let mut x = dice.between(-3.0, -1.0);
            for n in 0..1 + (dice.unit() * 2.0) as i32 {
                let r = dice.between(2.8, 4.0) * if n == 0 { 1.0 } else { 0.75 };
                for (by, from, to) in [(1.0, 0.02, 0.98), (0.64, 0.05, 0.95), (0.3, 0.1, 0.9)] {
                    let to = to - 0.18 * dice.unit();
                    out.push(arc((x, 1.0), r * by, 0.5 + from * 0.5, 0.5 + to * 0.5));
                }
                x += 1.9 * r;
            }
        }
        Kind::Strokes => {
            for n in 0..2 + (dice.unit() * 2.0) as i32 {
                let long = dice.between(3.0, 8.5);
                let from = dice.between(-6.0, 5.5 - long);
                out.push(ripple(from, n as f32 * 1.9 - 1.9, long, 0.28));
            }
        }
        Kind::Swell => {
            let (long, high) = (dice.between(9.0, 13.0), dice.between(0.9, 1.5));
            let gap = dice.between(0.35, 0.7);
            let all = ripple(-long / 2.0, 0.0, long, high);
            let at = (gap * all.len() as f32) as usize;
            out.push(all[..at].to_vec());
            out.push(all[at + 1..].to_vec());
            if dice.unit() < 0.5 {
                out.push(ripple(dice.between(-4.0, 0.0), 2.2, long * 0.35, high * 0.6));
            }
        }
        Kind::Whirl => {
            let (r, turns) = (dice.between(3.6, 5.0), dice.between(2.0, 2.7));
            out.push(spiral((0.0, 0.0), r, 0.0, turns, 0.55));
            out.push(arc_flat((0.0, 0.0), r * 1.35, 0.08, 0.36, 0.55));
            out.push(arc_flat((0.0, 0.0), r * 1.35, 0.55, 0.83, 0.55));
        }
    }
    out.retain(|l| l.len() > 1);
    if dice.unit() < 0.5 {
        out.iter_mut().flatten().for_each(|p| p.x = -p.x);
    }
    out
}

/// A low wavering line.
fn ripple(from: f32, y: f32, long: f32, high: f32) -> Line {
    let n = (long * 1.3).ceil().max(4.0) as i32;
    (0..=n)
        .map(|i| {
            let t = i as f32 / n as f32;
            Vec2::new(from + long * t, y - high * (t * TAU * (long / 9.0).max(0.5)).sin())
        })
        .collect()
}

fn arc(at: (f32, f32), r: f32, from: f32, to: f32) -> Line {
    arc_flat(at, r, from, to, 1.0)
}

/// Part of an ellipse; the ends are in turns, clockwise from the right.
fn arc_flat(at: (f32, f32), r: f32, from: f32, to: f32, flat: f32) -> Line {
    (0..=10)
        .map(|i| {
            let a = (from + (to - from) * i as f32 / 10.0) * TAU;
            Vec2::new(at.0 + r * a.cos(), at.1 + r * a.sin() * flat)
        })
        .collect()
}

/// A line that turns inwards, from the angle `from`.
pub fn spiral(at: (f32, f32), r: f32, from: f32, turns: f32, flat: f32) -> Line {
    let n = (turns * 13.0) as i32;
    (0..=n)
        .map(|i| {
            let t = i as f32 / n as f32;
            let (a, r) = (from + turns * TAU * t, r * (1.0 - 0.86 * t));
            Vec2::new(at.0 + r * a.cos(), at.1 + r * a.sin() * flat)
        })
        .collect()
}

/// A breaker: its back rises from the left and its crest rolls in.
fn curl(x: f32, r: f32, turns: f32) -> Line {
    let snail = spiral((x, 0.6 - r), r, -2.5, turns, 1.0);
    let (a, c) = (Vec2::new(x - 2.7 * r, 0.8), snail[0]);
    let b = Vec2::new(c.x - 0.96 * r, c.y + 1.28 * r);
    let mut line: Line = (0..6)
        .map(|i| {
            let t = i as f32 / 6.0;
            let on = |a: f32, b: f32, c: f32| {
                (1.0 - t) * (1.0 - t) * a + 2.0 * t * (1.0 - t) * b + t * t * c
            };
            Vec2::new(on(a.x, b.x, c.x), on(a.y, b.y, c.y))
        })
        .collect();
    line.extend(snail);
    line
}

pub fn trace(path: &mut PathOps, line: &[Vec2]) {
    for (i, &p) in line.iter().enumerate() {
        if i == 0 { path.move_to(p) } else { path.line_to(p) };
    }
}

/// How a line is broken: how long its strokes and its gaps are, and how
/// often there is a gap between two strokes at all.
#[derive(Clone, Copy)]
pub struct Hand {
    pub on: (f32, f32),
    pub off: (f32, f32),
    pub gaps: f32,
}

/// A line drawn in strokes, some with a light hand and some with a heavy
/// one: the first path is of the light ones.
pub fn broken(out: &mut [PathOps; 2], line: &[Vec2], hand: &Hand, k: f32, dice: &mut Dice) {
    let Some(&first) = line.first() else { return };
    let mut heavy = usize::from(dice.unit() < 0.5);
    let mut drawing = true;
    let mut left = k * dice.between(hand.on.0, hand.on.1) * dice.between(0.3, 1.0);
    out[heavy].move_to(first);
    for pair in line.windows(2) {
        let (a, b) = (pair[0], pair[1]);
        let long = (b.x - a.x).hypot(b.y - a.y);
        let mut done = 0.0;
        while long - done > left {
            done += left;
            let p = mix(a, b, done / long);
            if drawing {
                out[heavy].line_to(p);
            }
            if drawing && dice.unit() < hand.gaps {
                drawing = false;
                left = k * dice.between(hand.off.0, hand.off.1);
            } else {
                drawing = true;
                heavy = usize::from(dice.unit() < 0.5);
                out[heavy].move_to(p);
                left = k * dice.between(hand.on.0, hand.on.1);
            }
        }
        left -= long - done;
        if drawing {
            out[heavy].line_to(b);
        }
    }
}

/// Stroke what `broken` made: light and heavy.
pub fn ink<P: Painter + ?Sized>(p: &mut P, lines: &[PathOps; 2], color: Color, wide: (f32, f32)) {
    for (path, wide) in lines.iter().zip([wide.0, wide.1]) {
        if !path.ops.is_empty() {
            p.stroke_path(path, &Paint::solid(color), &round(wide));
        }
    }
}

fn mix(a: Vec2, b: Vec2, t: f32) -> Vec2 {
    Vec2::new(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t)
}

/// The same line with its points `step` apart.
pub fn even(line: &[Vec2], step: f32) -> Line {
    let Some(&first) = line.first() else { return Vec::new() };
    let mut out = vec![first];
    let mut left = step;
    for pair in line.windows(2) {
        let long = (pair[1].x - pair[0].x).hypot(pair[1].y - pair[0].y);
        let mut done = 0.0;
        while long - done >= left {
            done += left;
            out.push(mix(pair[0], pair[1], done / long));
            left = step;
        }
        left -= long - done;
    }
    out
}

/// Points, found by where they are.
pub struct Near {
    mesh: f32,
    cells: HashMap<(i32, i32), Vec<Vec2>>,
}

impl Near {
    /// `mesh` is about as far as one will ask.
    pub fn new(points: impl IntoIterator<Item = Vec2>, mesh: f32) -> Near {
        let mut near = Near { mesh, cells: HashMap::new() };
        for p in points {
            near.cells.entry(near.cell(p)).or_default().push(p);
        }
        near
    }

    fn cell(&self, p: Vec2) -> (i32, i32) {
        ((p.x / self.mesh).floor() as i32, (p.y / self.mesh).floor() as i32)
    }

    /// Whether any of them is nearer than `by`.
    pub fn within(&self, p: Vec2, by: f32) -> bool {
        let (i, j) = self.cell(p);
        let reach = (by / self.mesh).ceil() as i32;
        (i - reach..=i + reach).any(|i| {
            (j - reach..=j + reach).any(|j| {
                self.cells.get(&(i, j)).is_some_and(|there| {
                    there.iter().any(|q| (q.x - p.x).hypot(q.y - p.y) < by)
                })
            })
        })
    }
}

/// Lines beside these, `out` away on either side. Where a shore bends
/// back on itself they stop.
fn beside(shores: &[Line], out: f32, seed: u64) -> Vec<Line> {
    let near = Near::new(shores.iter().flatten().copied(), out);
    let mut sway = Swell::new(seed, 60);
    let mut lines = Vec::new();
    for shore in shores {
        let last = shore.len() - 1;
        for side in [-1.0, 1.0] {
            let mut line: Line = Vec::new();
            for (i, p) in shore.iter().enumerate() {
                let (a, b) = (shore[i.saturating_sub(3)], shore[(i + 3).min(last)]);
                let long = (b.x - a.x).hypot(b.y - a.y).max(1e-3);
                // It strays a little, nearer and further.
                let by = out * (0.88 + 0.24 * sway.at(p.x / out / 4.0, p.y / out / 4.0));
                let q = Vec2::new(
                    p.x - side * by * (b.y - a.y) / long,
                    p.y + side * by * (b.x - a.x) / long,
                );
                if near.within(q, by * 0.93) {
                    lines.push(std::mem::take(&mut line));
                } else {
                    line.push(q);
                }
            }
            lines.push(line);
        }
    }
    lines.retain(|l| l.len() > 3);
    lines
}

/// The water along the shores: ever paler, with broken lines that follow
/// them, longer the nearer they are. `steps` say how wide each band is,
/// the widest first, and how pale. It is for the caller to keep it all on
/// the water.
pub fn shallows<P: Painter + ?Sized>(
    p: &mut P,
    shores: &[Line],
    wash: Option<Color>,
    steps: &[(f32, f32)],
    k: f32,
    seed: u64,
) {
    let narrow = steps.iter().map(|s| s.0).fold(f32::MAX, f32::min) * k;
    let shores: Vec<Line> =
        shores.iter().map(|l| even(l, narrow * 0.2)).filter(|l| l.len() > 1).collect();
    if shores.is_empty() {
        return;
    }
    if let Some(wash) = wash {
        let mut path = PathOps::new();
        shores.iter().for_each(|l| trace(&mut path, l));
        for &(wide, pale) in steps {
            let tone = |a: u8, b: u8| (a as f32 + (b as f32 - a as f32) * pale) as u8;
            let shallow =
                Color::rgb(tone(wash.r, 0xd8), tone(wash.g, 0xea), tone(wash.b, 0xe6));
            p.stroke_path(&path, &Paint::solid(shallow), &round(wide * k));
        }
    }
    for (n, &(wide, _)) in steps.iter().rev().enumerate() {
        let far = n as f32;
        let hand = Hand {
            on: (12.0 / (1.0 + far), 42.0 / (1.0 + far)),
            off: (2.5 + 2.5 * far, 8.0 + 9.0 * far),
            gaps: 0.75 + 0.1 * far,
        };
        let mut lines = [PathOps::new(), PathOps::new()];
        for (i, line) in beside(&shores, wide * k / 2.0, seed ^ n as u64).iter().enumerate() {
            let mut dice = Dice::new(seed, &[61, n as i32, i as i32]);
            broken(&mut lines, line, &hand, k, &mut dice);
        }
        let tone = SHORE_LINE.with_alpha(0.95 - 0.2 * far);
        ink(p, &lines, tone, (0.45 * k, 0.8 * k));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::PathOp;

    fn long(path: &PathOps) -> f32 {
        let (mut at, mut sum) = (Vec2::default(), 0.0);
        for op in &path.ops {
            match *op {
                PathOp::LineTo(p) => {
                    sum += (p.x - at.x).hypot(p.y - at.y);
                    at = p;
                }
                PathOp::MoveTo(p) => at = p,
                _ => {}
            }
        }
        sum
    }

    #[test]
    fn there_are_several_kinds_of_waves_and_each_keeps_to_its_size() {
        assert!((KINDS.iter().map(|k| k.1).sum::<f32>() - 1.0).abs() < 1e-4);
        for &(kind, _) in KINDS {
            let mut seen = Vec::new();
            for seed in 0..60 {
                let lines = wave(kind, &mut Dice::new(seed, &[]));
                assert!(!lines.is_empty(), "{kind:?}");
                for p in lines.iter().flatten() {
                    assert!(p.x.abs() < 13.0 && p.y.abs() < 7.0, "{kind:?} {seed} {p:?}");
                }
                seen.push(lines);
            }
            assert!(seen.windows(2).all(|w| w[0] != w[1]), "{kind:?}");
        }
        assert_eq!(kind(0.0), Kind::Curls);
        assert_eq!(kind(0.999), Kind::Whirl);
    }

    #[test]
    fn a_curl_rolls_in_on_itself() {
        let line = spiral((0.0, 0.0), 2.0, 0.0, 1.5, 1.0);
        let far = |p: &Vec2| p.x.hypot(p.y);
        assert!(line.windows(2).all(|w| far(&w[1]) < far(&w[0])));
    }

    #[test]
    fn a_broken_line_has_gaps_of_all_lengths() {
        let line = vec![Vec2::new(0.0, 0.0), Vec2::new(900.0, 0.0)];
        let hand = Hand { on: (10.0, 40.0), off: (3.0, 9.0), gaps: 0.7 };
        let mut out = [PathOps::new(), PathOps::new()];
        broken(&mut out, &line, &hand, 1.0, &mut Dice::new(4, &[]));
        let drawn = long(&out[0]) + long(&out[1]);
        assert!(drawn < 890.0 && drawn > 600.0, "{drawn}");
        assert!(long(&out[0]) > 50.0 && long(&out[1]) > 50.0);
    }

    #[test]
    fn only_a_shore_has_lines_along_it() {
        use crate::painter::test_util::MockPainter;
        let (wash, steps) = (Some(WAVE), [(30.0, 0.2), (14.0, 0.4)]);
        let mut p = MockPainter::default();
        shallows(&mut p, &[], wash, &steps, 1.0, 3);
        assert!(p.calls.is_empty());
        let shore = vec![Vec2::new(0., 0.), Vec2::new(300., 0.)];
        shallows(&mut p, &[shore], wash, &steps, 1.0, 3);
        assert_eq!(p.calls.len(), 2 + 2 * steps.len());
    }

    #[test]
    fn a_line_beside_a_shore_keeps_its_distance() {
        // A narrow inlet: nothing fits in it.
        let shore: Line = [(0., 0.), (100., 0.), (100., 80.), (108., 80.), (108., 0.), (200., 0.)]
            .iter()
            .map(|p| Vec2::new(p.0, p.1))
            .collect();
        let shore = even(&shore, 1.0);
        let near = Near::new(shore.iter().copied(), 10.0);
        let lines = beside(&[shore], 10.0, 3);
        assert!(!lines.is_empty());
        for p in lines.iter().flatten() {
            assert!(!near.within(*p, 8.0), "{p:?}");
        }
    }
}
