//! The ground of a hex map: fine marks, tone upon tone, between the
//! wash of a land and its signs.
//!
//! They go by the whole map and not by the hex, so that they run on
//! from one hex to the next of the same land; and they come and go, as
//! a hand would draw them. All the marks of a kind in one land are one
//! path, so a large map takes no more strokes than a small one.
//!
//! Lengths are in the units of the signs (`Map::signs`).

use super::land::Dice;
use super::{far, mix, Color, Map, Vec2, SIDES};
use crate::painter::{FillRule, Paint, Painter, PathOps};
use std::collections::{BTreeMap, HashMap};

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

use Grain::*;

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

const fn coat(
    grain: Grain,
    (r, g, b, a): (u8, u8, u8, f32),
    wide: f32,
    apart: f32,
    share: f32,
) -> Coat {
    Coat { grain, tone: Color::rgba(r, g, b, a), wide, apart, share }
}

pub const TEXTURES: &[(&str, &[Coat])] = &[
    ("greenlands", &[
        coat(Stains, (0x8f, 0xae, 0x62, 0.17), 0.0, 15.0, 0.5),
        coat(Blades, (0x7b, 0x94, 0x4e, 0.75), 0.45, 4.6, 0.55),
        coat(Dots, (0xfb, 0xf4, 0xd8, 0.95), 1.25, 6.0, 0.16),
    ]),
    ("drylands", &[
        coat(Stains, (0xb5, 0x8d, 0x55, 0.15), 0.0, 16.0, 0.5),
        coat(Cracks, (0xa8, 0x81, 0x50, 0.6), 0.5, 4.6, 0.4),
        coat(Dots, (0x9a, 0x74, 0x48, 0.6), 0.75, 3.6, 0.45),
    ]),
    ("sandlands", &[
        coat(Stains, (0xdc, 0xb4, 0x62, 0.16), 0.0, 18.0, 0.5),
        coat(Flow(0.12), (0xc6, 0x9c, 0x4e, 0.6), 0.5, 3.4, 0.62),
    ]),
    ("icelands", &[
        coat(Stains, (0x9c, 0xc0, 0xd4, 0.2), 0.0, 16.0, 0.5),
        coat(Flow(-0.35), (0x8f, 0xb2, 0xc6, 0.6), 0.45, 4.4, 0.38),
        coat(Glints, (0xff, 0xff, 0xff, 1.0), 0.6, 9.0, 0.4),
    ]),
    ("deadlands", &[
        coat(Stains, (0x5e, 0x4c, 0x48, 0.13), 0.0, 14.0, 0.55),
        coat(Cracks, (0x71, 0x60, 0x59, 0.65), 0.55, 6.0, 0.6),
        coat(Dots, (0x5e, 0x50, 0x4a, 0.6), 0.75, 4.4, 0.35),
    ]),
    ("forest", &[
        coat(Stains, (0x5d, 0x85, 0x49, 0.2), 0.0, 13.0, 0.6),
        coat(Leaves, (0x65, 0x88, 0x4c, 0.75), 0.55, 4.4, 0.8),
    ]),
    ("mountain", &[
        coat(Stains, (0x7d, 0x6d, 0x68, 0.15), 0.0, 14.0, 0.55),
        coat(Hatch, (0x87, 0x78, 0x70, 0.7), 0.5, 6.6, 0.5),
        coat(Dots, (0x7d, 0x6f, 0x68, 0.65), 0.8, 3.6, 0.35),
    ]),
    ("hills", &[
        coat(Stains, (0x9a, 0x93, 0x4b, 0.15), 0.0, 16.0, 0.5),
        coat(Contours, (0x96, 0x8e, 0x4b, 0.65), 0.5, 26.0, 0.85),
        coat(Blades, (0x92, 0x92, 0x4d, 0.6), 0.45, 6.5, 0.35),
    ]),
    ("marsh", &[
        coat(Stains, (0x72, 0xa9, 0xb4, 0.24), 0.0, 13.0, 0.5),
        coat(Level, (0x6d, 0x9f, 0x9f, 0.7), 0.5, 4.2, 0.55),
        coat(Blades, (0x77, 0x98, 0x6d, 0.75), 0.45, 5.2, 0.4),
    ]),
    ("swamp", &[
        coat(Stains, (0x46, 0x62, 0x48, 0.2), 0.0, 13.0, 0.6),
        coat(Level, (0x62, 0x7e, 0x6a, 0.7), 0.55, 4.6, 0.45),
        coat(Dots, (0x5e, 0x77, 0x46, 0.75), 1.1, 3.4, 0.5),
    ]),
    ("water", &[
        coat(Stains, (0x5b, 0x97, 0xb5, 0.15), 0.0, 20.0, 0.5),
        coat(Flow(0.0), (0x6f, 0xa3, 0xba, 0.65), 0.5, 5.0, 0.34),
    ]),
];

/// The ground of a land; one nobody knows has that of the first.
pub fn of(land: &str) -> &'static [Coat] {
    TEXTURES.iter().find(|(id, _)| *id == land).unwrap_or(&TEXTURES[0]).1
}

/// A field that goes slowly up and down between 0 and 1.
struct Swell {
    seed: u64,
    about: i32,
    known: HashMap<(i32, i32), f32>,
}

impl Swell {
    fn new(seed: u64, about: i32) -> Swell {
        Swell { seed, about, known: HashMap::new() }
    }

    fn at(&mut self, x: f32, y: f32) -> f32 {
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
fn inside(ring: &[Vec2], p: Vec2) -> bool {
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
struct Marks {
    path: PathOps,
    /// The lines of the path, by their two ends.
    #[cfg(test)]
    ends: Vec<(Vec2, Vec2)>,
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

pub(super) struct Ground<'a> {
    map: &'a Map<'a>,
    /// The hexes as they are drawn, with their wandering sides.
    rings: BTreeMap<(i32, i32), Vec<Vec2>>,
}

impl<'a> Ground<'a> {
    pub fn new(map: &'a Map<'a>) -> Ground<'a> {
        let rings =
            map.sheet.hexes.keys().map(|&at| (at, map.outline(at))).collect();
        Ground { map, rings }
    }

    /// The hex a point is in, looking about this one first.
    fn hex(&self, near: (i32, i32), p: Vec2) -> Option<(i32, i32)> {
        // Well within a hex there is no need to go round its sides.
        if far(self.map.centre(near), p) < self.map.sheet.size * 0.6 {
            return Some(near);
        }
        std::iter::once(near)
            .chain(SIDES.iter().map(|(q, r)| (near.0 + q, near.1 + r)))
            .find(|at| self.rings.get(at).is_some_and(|ring| inside(ring, p)))
    }

    fn same(&self, near: (i32, i32), p: Vec2, land: &str) -> bool {
        self.hex(near, p)
            .and_then(|at| self.map.land(at))
            .is_some_and(|l| l.id == land)
    }

    pub fn draw(&self, p: &mut dyn Painter) {
        let mut lands: BTreeMap<&str, Vec<(i32, i32)>> = BTreeMap::new();
        for &at in self.rings.keys() {
            lands.entry(self.map.land(at).unwrap().id).or_default().push(at);
        }
        for (land, hexes) in &lands {
            for (n, coat) in of(land).iter().enumerate() {
                let marks = self.marks(land, hexes, coat, n as i32);
                if marks.path.ops.is_empty() {
                    continue;
                }
                let paint = Paint::solid(coat.tone);
                if coat.grain == Stains {
                    p.fill_path(&marks.path, &paint, FillRule::Winding);
                } else {
                    let wide = super::stroke(coat.wide * self.map.signs);
                    p.stroke_path(&marks.path, &paint, &wide);
                }
            }
        }
    }

    fn marks(&self, land: &str, hexes: &[(i32, i32)], coat: &Coat, n: i32) -> Marks {
        let seed = self.map.sheet.seed;
        let mut marks = Marks::default();
        let mut thick = Swell::new(seed, 20 + n);
        let mut lie = Swell::new(seed, 30);
        let step = match coat.grain {
            // These are followed in small steps.
            Flow(_) => 2.6,
            Contours => 2.8,
            _ => coat.apart,
        };
        for &at in hexes {
            for (i, j) in self.cells(at, step) {
                let p = self.point(i as f32 * step, j as f32 * step);
                let half = self.point((i as f32 + 0.5) * step, (j as f32 + 0.5) * step);
                if self.hex(at, half) != Some(at) {
                    continue;
                }
                // Where the marks thin out, and where there are none.
                let here = thick.at(i as f32 * step / 17.0, j as f32 * step / 13.0);
                let bare = here - (0.75 - coat.share * 0.6);
                let mut dice = Dice::new(seed, &[40 + n, i, j]);
                match coat.grain {
                    Flow(_) | Contours => {
                        if bare < 0.0 {
                            continue;
                        }
                        let height = |x: f32, y: f32, lie: &mut Swell| match coat.grain {
                            Flow(fall) => {
                                (y - fall * x + 9.0 * lie.at(x / 24.0, y / 30.0))
                                    / coat.apart
                            }
                            _ => {
                                // Two nets across each other: the
                                // squares of one alone would show.
                                let (x, y) = (x / coat.apart, y / coat.apart);
                                5.0 * lie.at(0.88 * x - 0.48 * y, 0.48 * x + 0.88 * y)
                                    + 4.0
                                        * lie.at(
                                            0.7 * x + 0.9 * y + 50.0,
                                            0.7 * y - 0.9 * x,
                                        )
                            }
                        };
                        let (x, y) = (i as f32 * step, j as f32 * step);
                        self.cross(at, land, (x, y), step, &mut marks, |x, y| {
                            height(x, y, &mut lie)
                        });
                    }
                    Cracks => self.crack(at, land, (i, j), coat, bare, &mut marks),
                    _ => {
                        if bare < dice.between(-0.12, 0.12) {
                            continue;
                        }
                        let on = Vec2::new(
                            p.x + (half.x - p.x) * dice.between(0.1, 1.9),
                            p.y + (half.y - p.y) * dice.between(0.1, 1.9),
                        );
                        self.mark(at, land, on, coat, &mut dice, &mut marks);
                    }
                }
            }
        }
        marks
    }

    /// A place on the picture, in the units of the signs from the
    /// middle of hex 0,0.
    fn point(&self, x: f32, y: f32) -> Vec2 {
        let (k, o) = (self.map.signs, self.map.sheet.origin);
        Vec2::new(o.0 + x * k, o.1 + y * k)
    }

    /// The cells of a net with such a mesh that a hex may touch.
    fn cells(&self, at: (i32, i32), step: f32) -> impl Iterator<Item = (i32, i32)> {
        let (c, o) = (self.map.centre(at), self.map.sheet.origin);
        let mesh = step * self.map.signs;
        let reach = self.map.sheet.size * 1.2;
        let span = move |c: f32, o: f32| {
            ((c - o - reach) / mesh).floor() as i32..=((c - o + reach) / mesh).ceil() as i32
        };
        let (across, down) = (span(c.x, o.0), span(c.y, o.1));
        down.flat_map(move |j| across.clone().map(move |i| (i, j)))
    }

    /// The lines of whole heights through a cell.
    fn cross(
        &self,
        at: (i32, i32),
        land: &str,
        (x, y): (f32, f32),
        step: f32,
        marks: &mut Marks,
        mut height: impl FnMut(f32, f32) -> f32,
    ) {
        let corners =
            [(x, y), (x + step, y), (x + step, y + step), (x, y + step)];
        let h = corners.map(|(x, y)| height(x, y));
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
                        self.point(p.0, p.1),
                        self.point(q.0, q.1),
                        (level - a) / (b - a),
                    ));
                }
            }
            for ends in cut.chunks_exact(2) {
                if ends.iter().all(|p| self.same(at, *p, land)) {
                    marks.line(ends[0], ends[1]);
                }
            }
        }
    }

    /// Two sides of a plate of dried mud: bricks, with their corners
    /// moved.
    fn crack(
        &self,
        at: (i32, i32),
        land: &str,
        (i, j): (i32, i32),
        coat: &Coat,
        bare: f32,
        marks: &mut Marks,
    ) {
        let seed = self.map.sheet.seed;
        let corner = |i: i32, j: i32| {
            let mut dice = Dice::new(seed, &[50, i, j]);
            let half = if (i + j).rem_euclid(2) == 0 { 0.22 } else { -0.22 };
            self.point(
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
                && self.same(at, a, land)
                && self.same(at, b, land)
            {
                marks.line(a, b);
            }
        }
    }

    fn mark(
        &self,
        at: (i32, i32),
        land: &str,
        p: Vec2,
        coat: &Coat,
        dice: &mut Dice,
        marks: &mut Marks,
    ) {
        let k = self.map.signs;
        let on = |x: f32, y: f32| Vec2::new(p.x + x * k, p.y + y * k);
        let all = |points: &[Vec2]| points.iter().all(|q| self.same(at, *q, land));
        match coat.grain {
            Dots => {
                if all(&[p]) {
                    marks.line(p, on(0.05, 0.0));
                }
            }
            Blades => {
                let (lean, tall) = (dice.between(-0.7, 0.7), dice.between(1.5, 2.6));
                let ends = [p, on(lean, -tall)];
                if all(&ends) {
                    marks.line(ends[0], ends[1]);
                    let next = [on(1.0, 0.1), on(1.4 + lean, 0.3 - tall * 0.8)];
                    if dice.unit() < 0.5 && all(&next) {
                        marks.line(next[0], next[1]);
                    }
                }
            }
            Leaves => {
                let (w, turn) = (dice.between(1.1, 1.9), dice.between(-0.4, 0.4));
                let ends = [on(-w, turn), on(w, -turn)];
                if all(&ends) {
                    marks.bow(ends[0], on(0.0, -w * 1.7), ends[1]);
                }
            }
            Hatch => {
                let long = dice.between(2.6, 4.4);
                for n in 0..3 + (dice.unit() * 2.0) as i32 {
                    let (x, l) = (n as f32 * 1.3, long * (1.0 - 0.18 * n as f32));
                    let ends = [on(x, 0.4 * x), on(x - l * 0.55, 0.4 * x + l)];
                    if all(&ends) {
                        marks.line(ends[0], ends[1]);
                    }
                }
            }
            Level => {
                let w = dice.between(1.0, 3.6);
                let ends = [on(-w, 0.0), on(w, 0.0)];
                if all(&ends) {
                    marks.line(ends[0], ends[1]);
                }
            }
            Glints => {
                let s = dice.between(0.9, 1.7);
                let ends = [on(-s, 0.0), on(s, 0.0), on(0.0, -s), on(0.0, s)];
                if all(&ends) {
                    marks.line(ends[0], ends[1]);
                    marks.line(ends[2], ends[3]);
                }
            }
            Stains => {
                let r = coat.apart * dice.between(0.45, 0.95);
                let ring: Vec<Vec2> = (0..9)
                    .map(|n| {
                        let a = n as f32 * std::f32::consts::TAU / 9.0;
                        let mut r = r * dice.between(0.75, 1.15);
                        // Drawn in till it is on its own land.
                        while r > 0.5 && !all(&[on(r * 1.25 * a.cos(), r * a.sin())]) {
                            r *= 0.8;
                        }
                        on(r * 1.25 * a.cos(), r * a.sin())
                    })
                    .collect();
                let half = |n: usize| mix(ring[n % 9], ring[(n + 1) % 9], 0.5);
                marks.path.move_to(half(8));
                for n in 0..9 {
                    marks.path.quad_to(ring[n], half(n));
                }
                marks.path.close();
            }
            Flow(_) | Contours | Cracks => {}
        }
    }
}

/// How far out the lines along a coast are, and how pale the water is
/// within them.
const SHORE: &[(f32, f32)] = &[(35.0, 0.12), (23.0, 0.28), (12.5, 0.48)];
const SHORE_LINE: Color = Color::rgb(0x72, 0xa7, 0xbf);

/// The water along the coasts: ever paler, with a line at each step.
/// It is for the caller to keep it on the water.
pub(super) fn shores(p: &mut dyn Painter, coasts: &[Vec<Vec2>], wash: Color, k: f32) {
    let mut path = PathOps::new();
    for coast in coasts {
        path.ops.extend(super::traced(coast).ops);
    }
    if path.ops.is_empty() {
        return;
    }
    for &(wide, pale) in SHORE {
        let tone = |a: u8, b: u8| (a as f32 + (b as f32 - a as f32) * pale) as u8;
        let shallow =
            Color::rgb(tone(wash.r, 0xd8), tone(wash.g, 0xea), tone(wash.b, 0xe6));
        for (wide, color) in [(wide, SHORE_LINE), (wide - 1.3, shallow)] {
            p.stroke_path(&path, &Paint::solid(color), &super::stroke(wide * k));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::super::{land, Sheet, FAINT};
    use super::*;
    use crate::painter::test_util::MockPainter;

    fn sheet(hexes: &str) -> Sheet {
        Sheet::parse(&format!(
            "hexmap world\nsize 40\nview 300 300 150 150\nseed 3\n{hexes}"
        ))
        .unwrap()
    }

    #[test]
    fn every_land_has_a_ground_of_its_own() {
        assert_eq!(TEXTURES.len(), land::LANDS.len());
        for l in land::LANDS {
            assert!(TEXTURES.iter().any(|(id, _)| *id == l.id), "{}", l.id);
            let s = sheet(&format!("hex 0 0 {}", l.id));
            let map = Map::new(&s);
            let ground = Ground::new(&map);
            for (n, coat) in of(l.id).iter().enumerate() {
                let marks = ground.marks(l.id, &[(0, 0)], coat, n as i32);
                assert!(!marks.path.ops.is_empty(), "{} {n}", l.id);
            }
        }
    }

    #[test]
    fn the_marks_stay_on_their_land() {
        for l in land::LANDS {
            let other = if l.id == "water" { "hills" } else { "water" };
            let s = sheet(&format!("hex 0 0 {}\nhex 1 0 {other}", l.id));
            let map = Map::new(&s);
            let ground = Ground::new(&map);
            let ring = map.outline((0, 0));
            for (n, coat) in of(l.id).iter().enumerate() {
                for (a, b) in ground.marks(l.id, &[(0, 0)], coat, n as i32).ends {
                    assert!(inside(&ring, a) && inside(&ring, b), "{} {n}", l.id);
                }
            }
        }
    }

    #[test]
    fn the_ground_runs_on_into_the_next_hex_of_its_land() {
        let s = sheet("hex 0 0 sandlands\nhex 1 0 sandlands");
        let map = Map::new(&s);
        let ground = Ground::new(&map);
        let ring = map.outline((0, 0));
        let over = |coat: &Coat| {
            let marks = ground.marks("sandlands", &[(0, 0), (1, 0)], coat, 1);
            marks.ends.iter().filter(|(a, b)| inside(&ring, *a) != inside(&ring, *b)).count()
        };
        assert!(over(&of("sandlands")[1]) > 1);
    }

    #[test]
    fn a_large_map_takes_no_more_strokes() {
        let strokes = |far: i32| {
            let hexes: String = (-far..=far)
                .flat_map(|q| (-far..=far).map(move |r| format!("hex {q} {r} forest\n")))
                .collect();
            let s = sheet(&hexes);
            let mut p = MockPainter::default();
            Ground::new(&Map::new(&s)).draw(&mut p);
            p.calls.len()
        };
        assert_eq!(strokes(1), strokes(3));
        assert_eq!(strokes(1), of("forest").len());
    }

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

    #[test]
    fn only_a_coast_has_lines_along_it() {
        let mut p = MockPainter::default();
        shores(&mut p, &[], FAINT, 1.0);
        assert!(p.calls.is_empty());
        shores(&mut p, &[vec![Vec2::new(0., 0.), Vec2::new(9., 0.)]], FAINT, 1.0);
        assert_eq!(p.calls.len(), 2 * SHORE.len());
    }
}
