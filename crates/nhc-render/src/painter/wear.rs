//! What time and use leave on a floor: moss, blood, ash, a trail of
//! footprints. Each is a few patches that spread over several squares,
//! washed and then marked with a pen; what gathers against the walls is
//! looked for there.

use std::collections::HashSet;
use std::f32::consts::{PI, TAU};

use super::ground::{round, Dice};
use super::{Color, FillRule, Paint, Painter, PathOps, Vec2};

const CELL: f32 = 32.0;

type Square = (i32, i32);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Wear {
    Moss,
    Blood,
    Ash,
    Puddles,
    Frost,
    Mold,
    Leaves,
    Snow,
    Sand,
    Pollen,
    Stains,
    Inscriptions,
    Footprints,
}

impl Wear {
    /// Squares of floor for each patch, and whether it gathers by walls.
    fn habit(self) -> (f32, bool) {
        match self {
            Wear::Moss => (11.0, true),
            Wear::Blood => (26.0, false),
            Wear::Ash => (15.0, false),
            Wear::Puddles => (18.0, false),
            Wear::Frost => (10.0, true),
            Wear::Mold => (14.0, true),
            Wear::Leaves => (10.0, true),
            Wear::Snow => (8.0, true),
            Wear::Sand => (9.0, true),
            Wear::Pollen => (12.0, false),
            Wear::Stains => (18.0, false),
            Wear::Inscriptions => (40.0, false),
            Wear::Footprints => (45.0, true),
        }
    }
}

const fn ink(r: u8, g: u8, b: u8, a: f32) -> Color {
    Color::rgba(r, g, b, a)
}

fn at(c: Vec2, r: f32, turn: f32) -> Vec2 {
    Vec2::new(c.x + r * turn.cos(), c.y + r * turn.sin())
}

/// A closed curve through points: round at each of them.
fn closed(path: &mut PathOps, points: &[Vec2]) {
    let half = |a: Vec2, b: Vec2| Vec2::new((a.x + b.x) / 2.0, (a.y + b.y) / 2.0);
    let n = points.len();
    path.move_to(half(points[n - 1], points[0]));
    for i in 0..n {
        path.quad_to(points[i], half(points[i], points[(i + 1) % n]));
    }
    path.close();
}

/// The edge of something spilt: round, with a few tongues.
fn spill(dice: &mut Dice, c: Vec2, r: f32, flat: f32, uneven: f32) -> Vec<Vec2> {
    let lean = dice.between(0.0, PI);
    (0..13)
        .map(|n| {
            let a = n as f32 / 13.0 * TAU;
            let k = r * dice.between(1.0 - uneven, 1.0 + uneven);
            let (x, y) = (k * a.cos(), k * flat * a.sin());
            Vec2::new(
                c.x + x * lean.cos() - y * lean.sin(),
                c.y + x * lean.sin() + y * lean.cos(),
            )
        })
        .collect()
}

/// The same edge, nearer the middle or farther from it.
fn drawn_in(edge: &[Vec2], c: Vec2, by: f32) -> Vec<Vec2> {
    edge.iter()
        .map(|p| Vec2::new(c.x + (p.x - c.x) * by, c.y + (p.y - c.y) * by))
        .collect()
}

fn dot(path: &mut PathOps, c: Vec2, r: f32) {
    let k = r * 1.3;
    closed(path, &[
        Vec2::new(c.x - k, c.y),
        Vec2::new(c.x, c.y - k),
        Vec2::new(c.x + k, c.y),
        Vec2::new(c.x, c.y + k),
    ]);
}

/// A point about a middle, more often near it.
fn about(dice: &mut Dice, c: Vec2, r: f32) -> Vec2 {
    let far = r * dice.unit().powf(0.7);
    at(c, far, dice.between(0.0, TAU))
}

/// All the marks of a kind are in few paths, one for each tone.
struct Brush<'a> {
    painter: &'a mut dyn Painter,
    dice: Dice,
}

impl Brush<'_> {
    fn fill(&mut self, path: &PathOps, tone: Color) {
        if !path.is_empty() {
            self.painter.fill_path(path, &Paint::solid(tone), FillRule::Winding);
        }
    }

    fn stroke(&mut self, path: &PathOps, tone: Color, wide: f32) {
        if !path.is_empty() {
            self.painter.stroke_path(path, &Paint::solid(tone), &round(wide));
        }
    }

    /// A wash with the darker edge that it leaves when it dries.
    fn wash(&mut self, edge: &[Vec2], c: Vec2, tone: Color, rim: Option<Color>) {
        let mut path = PathOps::new();
        closed(&mut path, edge);
        self.fill(&path, tone);
        let mut inner = PathOps::new();
        closed(&mut inner, &drawn_in(edge, c, 0.62));
        self.fill(&inner, tone);
        if let Some(rim) = rim {
            self.stroke(&path, rim, 0.9);
        }
    }

    fn dots(&mut self, c: Vec2, within: f32, many: usize, r: (f32, f32), tone: Color) {
        let mut path = PathOps::new();
        for _ in 0..many {
            let p = about(&mut self.dice, c, within);
            dot(&mut path, p, self.dice.between(r.0, r.1));
        }
        self.fill(&path, tone);
    }

    fn moss(&mut self, c: Vec2) {
        let r = self.dice.between(13.0, 24.0);
        let flat = self.dice.between(0.55, 0.95);
        let edge = spill(&mut self.dice, c, r, flat, 0.32);
        self.wash(&edge, c, ink(0x6f, 0x9a, 0x55, 0.34), None);
        // Cushions, each a small bow over its shade.
        let (mut shade, mut bows) = (PathOps::new(), PathOps::new());
        for _ in 0..(r * 0.6) as usize {
            let p = about(&mut self.dice, c, r * 0.85);
            let k = self.dice.between(1.5, 3.2);
            dot(&mut shade, p, k);
            bows.move_to(Vec2::new(p.x - k, p.y + 0.3 * k));
            bows.quad_to(Vec2::new(p.x, p.y - 1.9 * k), Vec2::new(p.x + k, p.y + 0.3 * k));
        }
        self.fill(&shade, ink(0x5b, 0x86, 0x45, 0.55));
        self.stroke(&bows, ink(0x35, 0x55, 0x2a, 0.75), 0.8);
    }

    fn blood(&mut self, c: Vec2) {
        const RED: Color = ink(0x9c, 0x2b, 0x26, 0.62);
        const DRY: Color = ink(0x6d, 0x18, 0x18, 0.75);
        let r = self.dice.between(6.0, 11.0);
        let edge = spill(&mut self.dice, c, r, 0.8, 0.34);
        self.wash(&edge, c, RED, Some(DRY));
        // It was thrown one way: the farther, the smaller the drops.
        let way = self.dice.between(0.0, TAU);
        let mut drops = PathOps::new();
        for _ in 0..12 {
            let far = self.dice.unit();
            let a = way + self.dice.between(-0.45, 0.45);
            let p = at(c, r * (1.1 + 2.6 * far), a);
            let k = self.dice.between(0.8, 2.2) * (1.15 - 0.7 * far);
            // Each a tear that points back.
            let tail = at(p, k * 2.6, a + PI);
            let (left, right) = (at(p, k, a - 1.8), at(p, k, a + 1.8));
            drops.move_to(tail);
            drops.quad_to(left, at(p, k, a));
            drops.quad_to(right, tail);
            drops.close();
        }
        self.fill(&drops, ink(0x8a, 0x20, 0x1e, 0.8));
        // Someone was dragged away.
        if self.dice.unit() < 0.35 {
            let mut drag = PathOps::new();
            for by in [-3.2, -0.6, 2.4] {
                let long = self.dice.between(26.0, 54.0);
                let side = at(c, by, way + PI / 2.0);
                let end = at(side, long, way + PI);
                let bend = at(at(side, long / 2.0, way + PI), 5.0, way + PI / 2.0);
                drag.move_to(side);
                drag.quad_to(bend, end);
            }
            self.stroke(&drag, ink(0x9c, 0x2b, 0x26, 0.38), 2.4);
        }
    }

    fn ash(&mut self, c: Vec2) {
        let r = self.dice.between(13.0, 23.0);
        for (by, tone) in [(1.0, 0.16), (0.7, 0.2)] {
            let p = about(&mut self.dice, c, r * 0.2);
            let edge = spill(&mut self.dice, p, r * by, 0.7, 0.3);
            self.wash(&edge, p, ink(0x70, 0x6c, 0x6a, tone), None);
        }
        self.dots(c, r * 1.25, 22, (0.4, 1.0), ink(0x4a, 0x46, 0x45, 0.6));
        self.dots(c, r * 0.8, 9, (0.6, 1.3), ink(0xf4, 0xf0, 0xea, 0.8));
        // What did not burn all the way.
        let mut coals = PathOps::new();
        for _ in 0..5 {
            let p = about(&mut self.dice, c, r * 0.6);
            let k = self.dice.between(1.4, 2.6);
            let turn = self.dice.between(0.0, TAU);
            for n in 0..4 {
                let q = at(p, k * [1.0, 0.7, 1.1, 0.6][n], turn + n as f32 * PI / 2.0);
                if n == 0 { coals.move_to(q) } else { coals.line_to(q) };
            }
            coals.close();
        }
        self.fill(&coals, ink(0x33, 0x2f, 0x2e, 0.75));
    }

    fn puddle(&mut self, c: Vec2) {
        let r = self.dice.between(9.0, 19.0);
        let flat = self.dice.between(0.5, 0.8);
        let edge = spill(&mut self.dice, c, r, flat, 0.2);
        self.wash(&edge, c, ink(0x7f, 0xb1, 0xc6, 0.42), Some(ink(0x4f, 0x7f, 0x95, 0.75)));
        // A glint, and the ring of a drop.
        let mut lines = PathOps::new();
        for (n, y) in [(0, -0.22), (1, 0.0)] {
            let long = r * [0.55, 0.3][n];
            let from = Vec2::new(c.x - r * 0.35, c.y + r * y * flat);
            lines.move_to(from);
            lines.quad_to(
                Vec2::new(from.x + long / 2.0, from.y - 1.4),
                Vec2::new(from.x + long, from.y),
            );
        }
        self.stroke(&lines, ink(0xff, 0xff, 0xff, 0.8), 1.1);
        if self.dice.unit() < 0.5 {
            let p = Vec2::new(c.x + r * 0.2, c.y + r * 0.2 * flat);
            let mut ring = PathOps::new();
            dot(&mut ring, p, r * 0.16);
            self.stroke(&ring, ink(0x4f, 0x7f, 0x95, 0.6), 0.7);
        }
    }

    fn frost(&mut self, c: Vec2) {
        let r = self.dice.between(13.0, 22.0);
        let edge = spill(&mut self.dice, c, r, 0.8, 0.35);
        self.wash(&edge, c, ink(0xc9, 0xe2, 0xf0, 0.42), None);
        // Ferns of ice, each from a point outwards.
        let (mut ribs, mut barbs) = (PathOps::new(), PathOps::new());
        for _ in 0..3 {
            let from = about(&mut self.dice, c, r * 0.7);
            let start = self.dice.between(0.0, TAU);
            for n in 0..self.dice.between(3.0, 6.0) as i32 {
                let a = start + n as f32 * TAU / 6.0;
                let long = self.dice.between(5.0, 10.0);
                ribs.move_to(from);
                ribs.line_to(at(from, long, a));
                for t in [0.45, 0.7] {
                    let q = at(from, long * t, a);
                    for side in [-0.9, 0.9] {
                        barbs.move_to(q);
                        barbs.line_to(at(q, long * 0.42 * (1.2 - t), a + side));
                    }
                }
            }
        }
        for (path, wide) in [(&ribs, 0.9), (&barbs, 0.6)] {
            self.stroke(path, ink(0x6b, 0x9d, 0xb8, 0.8), wide);
        }
    }

    fn mold(&mut self, c: Vec2) {
        // Colonies side by side: paler outside, dark within.
        for _ in 0..self.dice.between(3.0, 6.5) as i32 {
            let p = about(&mut self.dice, c, 15.0);
            let r = self.dice.between(3.0, 7.5);
            let edge = spill(&mut self.dice, p, r, 0.9, 0.16);
            self.wash(&edge, p, ink(0x8f, 0xa0, 0x7c, 0.45), Some(ink(0x5a, 0x6b, 0x4a, 0.7)));
            self.dots(p, r * 0.55, 6, (0.4, 0.9), ink(0x36, 0x44, 0x2c, 0.8));
        }
        self.dots(c, 24.0, 12, (0.4, 1.0), ink(0x5a, 0x6b, 0x4a, 0.7));
    }

    fn leaves(&mut self, c: Vec2) {
        const TONES: [Color; 4] = [
            ink(0xc0, 0x7a, 0x3a, 0.9), ink(0xd2, 0xa0, 0x45, 0.9),
            ink(0xa8, 0x55, 0x38, 0.9), ink(0x8b, 0x97, 0x4d, 0.9),
        ];
        let mut blades: [PathOps; 4] = Default::default();
        let mut veins = PathOps::new();
        for _ in 0..self.dice.between(5.0, 10.0) as i32 {
            let p = about(&mut self.dice, c, 24.0);
            let a = self.dice.between(0.0, TAU);
            let (long, wide) = (self.dice.between(3.2, 5.0), self.dice.between(2.0, 3.0));
            let (tip, end) = (at(p, long, a), at(p, long, a + PI));
            let path = &mut blades[(self.dice.unit() * 4.0) as usize % 4];
            path.move_to(end);
            path.quad_to(at(p, wide * 1.7, a + PI / 2.0), tip);
            path.quad_to(at(p, wide * 1.7, a - PI / 2.0), end);
            path.close();
            veins.move_to(at(end, 1.8, a + PI));
            veins.line_to(at(p, long * 0.6, a));
        }
        for (path, tone) in blades.iter().zip(TONES) {
            self.fill(path, tone);
            self.stroke(path, ink(0x5a, 0x3a, 0x22, 0.8), 0.6);
        }
        self.stroke(&veins, ink(0x5a, 0x3a, 0x22, 0.8), 0.6);
    }

    /// What the wind heaps up: a wash over its shade.
    fn drift(&mut self, c: Vec2, r: f32, body: Color, shade: Color) -> Vec<Vec2> {
        let flat = self.dice.between(0.5, 0.75);
        let edge = spill(&mut self.dice, c, r, flat, 0.2);
        let below: Vec<Vec2> =
            edge.iter().map(|p| Vec2::new(p.x + 1.4, p.y + 2.0)).collect();
        let mut path = PathOps::new();
        closed(&mut path, &below);
        self.fill(&path, shade);
        self.wash(&edge, c, body, None);
        edge
    }

    fn snow(&mut self, c: Vec2) {
        let r = self.dice.between(13.0, 24.0);
        let edge = self.drift(c, r, ink(0xfb, 0xfd, 0xff, 0.8), ink(0x8f, 0xae, 0xc4, 0.55));
        let mut line = PathOps::new();
        let inner = drawn_in(&edge, c, 0.7);
        let from = (self.dice.unit() * 13.0) as usize;
        for n in 0..5 {
            let p = inner[(from + n) % inner.len()];
            if n == 0 { line.move_to(p) } else { line.line_to(p) };
        }
        self.stroke(&line, ink(0x8f, 0xae, 0xc4, 0.7), 0.8);
        self.dots(c, r * 1.5, 14, (0.5, 1.2), ink(0xa9, 0xc4, 0xd6, 0.8));
    }

    fn sand(&mut self, c: Vec2) {
        let r = self.dice.between(14.0, 25.0);
        self.drift(c, r, ink(0xe2, 0xc9, 0x8e, 0.6), ink(0xa8, 0x88, 0x52, 0.4));
        let mut lines = PathOps::new();
        for y in [-0.3, -0.05, 0.2] {
            let long = r * self.dice.between(0.6, 1.0);
            let from = Vec2::new(c.x - long / 2.0 + self.dice.between(-3.0, 3.0), c.y + r * y);
            lines.move_to(from);
            lines.cubic_to(
                Vec2::new(from.x + long * 0.35, from.y - 3.0),
                Vec2::new(from.x + long * 0.65, from.y + 3.0),
                Vec2::new(from.x + long, from.y),
            );
        }
        self.stroke(&lines, ink(0xa8, 0x88, 0x52, 0.75), 0.7);
        self.dots(c, r * 1.5, 26, (0.4, 0.8), ink(0x9a, 0x7a, 0x46, 0.75));
    }

    fn pollen(&mut self, c: Vec2) {
        let r = self.dice.between(12.0, 20.0);
        let edge = spill(&mut self.dice, c, r, 0.7, 0.35);
        self.wash(&edge, c, ink(0xec, 0xd2, 0x58, 0.26), None);
        self.dots(c, r * 1.2, 26, (0.5, 1.1), ink(0xd0, 0xa8, 0x28, 0.85));
        // A few seeds with their down.
        let mut down = PathOps::new();
        for _ in 0..3 {
            let p = about(&mut self.dice, c, r);
            let a = self.dice.between(0.0, TAU);
            let head = at(p, 4.0, a);
            down.move_to(p);
            down.line_to(head);
            for by in [-0.8, -0.27, 0.27, 0.8] {
                down.move_to(head);
                down.line_to(at(head, 2.4, a + by));
            }
        }
        self.stroke(&down, ink(0x9a, 0x7d, 0x2a, 0.8), 0.55);
    }

    fn stain(&mut self, c: Vec2) {
        const BROWN: Color = ink(0x7a, 0x5b, 0x43, 0.26);
        const EDGE: Color = ink(0x5c, 0x40, 0x2e, 0.6);
        let r = self.dice.between(8.0, 16.0);
        let edge = spill(&mut self.dice, c, r, 0.85, 0.16);
        self.wash(&edge, c, BROWN, Some(EDGE));
        // It dried little by little, or a cask stood in it.
        if self.dice.unit() < 0.5 {
            let mut ring = PathOps::new();
            closed(&mut ring, &drawn_in(&edge, c, 0.78));
            self.stroke(&ring, EDGE.with_alpha(0.35), 0.7);
        } else {
            let p = about(&mut self.dice, c, r);
            let mut ring = PathOps::new();
            dot(&mut ring, p, 6.0);
            self.stroke(&ring, EDGE.with_alpha(0.45), 1.7);
        }
        self.dots(c, r * 1.8, 5, (0.7, 1.8), ink(0x6b, 0x4b, 0x36, 0.5));
    }

    /// A line of signs, or the days that someone counted.
    fn inscription(&mut self, c: Vec2) {
        let lean = self.dice.between(-0.3, 0.3);
        let on = |x: f32, y: f32| {
            Vec2::new(
                c.x + x * lean.cos() - y * lean.sin(),
                c.y + x * lean.sin() + y * lean.cos(),
            )
        };
        let mut cuts = PathOps::new();
        let mut cut = |a: Vec2, b: Vec2| {
            cuts.move_to(a);
            cuts.line_to(b);
        };
        if self.dice.unit() < 0.4 {
            for group in 0..self.dice.between(2.0, 4.0) as i32 {
                let x = -20.0 + 17.0 * group as f32;
                for n in 0..4 {
                    let (x, tilt) = (x + 3.0 * n as f32, self.dice.between(-0.7, 0.7));
                    cut(on(x + tilt, -5.0), on(x - tilt, 5.0));
                }
                cut(on(x - 2.0, 3.4), on(x + 11.0, -3.4));
            }
        } else {
            let many = self.dice.between(4.0, 8.0) as i32;
            for n in 0..many {
                let x = 8.5 * (n as f32 - (many - 1) as f32 / 2.0);
                cut(on(x, -5.5), on(x, 5.5));
                // Twigs on the stave, no two signs alike for long.
                for y in [-5.5, -1.0, 2.5] {
                    let pick = self.dice.unit();
                    if pick < 0.6 {
                        let side = if pick < 0.3 { -3.4 } else { 3.4 };
                        cut(on(x, y), on(x + side, y + 2.8));
                    }
                }
            }
        }
        // The lit edge of each cut, then the cut.
        let mut lit = PathOps::new();
        for op in &cuts.ops {
            match *op {
                super::PathOp::MoveTo(p) => lit.move_to(Vec2::new(p.x + 0.9, p.y + 0.9)),
                super::PathOp::LineTo(p) => lit.line_to(Vec2::new(p.x + 0.9, p.y + 0.9)),
                _ => &mut lit,
            };
        }
        self.stroke(&lit, ink(0xff, 0xff, 0xff, 0.7), 1.2);
        self.stroke(&cuts, ink(0x3a, 0x33, 0x2e, 0.85), 1.2);
    }

    /// Someone walked through, left foot and right foot, as far as the
    /// floor goes.
    fn footprints(&mut self, squares: &HashSet<Square>, from: Vec2) {
        // In from the wall, more or less across the middle.
        let (mut x, mut y) = (0.0, 0.0);
        for s in squares {
            x += s.0 as f32 + 0.5;
            y += s.1 as f32 + 0.5;
        }
        let k = CELL / squares.len() as f32;
        let mut way = (y * k - from.y).atan2(x * k - from.x) + self.dice.between(-0.5, 0.5);
        let turn = self.dice.between(-0.06, 0.06);
        let mut p = from;
        let mut soles = PathOps::new();
        for n in 0..self.dice.between(14.0, 34.0) as i32 {
            if !squares.contains(&square(p)) {
                break;
            }
            let side = if n % 2 == 0 { -3.6 } else { 3.6 };
            let foot = at(p, side, way + PI / 2.0);
            let toes = way + 0.02 * side;
            // The sole, wide at the toes; the heel apart from it.
            closed(&mut soles, &[
                at(foot, 1.3, toes + PI),
                at(at(foot, 1.6, toes), 2.3, toes - PI / 2.0),
                at(at(foot, 4.6, toes), 2.1, toes - PI / 2.0),
                at(foot, 7.2, toes),
                at(at(foot, 4.6, toes), 2.1, toes + PI / 2.0),
                at(at(foot, 1.6, toes), 2.3, toes + PI / 2.0),
            ]);
            dot(&mut soles, at(foot, 3.6, toes + PI), 1.7);
            p = at(p, 12.5, way);
            way += turn + self.dice.between(-0.05, 0.05);
        }
        self.fill(&soles, ink(0x5e, 0x44, 0x31, 0.62));
    }
}

fn square(p: Vec2) -> Square {
    ((p.x / CELL).floor() as i32, (p.y / CELL).floor() as i32)
}

/// Squares for the patches: as many as the floor is large, and one at
/// least, or what a room is said to have would not be there to see.
fn spots(wear: Wear, squares: &[Square], share: f32, dice: &mut Dice) -> Vec<Vec2> {
    let (apart, by_walls) = wear.habit();
    let floor: HashSet<Square> = squares.iter().copied().collect();
    let edge = |&(x, y): &Square| {
        [(1, 0), (-1, 0), (0, 1), (0, -1)]
            .iter()
            .any(|(i, j)| !floor.contains(&(x + i, y + j)))
    };
    let mut bag: Vec<(f32, Square)> = squares
        .iter()
        .map(|s| {
            let late = if by_walls && !edge(s) { 0.65 } else { 0.0 };
            (dice.unit() + late, *s)
        })
        .collect();
    bag.sort_by(|a, b| a.0.total_cmp(&b.0));
    let many = (squares.len() as f32 / apart * share).round().max(1.0) as usize;
    let mut out: Vec<Vec2> = Vec::new();
    for (_, (x, y)) in bag {
        if out.len() == many {
            break;
        }
        let p = Vec2::new(
            (x as f32 + dice.between(0.3, 0.7)) * CELL,
            (y as f32 + dice.between(0.3, 0.7)) * CELL,
        );
        if out.iter().all(|q| (q.x - p.x).hypot(q.y - p.y) > CELL * 1.2) {
            out.push(p);
        }
    }
    out
}

/// Draw one kind of wear on a floor. `share` is how much of it: 1 is the
/// usual.
pub fn paint(wear: Wear, painter: &mut dyn Painter, squares: &[Square], share: f32, seed: u64) {
    if squares.is_empty() {
        return;
    }
    let mut dice = Dice::new(seed, &[97, wear as i32]);
    let spots = spots(wear, squares, share, &mut dice);
    let floor: HashSet<Square> = squares.iter().copied().collect();
    let mut brush = Brush { painter, dice };
    for c in spots {
        match wear {
            Wear::Moss => brush.moss(c),
            Wear::Blood => brush.blood(c),
            Wear::Ash => brush.ash(c),
            Wear::Puddles => brush.puddle(c),
            Wear::Frost => brush.frost(c),
            Wear::Mold => brush.mold(c),
            Wear::Leaves => brush.leaves(c),
            Wear::Snow => brush.snow(c),
            Wear::Sand => brush.sand(c),
            Wear::Pollen => brush.pollen(c),
            Wear::Stains => brush.stain(c),
            Wear::Inscriptions => brush.inscription(c),
            Wear::Footprints => brush.footprints(&floor, c),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::test_util::MockPainter;

    const ALL: [Wear; 13] = [
        Wear::Moss, Wear::Blood, Wear::Ash, Wear::Puddles, Wear::Frost,
        Wear::Mold, Wear::Leaves, Wear::Snow, Wear::Sand, Wear::Pollen,
        Wear::Stains, Wear::Inscriptions, Wear::Footprints,
    ];

    fn room(w: i32, h: i32) -> Vec<Square> {
        (0..h).flat_map(|y| (0..w).map(move |x| (x, y))).collect()
    }

    #[test]
    fn even_a_closet_has_what_it_is_said_to_have() {
        for wear in ALL {
            for seed in 0..20 {
                let mut painter = MockPainter::default();
                paint(wear, &mut painter, &room(2, 2), 1.0, seed);
                assert!(!painter.calls.is_empty(), "{wear:?} {seed}");
            }
        }
    }

    #[test]
    fn a_larger_floor_has_more() {
        for wear in ALL {
            let many = |n| spots(wear, &room(n, n), 1.0, &mut Dice::new(1, &[])).len();
            assert!(many(16) > many(5), "{wear:?}");
        }
    }

    #[test]
    fn moss_grows_by_the_walls_and_puddles_anywhere() {
        let inner = |wear| {
            (0..40)
                .flat_map(|s| spots(wear, &room(10, 10), 1.0, &mut Dice::new(s, &[])))
                .filter(|p| {
                    let (x, y) = square(*p);
                    (1..9).contains(&x) && (1..9).contains(&y)
                })
                .count() as f32
                / (0..40)
                    .map(|s| spots(wear, &room(10, 10), 1.0, &mut Dice::new(s, &[])).len())
                    .sum::<usize>() as f32
        };
        assert!(inner(Wear::Moss) < 0.3, "{}", inner(Wear::Moss));
        assert!(inner(Wear::Puddles) > 0.45, "{}", inner(Wear::Puddles));
    }

    #[test]
    fn a_trail_crosses_the_room() {
        // Three steps to a square, or nearly: a couple is no trail.
        let long = (0..30)
            .filter(|&seed| {
                let mut painter = MockPainter::default();
                paint(Wear::Footprints, &mut painter, &room(8, 6), 1.0, seed);
                painter.calls.iter().any(|c| match c {
                    crate::painter::test_util::PainterCall::FillPath(path, ..) => {
                        // sole and heel: 8 and 6 pieces
                        path.ops.len() >= 10 * 14
                    }
                    _ => false,
                })
            })
            .count();
        assert!(long > 20, "{long} of 30");
    }

    #[test]
    fn no_floor_no_wear() {
        let mut painter = MockPainter::default();
        paint(Wear::Moss, &mut painter, &[], 1.0, 1);
        assert!(painter.calls.is_empty());
    }
}
