//! Rivers: they rise thin, wind, gather water and end somewhere.
//!
//! A river is a shape with two banks and not a line. How wide it is
//! goes by the water the sheet gives it, so that a flower shows the
//! same river as the overland map.

use std::collections::BTreeMap;
use std::f32::consts::TAU;

use super::land::{stroke, Dice};
use super::sheet::{Kind, Way};
use super::*;

pub(super) const WATER: Color = Color::rgb(0x8f, 0xbd, 0xd2);
pub(super) const BANK: Color = Color::rgb(0x3d, 0x62, 0x78);
/// The rim of the water, under the lines of the banks.
pub(super) const SHALLOW: Color = Color::rgb(0x78, 0xa6, 0xba);
/// The lines of the banks break off and go on.
const BANKS: Hand = Hand { on: (9.0, 34.0), off: (1.2, 3.2), gaps: 0.3 };
/// How far from its water the line of a bank is, in scales of the ways.
pub(super) const EDGE: f32 = 0.6;
/// Where a river does not reach any water, but dries up.
const DRY: &[&str] = &["drylands", "sandlands", "deadlands"];

/// How a river ends.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum End {
    /// It goes on: over the rim, into a lake or into another river.
    Open,
    Sea,
    Pool,
    Dry,
}

#[derive(Clone, Debug)]
pub struct River {
    pub line: Line,
    /// How wide it is at each point of the line.
    pub wide: Vec<f32>,
    /// Whether it rises here.
    pub spring: bool,
    /// Whether it comes over land from one water to another.
    pub from_sea: bool,
    pub end: End,
}

/// A stretch with the water at each point.
struct Reach {
    line: Vec<(Vec2, f32)>,
    spring: bool,
    end: End,
}

/// Where a river passes in a hex, and which way its left bank is.
pub type Banks = BTreeMap<At, (Vec2, Vec2)>;

fn unit(a: Vec2, b: Vec2) -> Vec2 {
    let long = far(a, b).max(1e-4);
    Vec2::new((b.x - a.x) / long, (b.y - a.y) / long)
}

/// How far along the line each point is.
fn along(line: &[Vec2]) -> Vec<f32> {
    let mut done = 0.0;
    let mut out = vec![0.0];
    for pair in line.windows(2) {
        done += far(pair[0], pair[1]);
        out.push(done);
    }
    out
}

/// Whether a course nearly turns back at its middle point.
fn hairpin(a: Vec2, b: Vec2, c: Vec2) -> bool {
    let (d, e) = (unit(a, b), unit(b, c));
    d.x * e.x + d.y * e.y < -0.35
}

/// Whether a point lies inside of a ring.
fn inside(ring: &[Vec2], p: Vec2) -> bool {
    let mut odd = false;
    for (i, a) in ring.iter().enumerate() {
        let b = ring[(i + 1) % ring.len()];
        if (a.y > p.y) != (b.y > p.y)
            && p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x
        {
            odd = !odd;
        }
    }
    odd
}

/// The shape between two banks.
fn shape(line: &[Vec2], wide: &[f32], more: f32) -> PathOps {
    let bank = |side: f32| {
        (0..line.len()).map(move |i| {
            let d = unit(line[i.saturating_sub(1)], line[(i + 1).min(line.len() - 1)]);
            let by = side * (wide[i] + more) / 2.0;
            Vec2::new(line[i].x + d.y * by, line[i].y - d.x * by)
        })
    };
    let mut ring: Line = bank(1.0).collect();
    ring.extend(bank(-1.0).collect::<Line>().into_iter().rev());
    let mut path = traced(&ring);
    path.close();
    path
}

impl Map<'_> {
    /// How large the ways are drawn.
    pub(super) fn ways_scale(&self) -> f32 {
        self.signs * if self.signs < 1.0 { 1.0 } else { 1.7 }
    }

    fn width(&self, water: f32) -> f32 {
        (1.5 + 4.2 * (1.0 - (-water / 7.0).exp())) * self.ways_scale()
    }

    fn river_ways(&self) -> impl Iterator<Item = &Way> {
        self.sheet.ways.iter().filter(|w| w.river)
    }

    /// The place of a river in a sub-hex of the flower: the same for
    /// all that pass there, so that they meet.
    fn ford(&self, at: At) -> Vec2 {
        let c = self.centre(at);
        // It goes by the foot of what stands on it.
        let by = if self.mark(at).is_some() { 0.0 } else { 0.26 * self.sheet.size };
        let mut dice = Dice::new(self.sheet.seed, &[10, at.0, at.1]);
        Vec2::new(c.x + dice.between(-by, by), c.y + dice.between(-by, by))
    }

    /// The place of a river in a hex of the overland map.
    fn bend(&self, way: &Way) -> Vec2 {
        let (c, size) = (self.centre(way.at), self.sheet.size);
        let sides: Line = way
            .entry
            .iter()
            .chain(&way.exit)
            .map(|&s| self.crossing(way.at, s))
            .collect();
        let feature = self.sheet.hexes.get(&way.at).map_or("none", |h| &h.feature);
        if feature == "lake" && sides.len() < 2 {
            return c;
        }
        let mut dice = Dice::new(self.sheet.seed, &[11, way.at.0, way.at.1]);
        if feature == "none" {
            // Out by the side next to the one it came in by: it turns
            // before the middle.
            let mut at = c;
            if sides.len() == 2 && far(sides[0], sides[1]) < 1.2 * size {
                at = mix(c, mix(sides[0], sides[1], 0.5), 0.4);
            }
            let by = 0.2 * size;
            return Vec2::new(at.x + dice.between(-by, by), at.y + dice.between(-by, by));
        }
        // It goes round what stands in the middle: on the side it is
        // on, or behind it.
        let n = sides.len().max(1) as f32;
        let (x, y) = sides
            .iter()
            .fold((0.0, 0.0), |(x, y), p| (x + (p.x - c.x) / n, y + (p.y - c.y) / n));
        let mut out = Vec2::new(x, y);
        if x.hypot(y) < 0.25 * size {
            let d = unit(sides[0], *sides.last().unwrap());
            out = Vec2::new(-d.y, d.x);
        }
        let d = unit(Vec2::new(0.0, 0.0), out);
        Vec2::new(c.x + d.x * size * 0.64, c.y + d.y * size * 0.64)
    }

    /// Where the rivers are, for the roads to keep beside them.
    pub(super) fn banks(&self) -> Banks {
        let mut out = Banks::new();
        let mut put = |at: At, p: Vec2, d: Vec2| {
            out.entry(at).or_insert((p, Vec2::new(d.y, -d.x)));
        };
        // Those that pass come first: others end at them.
        let mut ways: Vec<&Way> = self.river_ways().collect();
        ways.sort_by_key(|w| w.entry.is_none() as i32 + w.exit.is_none() as i32);
        for way in ways {
            if self.sheet.kind == Kind::World {
                let p = self.bend(way);
                let a = way.entry.map_or(p, |s| self.crossing(way.at, s));
                let b = way.exit.map_or(p, |s| self.crossing(way.at, s));
                put(way.at, p, unit(a, b));
                continue;
            }
            for (i, &at) in way.through.iter().enumerate() {
                let next = way.through[(i + 1).min(way.through.len() - 1)];
                let last = way.through[i.saturating_sub(1)];
                put(at, self.ford(at), unit(self.centre(last), self.centre(next)));
            }
        }
        out
    }

    /// Where a road crosses a side: beside the river that does, too,
    /// always on its left bank.
    pub(super) fn road_crossing(&self, at: At, side: usize) -> Vec2 {
        let flower = self.sheet.kind == Kind::Flower;
        let (q, r) = SIDES[side];
        let hex = if flower { (2 * q, 2 * r) } else { at };
        let line = self.side(hex, side);
        let n = line.len() - 1;
        for way in self.river_ways().filter(|w| flower || w.at == at) {
            if way.exit == Some(side) {
                return line[n / 4];
            }
            if way.entry == Some(side) {
                return line[n - n / 4];
            }
        }
        line[n / 2]
    }

    /// The points a river goes through in one hex or flower.
    fn reach(&self, way: &Way, banks: &Banks) -> Reach {
        let size = self.sheet.size;
        let flower = self.sheet.kind == Kind::Flower;
        let edge = |side: usize| {
            let (q, r) = SIDES[side];
            self.crossing(if flower { (2 * q, 2 * r) } else { way.at }, side)
        };
        let passed = |at: At, end: bool| {
            // Whether another river is there to run into.
            self.river_ways().filter(|w| !std::ptr::eq(*w, way)).any(|w| {
                if flower {
                    w.through.contains(&at)
                } else {
                    w.at == at && w.entry.is_some() && (end || w.exit.is_some())
                }
            })
        };
        let mut inner: Line = if flower {
            way.through.iter().map(|&at| self.ford(at)).collect()
        } else {
            vec![banks.get(&way.at).map_or_else(|| self.bend(way), |b| b.0)]
        };
        let ends: Line = way.entry.iter().chain(&way.exit).map(|&s| edge(s)).collect();
        // Cut hairpins short, but where another river comes in.
        for i in 0..if flower { inner.len() } else { 0 } {
            let before = if i > 0 { Some(inner[i - 1]) } else { way.entry.map(edge) };
            let after = inner.get(i + 1).copied().or_else(|| way.exit.map(edge));
            if let (Some(a), Some(c)) = (before, after) {
                if hairpin(a, inner[i], c) && !passed(way.through[i], true) {
                    inner[i] = mix(inner[i], mix(a, c, 0.5), 0.75);
                }
            }
        }
        // Points too near an end would make a kink.
        let near = if flower { 0.6 } else { 0.2 } * size;
        let count = inner.len();
        let mut line: Line = way.entry.iter().map(|&s| edge(s)).collect();
        line.extend(inner.into_iter().enumerate().filter_map(|(i, p)| {
            let own = (i == 0 && way.entry.is_none())
                || (i + 1 == count && way.exit.is_none());
            (own || ends.iter().all(|e| far(p, *e) > near)).then_some(p)
        }));
        line.extend(way.exit.iter().map(|&s| edge(s)));
        let at = |n: Option<&At>| if flower { *n.unwrap_or(&way.at) } else { way.at };
        let (first, last) = (at(way.through.first()), at(way.through.last()));
        let hex = self.sheet.hexes.get(&last);
        let end = if way.exit.is_some()
            || passed(last, false)
            || hex.is_some_and(|h| h.feature == "lake")
        {
            End::Open
        } else if hex.is_some_and(|h| DRY.contains(&h.land.as_str())) {
            End::Dry
        } else {
            End::Pool
        };
        let far_along = along(&line);
        let whole = far_along.last().copied().unwrap_or(0.0).max(1e-3);
        let (a, b) = way.water;
        Reach {
            line: line
                .into_iter()
                .zip(far_along)
                .map(|(p, d)| (p, a + (b - a) * d / whole))
                .collect(),
            spring: way.entry.is_none() && !passed(first, true),
            end,
        }
    }

    pub(super) fn rivers(&self) -> Vec<River> {
        let world = self.sheet.kind == Kind::World;
        let banks = self.banks();
        let mut left: Vec<Reach> = self
            .river_ways()
            .filter(|w| !(world && self.water(w.at) == Some(true)))
            .map(|w| {
                let mut reach = self.reach(w, &banks);
                if let (true, Some(side)) = (world, w.exit) {
                    let next = (w.at.0 + SIDES[side].0, w.at.1 + SIDES[side].1);
                    if self.water(next) == Some(true) {
                        reach.end = End::Sea;
                    }
                }
                reach
            })
            .filter(|r| r.line.len() > 1)
            .collect();
        // Made one, each from its spring to its end.
        let mut out: Vec<Reach> = Vec::new();
        while let Some(mut river) = left.pop() {
            let joins = |a: &Reach, b: &Reach| {
                a.end == End::Open && !b.spring
                    && far(a.line.last().unwrap().0, b.line[0].0) < 1e-3
            };
            while let Some(i) = left.iter().position(|l| joins(&river, l)) {
                let next = left.swap_remove(i);
                river.line.extend_from_slice(&next.line[1..]);
                river.end = next.end;
            }
            while let Some(i) = left.iter().position(|l| joins(l, &river)) {
                let mut before = left.swap_remove(i);
                before.line.extend_from_slice(&river.line[1..]);
                before.end = river.end;
                river = before;
            }
            out.push(river);
        }
        out.iter().filter_map(|r| self.drawn(r)).collect()
    }

    /// A river wound and smoothed, with its width.
    fn drawn(&self, reach: &Reach) -> Option<River> {
        let size = self.sheet.size;
        let through = &reach.line;
        // It winds between the points it has to go through: the same
        // for all the rivers that go from one to the other.
        let mut points = vec![through[0]];
        for pair in through.windows(2) {
            let ((a, wa), (b, wb)) = (pair[0], pair[1]);
            let ahead = (a.x, a.y) < (b.x, b.y);
            let (from, to) = if ahead { (a, b) } else { (b, a) };
            let mut dice = Dice::new(
                self.sheet.seed,
                &[12, from.x as i32, from.y as i32, to.x as i32, to.y as i32],
            );
            let (long, d) = (far(a, b), unit(from, to));
            let bends = long / (0.36 * size) + dice.between(-0.4, 0.4);
            let many = bends.round().max(1.0) as usize;
            let mut hand = if dice.unit() < 0.5 { 1.0 } else { -1.0 };
            let mut between: Vec<(Vec2, f32)> = (1..many)
                .map(|i| {
                    let t = (i as f32 + dice.between(-0.2, 0.2)) / many as f32;
                    let by = hand * dice.between(0.03, 0.14) * size;
                    hand = -hand;
                    let p = mix(from, to, t);
                    let t = if ahead { t } else { 1.0 - t };
                    let p = Vec2::new(p.x + d.y * by, p.y - d.x * by);
                    (p, wa + (wb - wa) * t)
                })
                .collect();
            if !ahead {
                between.reverse();
            }
            points.extend(between);
            points.push((b, wb));
        }
        let bare: Line = points.iter().map(|p| p.0).collect();
        let step = size * 0.06;
        let mut line = smooth(&bare, step);
        // The water at each point of the curve.
        let mut water = Vec::with_capacity(line.len());
        water.push(points[0].1);
        if line.len() == points.len() {
            water.extend(points[1..].iter().map(|p| p.1));
        } else {
            for pair in points.windows(2) {
                let n = steps(pair[0].0, pair[1].0, step);
                water.extend((1..=n).map(|s| {
                    pair[0].1 + (pair[1].1 - pair[0].1) * s as f32 / n as f32
                }));
            }
        }
        let (mut end, mut from_sea) = (reach.end, false);
        if self.sheet.kind == Kind::Flower {
            // As the coast is drawn, and off the map by the nearest.
            let rings: Vec<(At, Line)> = self
                .sheet
                .hexes
                .keys()
                .map(|&at| (at, (0..6).flat_map(|n| self.side(at, n)).collect()))
                .collect();
            let wet = |p: &Vec2| {
                let near = rings.iter().find(|(_, ring)| inside(ring, *p)).or_else(|| {
                    rings.iter().min_by(|(a, _), (b, _)| {
                        far(self.centre(*a), *p).total_cmp(&far(self.centre(*b), *p))
                    })
                });
                near.is_some_and(|(at, _)| self.water(*at) == Some(true))
            };
            let whole = line.len();
            while line.last().is_some_and(wet) {
                line.pop();
            }
            if line.len() < whole {
                end = End::Sea;
            }
            let dry = line.iter().position(|p| !wet(p)).unwrap_or(line.len());
            from_sea = dry > 0;
            line.drain(..dry);
            water.drain(..dry);
        }
        if line.len() < 3 {
            return None;
        }
        let done = along(&line);
        let whole = *done.last().unwrap();
        let wide = done
            .iter()
            .zip(&water)
            .map(|(&d, &water)| {
                let mut wide = self.width(water);
                if reach.spring {
                    wide *= 0.2 + 0.8 * (d / (0.9 * size)).min(1.0);
                }
                let to_go = (whole - d) / size;
                let flare = |far: f32| 1.0 + 1.5 * (1.0 - far / 0.4).max(0.0).powi(2);
                if from_sea {
                    wide *= flare(d / size);
                }
                match end {
                    End::Dry => wide * (to_go / 0.9).clamp(0.08, 1.0),
                    End::Sea => wide * flare(to_go),
                    _ => wide,
                }
            })
            .collect();
        Some(River { line, wide, spring: reach.spring, from_sea, end })
    }

    pub(super) fn draw_rivers(
        &self, p: &mut dyn Painter, rivers: &[River], banks: &[Line],
    ) {
        let (k, size) = (self.ways_scale(), self.sheet.size);
        for (color, more) in [(SHALLOW, 1.4 * k), (WATER, 0.0)] {
            let paint = Paint::solid(color);
            for r in rivers {
                let (mut line, mut wide) = (r.line.clone(), r.wide.clone());
                let n = line.len();
                let d = unit(line[n - 2], line[n - 1]);
                if r.end == End::Sea && more == 0.0 {
                    // Into its mouth.
                    let on = 0.07 * size;
                    line.push(Vec2::new(line[n - 1].x + d.x * on, line[n - 1].y + d.y * on));
                    wide.push(wide[n - 1] * 1.1);
                }
                if r.from_sea && more == 0.0 {
                    let (d, on) = (unit(line[1], line[0]), 0.07 * size);
                    line.insert(0, Vec2::new(line[0].x + d.x * on, line[0].y + d.y * on));
                    wide.insert(0, wide[0] * 1.1);
                }
                let n = line.len();
                p.fill_path(&shape(&line, &wide, more), &paint, FillRule::Winding);
                // The banks part at a tight bend: round it.
                for i in 1..n - 1 {
                    let (a, b) = (unit(line[i - 1], line[i]), unit(line[i], line[i + 1]));
                    if a.x * b.x + a.y * b.y < 0.93 {
                        let r = (wide[i] + more) / 2.0;
                        p.fill_circle(line[i].x, line[i].y, r, &paint);
                    }
                }
                let last = r.line[r.line.len() - 1];
                if r.end == End::Pool {
                    let mut path = traced(&self.pool(r, more));
                    path.close();
                    p.fill_path(&path, &paint, FillRule::Winding);
                }
                if r.end == End::Dry && more == 0.0 {
                    // Its last water, in the sand.
                    for i in 1..=3 {
                        let on = size * 0.1 * i as f32;
                        p.fill_circle(
                            last.x + d.x * on,
                            last.y + d.y * on,
                            (1.3 - 0.25 * i as f32) * k,
                            &Paint::solid(BANK),
                        );
                    }
                }
            }
        }
        self.draw_banks(p, banks);
        if self.sheet.kind == Kind::Flower {
            for r in rivers {
                self.current(p, r);
            }
        }
    }

    /// The lines of the banks, but where they would cross water.
    pub(super) fn bank_lines(&self, rivers: &[River]) -> Vec<Line> {
        let k = self.ways_scale();
        let pools: Vec<Option<Line>> = rivers
            .iter()
            .map(|r| (r.end == End::Pool).then(|| self.pool(r, 1.2 * k)))
            .collect();
        let wet = |p: Vec2, own: usize, pool: bool| {
            rivers.iter().enumerate().any(|(n, r)| {
                (n != own || pool)
                    && r.line.iter().zip(&r.wide).any(|(q, w)| far(*q, p) < w / 2.0 + 0.3 * k)
            }) || (!pool
                && pools.iter().flatten().any(|ring| ground::inside(ring, p)))
        };
        let mut out: Vec<Line> = Vec::new();
        let mut keep = |line: Line, own: usize, pool: bool| {
            for part in line.split(|p| wet(*p, own, pool)) {
                if part.len() > 2 {
                    out.push(part.to_vec());
                }
            }
        };
        for (n, r) in rivers.iter().enumerate() {
            let last = r.line.len() - 1;
            for side in [-0.5, 0.5] {
                let bank = (0..=last)
                    .map(|i| {
                        let d = unit(r.line[i.saturating_sub(1)], r.line[(i + 1).min(last)]);
                        let by = side * (r.wide[i] + 2.0 * EDGE * k);
                        Vec2::new(r.line[i].x + d.y * by, r.line[i].y - d.x * by)
                    })
                    .collect();
                keep(bank, n, false);
            }
            if let Some(ring) = &pools[n] {
                keep(ring.clone(), n, true);
            }
        }
        out
    }

    fn draw_banks(&self, p: &mut dyn Painter, banks: &[Line]) {
        let k = self.ways_scale();
        let mut lines = [PathOps::new(), PathOps::new()];
        for (n, bank) in banks.iter().enumerate() {
            let mut dice = Dice::new(self.sheet.seed, &[16, n as i32]);
            water::broken(&mut lines, bank, &BANKS, k, &mut dice);
        }
        water::ink(p, &lines, BANK, (0.65 * k, 1.05 * k));
    }

    /// The still water a river ends in.
    fn pool(&self, r: &River, more: f32) -> Line {
        let end = *r.line.last().unwrap();
        let mut dice = Dice::new(self.sheet.seed, &[13, end.x as i32, end.y as i32]);
        let large = (self.sheet.size * 0.19).max(r.wide.last().unwrap() * 1.2);
        let mut ring: Line = (0..9)
            .map(|i| {
                let (y, x) = (i as f32 / 9.0 * std::f32::consts::TAU).sin_cos();
                let by = large * dice.between(0.85, 1.15) + more / 2.0;
                Vec2::new(end.x + x * by * 1.35, end.y + y * by * 0.85)
            })
            .collect();
        // Once round and a little on, for a curve with no corner.
        ring.extend_from_within(..3);
        let step = large * 0.2;
        let (first, last) = (steps(ring[0], ring[1], step), steps(ring[1], ring[2], step));
        let mut ring = smooth(&ring, step);
        ring.truncate(ring.len() - last);
        ring.drain(..first);
        ring
    }

    /// Short strokes along the water, where it is seen from near.
    fn current(&self, p: &mut dyn Painter, r: &River) {
        let k = self.signs;
        let mut dice = Dice::new(
            self.sheet.seed,
            &[14, r.line[0].x as i32, r.line[0].y as i32],
        );
        let mut i = 6;
        while i + 8 < r.line.len() {
            let long = 3 + (dice.unit() * 4.0) as usize;
            let by = dice.between(-0.27, 0.27);
            if r.wide[i] > 4.0 * k {
                let mut stretch: Line = (i..i + long)
                    .map(|j| {
                        let d = unit(r.line[j - 1], r.line[j + 1]);
                        let by = by * r.wide[j];
                        Vec2::new(r.line[j].x + d.y * by, r.line[j].y - d.x * by)
                    })
                    .collect();
                // Some of it turns back in an eddy.
                if r.wide[i] > 7.0 * k && dice.unit() < 0.35 {
                    let end = stretch[stretch.len() - 1];
                    let d = unit(stretch[stretch.len() - 2], end);
                    let turn = if by < 0.0 { 1.0 } else { -1.0 };
                    let round = 0.14 * r.wide[i];
                    // From the left of a ring, and in.
                    let snail = water::spiral((0.0, 1.0), 1.0, -TAU / 4.0, 1.4, 1.0);
                    stretch.extend(snail.iter().map(|q| {
                        let (a, b) = (q.x * round, q.y * round * turn);
                        Vec2::new(end.x + d.x * a - d.y * b, end.y + d.y * a + d.x * b)
                    }));
                }
                p.stroke_path(
                    &traced(&stretch),
                    &Paint::solid(BANK.with_alpha(0.45)),
                    &stroke(0.7 * k),
                );
            }
            i += long + 2 + (dice.unit() * 4.0) as usize;
        }
    }
}
