//! The lands: the wash each is coloured with, and the signs in ink that
//! stand on it. A sign is drawn about its foot, for hexes of 40 units
//! from the centre to a corner, and made `k` times as large.

use crate::painter::water;
use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOps, Stroke, Vec2,
};
pub use crate::painter::ground::Dice;

use super::looks::{self, Look, Part};
use super::marks;

pub const INK: Color = Color::rgb(0x2e, 0x26, 0x20);
pub const FAINT: Color = Color::rgb(0x7a, 0x6d, 0x5e);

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
    Cactus,
    /// Flat-topped rock, of the dry lands.
    Mesa,
    /// A barrow.
    Mound,
}

use Sign::*;

pub struct Land {
    pub id: &'static str,
    pub wash: Color,
    /// What the signs are filled with.
    pub tint: Color,
    /// The signs, and how many of each a hex has; those with 0 are in
    /// one hex of a few.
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
         &[(Tuft, 5), (Tree, 1), (Scrub, 0)], 15.0),
    land("drylands", (0xe4, 0xcf, 0xa4), (0xb9, 0xb0, 0x7c),
         &[(Scrub, 4), (Dots, 2), (Cactus, 0), (Mesa, 0)], 15.0),
    land("sandlands", (0xf3, 0xe1, 0xab), (0xf8, 0xec, 0xc6),
         &[(Dune, 3), (Dots, 2), (Mesa, 0), (Cactus, 0)], 16.0),
    land("icelands", (0xe2, 0xed, 0xf1), (0xf9, 0xfc, 0xfd),
         &[(Drift, 3), (IcePeak, 2), (Fir, 0)], 17.0),
    land("deadlands", (0xbd, 0xb1, 0xa8), (0xa3, 0x97, 0x8d),
         &[(DeadTree, 4), (Crack, 2)], 15.0),
    land("forest", (0xb4, 0xc8, 0x90), (0x86, 0xa8, 0x66),
         &[(Tree, 16)], 9.5),
    land("mountain", (0xcf, 0xc5, 0xb8), (0xec, 0xe5, 0xda),
         &[(Mountain, 6), (Fir, 0)], 17.0),
    land("hills", (0xcf, 0xcd, 0x8e), (0xe0, 0xdd, 0xa8),
         &[(Hill, 5), (Tree, 1), (Scrub, 0)], 15.0),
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

    /// Draw a sign with its foot at the point. `usual`, from 0 to 1, is
    /// the look that is commonest about there.
    pub fn sign(&mut self, sign: Sign, tint: Color, usual: f32, dice: &mut Dice) {
        let looks = looks::of(sign);
        if !looks.is_empty() {
            let pick = if dice.unit() < 0.5 { usual } else { dice.unit() };
            let look = looks[(pick * looks.len() as f32) as usize % looks.len()];
            return self.look(look, sign, tint, dice);
        }
        match sign {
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
                let pick = if dice.unit() < 0.4 { usual } else { dice.unit() };
                let k = dice.between(0.9, 1.3);
                let mut p = PathOps::new();
                for line in water::wave(water::kind(pick), dice) {
                    let line: Vec<Vec2> =
                        line.iter().map(|q| self.at((q.x * k, q.y * k))).collect();
                    water::trace(&mut p, &line);
                }
                self.ink(&p, 0.75, water::WAVE);
            }
            Dots => {
                for _ in 0..4 {
                    let (x, y) = (dice.between(-5., 5.), dice.between(-4., 4.));
                    let p = self.oval(x, y, 0.65, 0.65);
                    self.fill(&p, FAINT);
                }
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
            _ => {}
        }
    }

    fn look(&mut self, look: Look, sign: Sign, tint: Color, dice: &mut Dice) {
        let tall = dice.between(0.84, 1.18);
        let wide = tall * dice.between(0.9, 1.12);
        // What has a side in the shade is not turned round.
        let lit = look.iter().any(|p| matches!(p, Part::Shade(_)));
        let wide = if !lit && dice.unit() < 0.5 { -wide } else { wide };
        let line = match sign {
            Mountain | Mesa => 1.0,
            Tuft | Drift => 0.7,
            _ => 0.85,
        };
        for part in look {
            let (Part::Body(d) | Part::Pale(d) | Part::Snow(d) | Part::Shade(d)
            | Part::Dark(d) | Part::Ink(d) | Part::Fine(d)) = *part;
            let path = marks::path_to(d, |x, y| self.at((x * wide, y * tall)));
            let fill = match part {
                Part::Body(_) => Some(tint),
                Part::Pale(_) => Some(Color::rgb(0xe9, 0xe3, 0xd6)),
                Part::Snow(_) => Some(Color::rgb(0xfb, 0xfc, 0xfb)),
                Part::Shade(_) => Some(INK.with_alpha(0.14)),
                Part::Dark(_) => Some(INK),
                Part::Ink(_) | Part::Fine(_) => None,
            };
            if let Some(color) = fill {
                self.fill(&path, color);
            }
            match part {
                Part::Body(_) | Part::Pale(_) | Part::Ink(_) => self.ink(&path, line, INK),
                Part::Fine(_) => {
                    let green = Color::rgb(0x6c, 0x7f, 0x45);
                    self.ink(&path, 0.6, if sign == Tuft { green } else { FAINT });
                }
                _ => {}
            }
        }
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
        // A curl in its side, and the mist it trails.
        let side = if dice.unit() < 0.5 { -1. } else { 1. };
        let mut curl = PathOps::new();
        curl.move_to(self.at((side * w * 0.55, -w * 0.12)));
        curl.cubic_to(self.at((side * w * 0.1, -w * 0.05)), self.at((side * w * 0.05, -w * 0.5)),
                      self.at((side * w * 0.3, -w * 0.45)));
        curl.cubic_to(self.at((side * w * 0.48, -w * 0.4)), self.at((side * w * 0.42, -w * 0.2)),
                      self.at((side * w * 0.27, -w * 0.27)));
        let (from, long) = (dice.between(-1.1, -0.2), dice.between(0.8, 1.5));
        for (x, y) in [(from, 0.18), (from + 0.35, 0.34)] {
            curl.move_to(self.at((w * x, w * y)));
            curl.cubic_to(self.at((w * (x + long * 0.3), w * (y - 0.12))),
                          self.at((w * (x + long * 0.6), w * (y + 0.12))),
                          self.at((w * (x + long), w * y)));
        }
        self.ink(&curl, 0.6, line);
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
