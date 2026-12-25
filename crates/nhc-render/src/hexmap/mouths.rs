//! Where the rivers meet the sea.
//!
//! The banks open out until they run into the coast, each in one line
//! from the river to the shore; the water of the river pales as it goes out, and a large
//! river of low land parts about the islands of a delta.

use super::land::{stroke, Dice};
use super::rivers::{End, River, BANK, EDGE, SHALLOW, WATER};
use super::*;

/// Low lands, where a large river leaves what it carries.
const LOW: &[&str] = &["greenlands", "drylands", "sandlands", "marsh", "swamp", "forest"];
/// How wide a river with a delta is, at least: in scales of the ways.
const LARGE: f32 = 3.1;
/// How far out the water of a river goes, in halves of its mouth, and
/// how much of it is left there.
const OUT: &[(f32, f32)] = &[(2.3, 0.3), (1.6, 0.35), (1.0, 0.45), (0.45, 0.65)];

/// How far up the river and along the coast the line of a bank goes on
/// from a mouth, with no gap: in sizes of a hex.
const LEAD: f32 = 0.6;
const SHORE: f32 = 0.35;

pub struct Mouth {
    /// Its two corners on the coast, on the left and on the right of
    /// the river, and the middle between them.
    pub corners: [Vec2; 2],
    pub at: Vec2,
    /// From the river to each corner.
    pub banks: [Line; 2],
    /// The banks of the river that come to them, and the coast that
    /// goes on from the corners.
    pub leads: [Line; 2],
    pub shores: [Line; 2],
    /// How far from the water of the river its banks are.
    edge: f32,
    /// Out to the sea.
    pub out: Vec2,
    /// Half its width.
    pub half: f32,
    /// The coast from one corner to the other.
    pub coast: Line,
    pub islands: Vec<Line>,
    /// What its islands are of.
    pub land: &'static Land,
    seed: [i32; 2],
}

fn unit(a: Vec2, b: Vec2) -> Vec2 {
    let long = far(a, b).max(1e-4);
    Vec2::new((b.x - a.x) / long, (b.y - a.y) / long)
}

/// From `p`, so far along `d`, and so far to its left.
fn on(p: Vec2, d: Vec2, ahead: f32, left: f32) -> Vec2 {
    Vec2::new(p.x + d.x * ahead + d.y * left, p.y + d.y * ahead - d.x * left)
}

/// How far to the left of `d`, seen from `p`, a point is.
fn left_of(p: Vec2, d: Vec2, q: Vec2) -> f32 {
    (q.x - p.x) * d.y - (q.y - p.y) * d.x
}

fn curve(a: Vec2, b: Vec2, c: Vec2, d: Vec2) -> Line {
    (0..=14)
        .map(|i| {
            let t = i as f32 / 14.0;
            let (ab, bc, cd) = (mix(a, b, t), mix(b, c, t), mix(c, d, t));
            mix(mix(ab, bc, t), mix(bc, cd, t), t)
        })
        .collect()
}

/// A coast from `n` on, as far as `by`: the last point it gets to.
fn walk(coast: &[Vec2], n: usize, by: f32, back: bool) -> usize {
    let (mut i, mut done) = (n, 0.0);
    while done < by && if back { i > 0 } else { i + 1 < coast.len() } {
        let next = if back { i - 1 } else { i + 1 };
        done += far(coast[i], coast[next]);
        i = next;
    }
    i
}

/// Cut from a line the stretch by one of its ends, `long` at most, if it
/// ends at `p`. What is left begins where it was cut.
fn cut_at(line: &mut Line, p: Vec2, long: f32) -> Option<Line> {
    const SAME: f32 = 0.05;
    if line.len() < 2 {
        return None;
    }
    if far(line[0], p) > SAME {
        if far(line[line.len() - 1], p) > SAME {
            return None;
        }
        line.reverse();
    }
    let whole: f32 = line.windows(2).map(|w| far(w[0], w[1])).sum();
    let to = walk(line, 0, long.min(whole / 2.0), false);
    let cut = line[..=to].to_vec();
    line.drain(..to);
    Some(cut)
}

impl Map<'_> {
    /// The mouths of the rivers, and what they leave of the coasts. The
    /// rivers end where their mouths begin.
    pub(super) fn mouths(
        &self, rivers: &mut [River], coasts: &mut Vec<Line>,
    ) -> Vec<Mouth> {
        let mut out = Vec::new();
        for river in rivers {
            if river.end == End::Sea {
                out.extend(self.mouth(river, coasts));
            }
            if river.from_sea {
                river.line.reverse();
                river.wide.reverse();
                out.extend(self.mouth(river, coasts));
                river.line.reverse();
                river.wide.reverse();
            }
        }
        let long = SHORE * self.sheet.size;
        for m in &mut out {
            for side in 0..2 {
                m.shores[side] = coasts
                    .iter_mut()
                    .find_map(|c| cut_at(c, m.corners[side], long))
                    .unwrap_or_default();
            }
        }
        out
    }

    /// Take from the banks of the rivers what leads to a mouth.
    pub(super) fn lead(&self, banks: &mut [Line], mouths: &mut [Mouth]) {
        let long = LEAD * self.sheet.size;
        for m in mouths {
            for side in 0..2 {
                m.leads[side] = banks
                    .iter_mut()
                    .find_map(|b| cut_at(b, m.banks[side][0], long))
                    .unwrap_or_default();
            }
        }
    }

    /// The mouth at the last point of a river.
    fn mouth(&self, river: &mut River, coasts: &mut Vec<Line>) -> Option<Mouth> {
        let (size, k) = (self.sheet.size, self.ways_scale());
        let end = *river.line.last()?;
        let (which, _) = coasts
            .iter()
            .enumerate()
            .flat_map(|(n, l)| l.iter().map(move |p| (n, far(*p, end))))
            .filter(|(_, by)| *by < 0.2 * size)
            .min_by(|a, b| a.1.total_cmp(&b.1))?;
        let mut coast = coasts.swap_remove(which);
        let nearest = |coast: &Line| {
            (0..coast.len())
                .min_by(|&a, &b| far(coast[a], end).total_cmp(&far(coast[b], end)))
                .unwrap()
        };
        // The coast of an island is a ring: it begins across from here.
        let round = far(coast[0], *coast.last().unwrap()) < 1e-3;
        if round {
            coast.pop();
            let (n, many) = (nearest(&coast), coast.len());
            coast.rotate_left((n + many / 2) % many);
        }
        let n = nearest(&coast);

        let last = river.line.len() - 1;
        let mut dice = Dice::new(self.sheet.seed, &[17, end.x as i32, end.y as i32]);
        // As wide as the river comes, before it opens out.
        let mut came = last;
        while came > 1 && far(river.line[came], end) < 0.4 * size {
            came -= 1;
        }
        let wide = river.wide[came].min(river.wide[last]);
        let land = self.shore_land(river.line[came]);
        let delta = wide > LARGE * k && LOW.contains(&land.id) && dice.unit() < 0.75;
        let half = if delta {
            (wide * dice.between(2.5, 3.0)).min(0.5 * size)
        } else {
            (wide * dice.between(1.3, 1.9) + 0.8 * k).min(0.36 * size)
        };
        let (a, b) = (walk(&coast, n, half, true), walk(&coast, n, half, false));
        if a == b {
            coasts.push(coast);
            return None;
        }

        let long = half * if delta { 1.25 } else { 1.6 };
        let mut from = last;
        while from > last / 3 && from > 2 && far(river.line[from], end) < long {
            from -= 1;
        }
        let start = river.line[from];
        let d = unit(river.line[from - 1], start);
        river.line.truncate(from + 1);
        river.wide.truncate(from + 1);
        // It had begun to open out here.
        let open = river.wide[from].min(wide);
        for w in &mut river.wide[from.saturating_sub(12)..] {
            *w = w.min(open.max(wide));
        }

        let ahead = unit(start, coast[n]);
        let swapped = left_of(start, ahead, coast[a]) < left_of(start, ahead, coast[b]);
        let corners = if swapped { [coast[b], coast[a]] } else { [coast[a], coast[b]] };
        let at = mix(corners[0], corners[1], 0.5);
        let edge = EDGE * k;
        let open = river.wide[from] / 2.0 + edge;
        let bank = |side: usize| {
            let sign = if side == 0 { 1.0 } else { -1.0 };
            let (p, q) = (on(start, d, 0.0, sign * open), corners[side]);
            let along = unit(at, q);
            let by = far(p, q);
            let last = Vec2::new(q.x - along.x * half * 0.55, q.y - along.y * half * 0.55);
            curve(p, on(p, d, by * 0.45, 0.0), last, q)
        };
        let banks = [bank(0), bank(1)];
        let mut seaward = on(Vec2::new(0.0, 0.0), unit(corners[0], corners[1]), 0.0, 1.0);
        if seaward.x * ahead.x + seaward.y * ahead.y < 0.0 {
            seaward = Vec2::new(-seaward.x, -seaward.y);
        }

        let before = coast[..=a].to_vec();
        let mut after = coast[b..].to_vec();
        if round {
            after.extend(before);
            coasts.push(after);
        } else {
            coasts.extend([before, after]);
        }

        let mut mouth = Mouth {
            corners,
            at,
            banks,
            leads: Default::default(),
            shores: Default::default(),
            edge,
            out: seaward,
            half,
            coast: coast[a..=b].to_vec(),
            islands: Vec::new(),
            land,
            seed: [end.x as i32, end.y as i32],
        };
        if delta {
            mouth.islands = mouth.parted(start, half > 0.33 * size, &mut dice);
        }
        Some(mouth)
    }

    /// The land about a point, but no water.
    fn shore_land(&self, p: Vec2) -> &'static Land {
        self.sheet
            .hexes
            .keys()
            .filter(|h| self.water(**h) == Some(false))
            .min_by(|a, b| far(self.centre(**a), p).total_cmp(&far(self.centre(**b), p)))
            .and_then(|h| self.land(*h))
            .unwrap_or_else(|| by_id("greenlands"))
    }

    /// The water of the mouths, before the lines of the coast.
    pub(super) fn draw_mouths(&self, p: &mut dyn Painter, mouths: &[Mouth]) {
        if mouths.is_empty() {
            return;
        }
        let k = self.ways_scale();
        let mut sea = PathOps::new();
        for &at in self.sheet.hexes.keys().filter(|h| self.water(**h) == Some(true)) {
            sea.ops.extend(traced(&self.outline(at)).ops);
            sea.close();
        }
        p.push_clip(&sea, FillRule::Winding);
        for m in mouths {
            for &(far_out, alpha) in OUT {
                let mut path = traced(&m.front(far_out, self.sheet.seed));
                path.close();
                let paint = Paint::solid(WATER.with_alpha(alpha));
                p.fill_path(&path, &paint, FillRule::Winding);
            }
        }
        p.pop_clip();
        for m in mouths {
            for bank in &m.banks {
                p.stroke_path(&traced(bank), &Paint::solid(SHALLOW), &stroke(1.4 * k));
            }
        }
        for m in mouths {
            let mut path = traced(&m.water());
            path.close();
            p.fill_path(&path, &Paint::solid(WATER), FillRule::Winding);
            // The coast as it is drawn is smoother than the land.
            let over = Paint::solid(WATER.with_alpha(0.8));
            let inner = &m.coast[1..(m.coast.len() - 1).max(1)];
            p.stroke_path(&traced(inner), &over, &stroke(1.6 * k));
        }
    }

    /// The lines of the mouths: their banks, their islands, and the last
    /// ripples of the river.
    pub(super) fn mouth_lines(&self, p: &mut dyn Painter, mouths: &[Mouth]) {
        let (k, pen) = (self.ways_scale(), self.signs);
        let mut ripples = PathOps::new();
        for m in mouths {
            for bank in &m.banks {
                // The line of the river turns into that of the coast.
                let (thin, thick) = (0.85 * k, 1.5 * pen);
                let steps = bank.len() - 1;
                for (i, pair) in bank.windows(2).enumerate() {
                    let t = (i as f32 + 0.5) / steps as f32;
                    let t = t * t * (3.0 - 2.0 * t);
                    let paint = Paint::solid(blend(BANK, INK, t));
                    p.stroke_path(&traced(pair), &paint, &stroke(thin + (thick - thin) * t));
                }
            }
            for (lines, color, wide) in
                [(&m.leads, BANK, 0.85 * k), (&m.shores, INK, 1.5 * pen)]
            {
                for line in lines.iter().filter(|l| l.len() > 1) {
                    p.stroke_path(&traced(line), &Paint::solid(color), &stroke(wide));
                }
            }
            let mut dice = Dice::new(self.sheet.seed, &[18, m.seed[0], m.seed[1]]);
            for far_out in [0.75, 1.25, 1.8] {
                let line = m.front(far_out, self.sheet.seed);
                // A stretch of it, off its ends.
                let many = line.len() as f32;
                let from = many * dice.between(0.22, 0.42);
                let to = from + many * dice.between(0.2, 0.36);
                ripples.ops.extend(traced(&line[from as usize..to as usize]).ops);
            }
        }
        p.stroke_path(&ripples, &Paint::solid(BANK.with_alpha(0.5)), &stroke(0.75 * pen));
        for m in mouths {
            for island in &m.islands {
                let mut path = traced(island);
                path.close();
                p.stroke_path(&path, &Paint::solid(SHALLOW), &stroke(1.9 * k));
                p.fill_path(&path, &Paint::solid(m.land.wash), FillRule::Winding);
                p.stroke_path(&path, &Paint::solid(INK), &stroke(0.95 * pen));
            }
        }
    }
}

fn blend(a: Color, b: Color, t: f32) -> Color {
    let c = |a: u8, b: u8| (a as f32 + (b as f32 - a as f32) * t).round() as u8;
    Color::rgb(c(a.r, b.r), c(a.g, b.g), c(a.b, b.b))
}

/// A closed curve through some points.
fn rounded(mut ring: Line) -> Line {
    let step = far(ring[0], ring[1]) * 0.2;
    ring.extend_from_within(..3);
    let (first, last) = (steps(ring[0], ring[1], step), steps(ring[1], ring[2], step));
    let mut ring = smooth(&ring, step);
    ring.truncate(ring.len() - last);
    ring.drain(..first);
    ring
}

impl Mouth {
    /// The shape of its water: down one bank, along the coast and up
    /// the other.
    pub fn water(&self) -> Line {
        // It comes as wide as that of the river, and fills the mouth.
        let [mut ring, mut other] = self.banks.clone();
        let many = ring.len() as f32;
        for (i, (a, b)) in ring.iter_mut().zip(&mut other).enumerate() {
            let t = self.edge * (1.0 - i as f32 / many) / far(*a, *b).max(1e-3);
            (*a, *b) = (mix(*a, *b, t), mix(*b, *a, t));
        }
        let mut coast = self.coast.clone();
        if coast[0] != self.corners[0] {
            coast.reverse();
        }
        ring.extend(coast);
        ring.extend(other.iter().rev());
        ring
    }

    /// The islands of a delta: each a drop with its point upstream,
    /// towards `start`, and water all round it.
    fn parted(&self, start: Vec2, large: bool, dice: &mut Dice) -> Vec<Line> {
        // Where each is across the mouth, how wide it is, how far out
        // its foot is and how far back its point.
        let drops: &[(f32, f32, f32, f32)] = if large && dice.unit() < 0.65 {
            &[(0.42, 0.2, 0.3, 0.42), (-0.4, 0.22, 0.42, 0.48), (0.02, 0.14, 0.8, 0.36)]
        } else {
            &[(0.0, 0.32, 0.45, 0.62)]
        };
        let turned = if dice.unit() < 0.5 { 1.0 } else { -1.0 };
        let water = self.water();
        let mut out: Vec<Line> = Vec::new();
        for &(across, wide, foot, back) in drops {
            let across = (across * turned + dice.between(-0.04, 0.04)) * self.half;
            let foot = on(self.at, self.out, foot * self.half, across);
            let uneven: Vec<f32> = (0..6).map(|_| dice.between(0.85, 1.15)).collect();
            // Smaller, where it would reach a bank.
            out.extend([1.0, 0.8, 0.6].iter().find_map(|&large| {
                let tip = mix(foot, start, back * large);
                let (d, long) = (unit(tip, foot), far(tip, foot));
                let wide = wide * self.half * large;
                let p = |t: f32, side: f32| on(tip, d, t * long, side * wide);
                let ring = rounded(vec![
                    p(0.0, 0.0),
                    p(0.42, 0.5 * uneven[0]),
                    p(0.8 * uneven[1], 1.0),
                    p(1.05, 0.5 * uneven[2]),
                    p(1.08, -0.45 * uneven[3]),
                    p(0.78 * uneven[4], -1.0),
                    p(0.42, -0.5 * uneven[5]),
                ]);
                let clear = ring.iter().all(|q| {
                    let ahead = (q.x - self.at.x) * self.out.x
                        + (q.y - self.at.y) * self.out.y;
                    let by = 0.06 * self.half;
                    (ahead > -0.02 * self.half || ground::inside(&water, *q))
                        && self.banks.iter().flatten().all(|b| far(*b, *q) > by)
                });
                clear.then_some(ring)
            }));
        }
        out
    }

    /// How far its water has got, `by` halves of its width out to sea.
    fn front(&self, by: f32, seed: u64) -> Line {
        let mut dice = Dice::new(seed, &[19, self.seed[0], self.seed[1]]);
        let lean = dice.between(-0.3, 0.3);
        let (a, b) = (dice.between(0.0, 6.0), dice.between(0.05, 0.1));
        let across = unit(self.corners[1], self.corners[0]);
        (0..=24)
            .map(|i| {
                let turn = std::f32::consts::PI * i as f32 / 24.0;
                let uneven = 1.0 + b * (turn * 5.0 + a).sin();
                let side = turn.cos() * self.half * (0.95 + 0.12 * by);
                let ahead = turn.sin().powf(0.8) * by * self.half * uneven;
                let side = side + lean * ahead;
                Vec2::new(
                    self.at.x + across.x * side + self.out.x * ahead,
                    self.at.y + across.y * side + self.out.y * ahead,
                )
            })
            .collect()
    }
}
