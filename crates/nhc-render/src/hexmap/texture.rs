//! The ground of a hex map: fine marks, tone upon tone, between the
//! wash of a land and its signs.
//!
//! They go by the whole map and not by the hex, so that they run on
//! from one hex to the next of the same land; and they come and go, as
//! a hand would draw them. All the marks of a kind in one land are one
//! path, so a large map takes no more strokes than a small one.
//!
//! The marks themselves are in `painter::ground`. Lengths are in the units of the signs (`Map::signs`).

use super::{far, Map, Vec2, SIDES};
use crate::painter::ground::{coat, inside, Coat, Grain::*, Marks, Net, Weave};
use crate::painter::Painter;
use std::collections::BTreeMap;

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
        coat(Flow(0.0), (0x6f, 0xa3, 0xba, 0.5), 0.45, 6.5, 0.2),
    ]),
];

/// The ground of a land; one nobody knows has that of the first.
pub fn of(land: &str) -> &'static [Coat] {
    TEXTURES.iter().find(|(id, _)| *id == land).unwrap_or(&TEXTURES[0]).1
}

/// The mist under the clouds.
const MIST: &[Coat] = &[
    coat(Stains, (0xf2, 0xea, 0xd8, 0.30), 0.0, 24.0, 0.5),
    coat(Stains, (0x9a, 0x8c, 0x74, 0.13), 0.0, 17.0, 0.45),
    coat(Flow(0.10), (0xa8, 0x9a, 0x80, 0.5), 0.55, 6.0, 0.4),
];

/// Lay the mist over a whole sheet, by nothing but its seed and size.
pub(super) fn fog(map: &Map, p: &mut dyn Painter) {
    let sheet = map.sheet;
    let origin = Vec2::new(sheet.origin.0, sheet.origin.1);
    let net = Net { seed: sheet.seed, k: map.signs, origin };
    for (n, coat) in MIST.iter().enumerate() {
        let mut weave = Weave::new(net, coat, 20 + n as i32);
        let mesh = weave.step() * map.signs;
        let span = |from: f32, to: f32| {
            (from / mesh).floor() as i32..(to / mesh).ceil() as i32
        };
        for j in span(-origin.y, sheet.height - origin.y) {
            for i in span(-origin.x, sheet.width - origin.x) {
                weave.cell((i, j), &|_| true);
            }
        }
        weave.marks.draw(p, coat, map.signs);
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
                self.marks(land, hexes, coat, n as i32).draw(p, coat, self.map.signs);
            }
        }
    }

    fn marks(&self, land: &str, hexes: &[(i32, i32)], coat: &Coat, n: i32) -> Marks {
        let map = self.map;
        let origin = Vec2::new(map.sheet.origin.0, map.sheet.origin.1);
        let net = Net { seed: map.sheet.seed, k: map.signs, origin };
        let mut weave = Weave::new(net, coat, n);
        let step = weave.step();
        for &at in hexes {
            for (i, j) in self.cells(at, step) {
                let half = net.point((i as f32 + 0.5) * step, (j as f32 + 0.5) * step);
                if self.hex(at, half) == Some(at) {
                    weave.cell((i, j), &|p| self.same(at, p, land));
                }
            }
        }
        weave.marks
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
}

#[cfg(test)]
mod tests {
    use super::super::{land, Sheet};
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
    fn the_mist_covers_the_whole_sheet() {
        let s = sheet("hex 0 0 hills");
        let mut p = MockPainter::default();
        fog(&Map::new(&s), &mut p);
        assert_eq!(p.calls.len(), MIST.len());
        let empty = sheet("hex 0 0 water\nhex 1 0 forest cave");
        let mut q = MockPainter::default();
        fog(&Map::new(&empty), &mut q);
        assert_eq!(format!("{:?}", p.calls), format!("{:?}", q.calls));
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
}
