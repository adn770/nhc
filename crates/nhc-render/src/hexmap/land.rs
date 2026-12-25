//! The lands: the wash each is coloured with, and the signs in ink that
//! stand on it. A sign is drawn about its foot, for hexes of 40 units
//! from the centre to a corner, and made `k` times as large.

use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOps, Stroke, Vec2,
};
use crate::rng::SplitMix64;

pub const INK: Color = Color::rgb(0x2e, 0x26, 0x20);
pub const FAINT: Color = Color::rgb(0x7a, 0x6d, 0x5e);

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

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Sign {
    Mountain,
    Hill,
    Tree,
    Fir,
    Reeds,
    Pool,
    Ripple,
    Wave,
    Tuft,
    Dots,
    Scrub,
    Dune,
    Drift,
    IcePeak,
    DeadTree,
    Crack,
}

use Sign::*;

pub struct Land {
    pub id: &'static str,
    pub wash: Color,
    /// What the signs are filled with.
    pub tint: Color,
    /// The signs, and how many of each a hex has.
    pub signs: &'static [(Sign, usize)],
    /// How far apart they stand.
    pub apart: f32,
}

const fn land(
    id: &'static str,
    wash: (u8, u8, u8),
    tint: (u8, u8, u8),
    signs: &'static [(Sign, usize)],
    apart: f32,
) -> Land {
    Land {
        id,
        wash: Color::rgb(wash.0, wash.1, wash.2),
        tint: Color::rgb(tint.0, tint.1, tint.2),
        signs,
        apart,
    }
}

/// The lands, by their ids in `nhc/hexcrawl/model.py`.
pub const LANDS: &[Land] = &[
    land("greenlands", (0xd3, 0xdc, 0xa8), (0xa8, 0xc0, 0x7a),
         &[(Tuft, 5), (Tree, 1)], 15.0),
    land("drylands", (0xe4, 0xcf, 0xa4), (0xb9, 0xb0, 0x7c),
         &[(Scrub, 3), (Dots, 3)], 15.0),
    land("sandlands", (0xf3, 0xe1, 0xab), (0xf8, 0xec, 0xc6),
         &[(Dune, 3), (Dots, 3)], 16.0),
    land("icelands", (0xe2, 0xed, 0xf1), (0xf9, 0xfc, 0xfd),
         &[(Drift, 3), (IcePeak, 2)], 17.0),
    land("deadlands", (0xbd, 0xb1, 0xa8), (0xa3, 0x97, 0x8d),
         &[(DeadTree, 3), (Crack, 3)], 15.0),
    land("forest", (0xb4, 0xc8, 0x90), (0x86, 0xa8, 0x66),
         &[(Tree, 16)], 9.5),
    land("mountain", (0xcf, 0xc5, 0xb8), (0xec, 0xe5, 0xda),
         &[(Mountain, 6)], 17.0),
    land("hills", (0xcf, 0xcd, 0x8e), (0xe0, 0xdd, 0xa8),
         &[(Hill, 5), (Tree, 1)], 15.0),
    land("marsh", (0xbd, 0xd3, 0xb8), (0x9f, 0xc6, 0xcd),
         &[(Reeds, 4), (Ripple, 4)], 14.0),
    land("swamp", (0xa5, 0xb5, 0x90), (0x7f, 0xa0, 0x98),
         &[(Reeds, 3), (Pool, 2), (DeadTree, 2)], 14.0),
    land("water", (0xa8, 0xcb, 0xd9), (0xa8, 0xcb, 0xd9),
         &[(Wave, 4)], 18.0),
];

/// A land by its id; one nobody knows is green.
pub fn by_id(id: &str) -> &'static Land {
    LANDS.iter().find(|l| l.id == id).unwrap_or(&LANDS[0])
}

pub fn stroke(width: f32) -> Stroke {
    Stroke { width, line_cap: LineCap::Round, line_join: LineJoin::Round }
}

/// Draws about a point, `k` times as large.
pub struct Pen<'a> {
    pub to: &'a mut dyn Painter,
    pub x: f32,
    pub y: f32,
    pub k: f32,
}

impl Pen<'_> {
    fn at(&self, p: (f32, f32)) -> Vec2 {
        Vec2::new(self.x + p.0 * self.k, self.y + p.1 * self.k)
    }

    fn lines(&self, points: &[(f32, f32)]) -> PathOps {
        let mut path = PathOps::with_capacity(points.len());
        path.move_to(self.at(points[0]));
        for &p in &points[1..] {
            path.line_to(self.at(p));
        }
        path
    }

    fn fill(&mut self, path: &PathOps, color: Color) {
        self.to.fill_path(path, &Paint::solid(color), FillRule::Winding);
    }

    fn ink(&mut self, path: &PathOps, width: f32, color: Color) {
        self.to
            .stroke_path(path, &Paint::solid(color), &stroke(width * self.k));
    }

    fn oval(&self, x: f32, y: f32, rx: f32, ry: f32) -> PathOps {
        const C: f32 = 0.5523;
        let mut p = PathOps::with_capacity(6);
        p.move_to(self.at((x - rx, y)));
        for (sx, sy, down) in
            [(-1., -1., true), (1., -1., false), (1., 1., true), (-1., 1., false)]
        {
            let (a, b, c) = if down {
                ((x + sx * rx, y + sy * ry * C), (x + sx * rx * C, y + sy * ry),
                 (x, y + sy * ry))
            } else {
                ((x + sx * rx * C, y + sy * ry), (x + sx * rx, y + sy * ry * C),
                 (x + sx * rx, y))
            };
            p.cubic_to(self.at(a), self.at(b), self.at(c));
        }
        p.close();
        p
    }

    /// Draw a sign with its foot at the point.
    pub fn sign(&mut self, sign: Sign, tint: Color, dice: &mut Dice) {
        match sign {
            Mountain => self.peak(tint, dice, 1.0),
            IcePeak => self.peak(tint, dice, 0.72),
            Hill => {
                let w = dice.between(7.5, 10.5);
                let mut p = PathOps::new();
                p.move_to(self.at((-w, 0.)));
                p.quad_to(self.at((0., -w * 1.5)), self.at((w, 0.)));
                self.fill(&p, tint);
                self.ink(&p, 0.9, INK);
                let shade =
                    self.lines(&[(w * 0.35, -w * 0.45), (w * 0.35 + 2., 3.4 - w * 0.45)]);
                self.ink(&shade, 0.6, FAINT);
            }
            Drift => {
                let w = dice.between(7., 10.);
                let mut p = PathOps::new();
                p.move_to(self.at((-w, 0.)));
                p.quad_to(self.at((-w * 0.2, -w * 0.9)), self.at((w, 0.)));
                self.fill(&p, tint);
                self.ink(&p, 0.7, FAINT);
            }
            Dune => {
                let w = dice.between(8., 11.);
                let mut p = PathOps::new();
                p.move_to(self.at((-w, 0.)));
                p.quad_to(self.at((-w * 0.2, -w * 0.3)), self.at((w * 0.2, -w * 0.55)));
                p.quad_to(self.at((w * 0.3, -w * 0.2)), self.at((w, 0.)));
                self.fill(&p, tint);
                self.ink(&p, 0.75, INK);
            }
            Tree => {
                let s = dice.between(3.6, 4.8);
                let trunk = self.lines(&[(0., 0.), (0., -s * 0.9)]);
                self.ink(&trunk, 0.8, INK);
                // A crown in three lobes, flat below.
                let mut p = PathOps::new();
                p.move_to(self.at((-s, -s * 0.8)));
                p.cubic_to(self.at((-s * 1.5, -s * 1.5)), self.at((-s * 0.9, -s * 2.)),
                           self.at((-s * 0.5, -s * 1.9)));
                p.cubic_to(self.at((-s * 0.3, -s * 2.6)), self.at((s * 0.5, -s * 2.5)),
                           self.at((s * 0.5, -s * 1.9)));
                p.cubic_to(self.at((s, -s * 2.)), self.at((s * 1.5, -s * 1.4)),
                           self.at((s, -s * 0.8)));
                p.close();
                self.fill(&p, tint);
                self.ink(&p, 0.8, INK);
            }
            Fir => {
                let s = dice.between(3.4, 4.4);
                let trunk = self.lines(&[(0., 0.), (0., -s * 0.6)]);
                self.ink(&trunk, 0.8, INK);
                let mut p = self.lines(&[
                    (-s, -s * 0.6), (-s * 0.4, -s * 1.5), (-s * 0.7, -s * 1.5),
                    (0., -s * 2.8), (s * 0.7, -s * 1.5), (s * 0.4, -s * 1.5),
                    (s, -s * 0.6),
                ]);
                p.close();
                self.fill(&p, tint);
                self.ink(&p, 0.8, INK);
            }
            Reeds => {
                let mut p = self.lines(&[(-5., 0.), (5., 0.)]);
                for (a, b, h) in [(-2., -4., 5.), (0., 0.3, 6.8), (2., 4., 5.2)] {
                    p.move_to(self.at((a, 0.)));
                    p.line_to(self.at((b, -h - dice.unit())));
                }
                self.ink(&p, 0.7, INK);
            }
            Pool => {
                let rx = dice.between(5., 7.5);
                let p = self.oval(0., -2., rx, 2.4);
                self.fill(&p, tint);
                self.ink(&p, 0.6, INK);
            }
            Ripple => {
                let w = dice.between(3., 5.5);
                let p = self.lines(&[(-w, 0.), (w, 0.)]);
                self.ink(&p, 1.6, tint);
                let p = self.lines(&[(1. - w, 1.8), (w * 0.6, 1.8)]);
                self.ink(&p, 0.5, FAINT);
            }
            Wave => {
                let mut p = PathOps::new();
                p.move_to(self.at((-7., 0.)));
                p.quad_to(self.at((-3.5, -3.)), self.at((0., 0.)));
                p.quad_to(self.at((3.5, 3.)), self.at((7., 0.)));
                self.ink(&p, 0.7, Color::rgb(0x4f, 0x7f, 0x95));
            }
            Tuft => {
                let mut p = PathOps::new();
                for (a, b, h) in [(-2., -3., 3.), (0., 0., 3.8), (2., 3., 3.)] {
                    p.move_to(self.at((a, 0.)));
                    p.line_to(self.at((b, -h)));
                }
                self.ink(&p, 0.55, Color::rgb(0x6c, 0x7f, 0x45));
            }
            Dots => {
                for _ in 0..4 {
                    let (x, y) = (dice.between(-5., 5.), dice.between(-4., 4.));
                    let p = self.oval(x, y, 0.65, 0.65);
                    self.fill(&p, FAINT);
                }
            }
            Scrub => {
                let w = dice.between(2.6, 3.8);
                let mut p = PathOps::new();
                p.move_to(self.at((-w, 0.)));
                p.cubic_to(self.at((-w * 1.2, -w * 1.7)), self.at((w * 1.2, -w * 1.7)),
                           self.at((w, 0.)));
                p.close();
                self.fill(&p, tint);
                self.ink(&p, 0.7, INK);
            }
            DeadTree => {
                let lean = dice.between(-1.2, 1.2);
                let mut p = self.lines(&[(0., 0.), (lean, -9.5)]);
                p.move_to(self.at((lean * 0.5, -4.5)));
                p.line_to(self.at((lean * 0.5 - 3.4, -8.5)));
                p.move_to(self.at((lean * 0.4, -3.4)));
                p.line_to(self.at((lean * 0.4 + 3.2, -7.)));
                self.ink(&p, 0.85, INK);
            }
            Crack => {
                let s = if dice.unit() < 0.5 { -1. } else { 1. };
                let mut p = self.lines(&[
                    (-7. * s, 3.), (-4.5 * s, 0.5), (-2. * s, 1.6), (0.5 * s, -2.),
                    (3. * s, -1.2), (6. * s, -4.5),
                ]);
                p.move_to(self.at((0.5 * s, -2.)));
                p.line_to(self.at((-0.8 * s, -4.5)));
                p.move_to(self.at((3. * s, -1.2)));
                p.line_to(self.at((4.5 * s, 1.8)));
                self.ink(&p, 0.6, FAINT);
            }
        }
    }

    fn peak(&mut self, tint: Color, dice: &mut Dice, large: f32) {
        let (w, h) =
            (dice.between(8., 11.5) * large, dice.between(14., 20.) * large);
        let ridge = [
            (-w, 0.), (-w * 0.3, -h * 0.72), (0., -h), (w * 0.45, -h * 0.5),
            (w, 0.),
        ];
        let body = self.lines(&ridge);
        self.fill(&body, tint);
        // The side the sun does not reach.
        let mut dark = self.lines(&[
            (0., -h), (w * 0.45, -h * 0.5), (w, 0.), (w * 0.25, 0.),
            (w * 0.12, -h * 0.4),
        ]);
        dark.close();
        self.fill(&dark, INK.with_alpha(0.13));
        self.ink(&body, 1.0, INK);
        let mut hatch = PathOps::new();
        for t in [0.12, 0.32, 0.52, 0.72] {
            let (x, y) = (w * t, -h * (1. - t));
            hatch.move_to(self.at((x, y)));
            hatch.line_to(self.at((x - w * 0.25, y + h * 0.34 * (1. - t) + 2.)));
        }
        self.ink(&hatch, 0.6, FAINT);
    }

    /// A cloud of the fog.
    pub fn cloud(&mut self, dice: &mut Dice, fill: Color, line: Color) {
        let w = dice.between(11., 18.);
        let mut p = PathOps::new();
        p.move_to(self.at((-w, 0.)));
        p.cubic_to(self.at((-w * 1.2, -w * 0.5)), self.at((-w * 0.6, -w * 0.6)),
                   self.at((-w * 0.5, -w * 0.4)));
        p.cubic_to(self.at((-w * 0.4, -w * 0.95)), self.at((w * 0.4, -w * 0.9)),
                   self.at((w * 0.4, -w * 0.4)));
        p.cubic_to(self.at((w * 0.7, -w * 0.6)), self.at((w * 1.2, -w * 0.4)),
                   self.at((w, 0.)));
        self.fill(&p, fill);
        self.ink(&p, 0.8, line);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dice_fall_the_same_for_the_same_seed() {
        let mut a = Dice::new(5, &[1, -2]);
        let mut b = Dice::new(5, &[1, -2]);
        let mut c = Dice::new(5, &[-2, 1]);
        let first = a.unit();
        assert_eq!(first, b.unit());
        assert_ne!(first, c.unit());
        assert!((0..500).all(|_| (0.0..1.0).contains(&a.unit())));
    }

    #[test]
    fn no_two_lands_look_the_same() {
        for (i, a) in LANDS.iter().enumerate() {
            for b in &LANDS[..i] {
                assert_ne!(a.id, b.id);
                let far = a.wash.r.abs_diff(b.wash.r) as u32
                    + a.wash.g.abs_diff(b.wash.g) as u32
                    + a.wash.b.abs_diff(b.wash.b) as u32;
                assert!(
                    far >= 20 && a.signs != b.signs,
                    "{} and {} are alike",
                    a.id,
                    b.id
                );
            }
        }
    }
}
