//! Hex maps: the land in ink over soft washes of colour.
//!
//! The style is that of the printed regions (`nhc/authoring/region.py`)
//! with colour added. The land is drawn as one: the sides between two
//! lands wander, the coasts and the ways run on from hex to hex, and the
//! signs stand clear of the ways and of the places. Under them each land
//! has the ground of its own (`texture`). The same code draws
//! the overland map and, larger and finer, the flower of one hex.

pub mod land;
pub mod looks;
pub mod marks;
pub mod mouths;
pub mod rivers;
pub mod sheet;
pub mod texture;

use std::collections::BTreeMap;

use crate::painter::canvas::{Canvas2DCtx, CanvasPainter};
use crate::painter::ground::{self, blots};
use crate::painter::water::{self, Hand, Near};
use crate::painter::{
    Color, FillRule, Paint, Painter, PathOps, Rect, SkiaPainter, Transform, Vec2,
};

use land::{by_id, stroke, Dice, Land, Pen, Sign, FAINT, INK};
use sheet::{Kind, Sheet};

/// The marks of what is as large as its hex.
const GREAT: &[&str] = &["volcano", "crater"];
const ROOT3: f32 = 1.732_050_8;
const PAPER: Color = Color::rgb(0xf1, 0xe8, 0xd3);
const FOG: Color = Color::rgb(0xd9, 0xcf, 0xb9);
const ROAD: Color = Color::rgb(0x6b, 0x4a, 0x2e);
/// The six neighbours: north, and on with the clock.
const SIDES: [(i32, i32); 6] = [(0, -1), (1, -1), (1, 0), (0, 1), (-1, 1), (-1, 0)];
/// The corners of a hex, from the east on with the clock: in half
/// sizes across, and in halves of its height down.
const CORNERS: [(i32, i32); 6] = [(2, 0), (1, 1), (-1, 1), (-2, 0), (-1, -1), (1, -1)];

type At = (i32, i32);
type Line = Vec<Vec2>;

/// Which part of the map to draw.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Layer {
    Land,
    Fog,
}

impl Layer {
    pub fn by_name(name: &str) -> Result<Layer, String> {
        match name {
            "land" => Ok(Layer::Land),
            "fog" => Ok(Layer::Fog),
            _ => Err(format!("hex maps have no layer {name:?}")),
        }
    }
}

fn far(a: Vec2, b: Vec2) -> f32 {
    (a.x - b.x).hypot(a.y - b.y)
}

fn mix(a: Vec2, b: Vec2, t: f32) -> Vec2 {
    Vec2::new(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t)
}

fn traced(line: &[Vec2]) -> PathOps {
    let mut path = PathOps::with_capacity(line.len());
    if let Some((first, rest)) = line.split_first() {
        path.move_to(*first);
        for &p in rest {
            path.line_to(p);
        }
    }
    path
}

/// In how many steps a curve goes from one point to the next.
fn steps(a: Vec2, b: Vec2, step: f32) -> usize {
    (far(a, b) / step).ceil().clamp(1.0, 24.0) as usize
}

/// A curve through the points (Catmull-Rom), in short steps.
fn smooth(points: &[Vec2], step: f32) -> Line {
    let n = points.len();
    if n < 3 {
        return points.to_vec();
    }
    let mut out = vec![points[0]];
    for i in 0..n - 1 {
        let (b, c) = (points[i], points[i + 1]);
        let a = points[i.saturating_sub(1)];
        let d = points[(i + 2).min(n - 1)];
        let steps = steps(b, c, step);
        for s in 1..=steps {
            let t = s as f32 / steps as f32;
            let on = |a: f32, b: f32, c: f32, d: f32| {
                b + 0.5
                    * t
                    * (c - a
                        + t * (2.0 * a - 5.0 * b + 4.0 * c - d
                            + t * (3.0 * (b - c) + d - a)))
            };
            out.push(Vec2::new(on(a.x, b.x, c.x, d.x), on(a.y, b.y, c.y, d.y)));
        }
    }
    out
}

/// Lines that end where others start, made one.
fn joined(mut lines: Vec<Line>) -> Vec<Line> {
    lines.retain(|l| l.len() > 1);
    let mut out: Vec<Line> = Vec::new();
    while let Some(mut line) = lines.pop() {
        for _ in 0..2 {
            while let Some(i) = lines.iter().position(|l| {
                let end = *line.last().unwrap();
                l[0] == end || *l.last().unwrap() == end
            }) {
                let mut next = lines.swap_remove(i);
                if next[0] != *line.last().unwrap() {
                    next.reverse();
                }
                line.extend_from_slice(&next[1..]);
            }
            line.reverse();
        }
        out.push(line);
    }
    out
}

/// A line cut in dashes.
fn dashes(line: &[Vec2], on: f32, off: f32) -> PathOps {
    let mut path = PathOps::new();
    let (mut drawing, mut left) = (true, on);
    let Some(&first) = line.first() else { return path };
    path.move_to(first);
    for pair in line.windows(2) {
        let long = far(pair[0], pair[1]);
        let mut done = 0.0;
        while long - done > left {
            done += left;
            let p = mix(pair[0], pair[1], done / long);
            if drawing {
                path.line_to(p);
            } else {
                path.move_to(p);
            }
            drawing = !drawing;
            left = if drawing { on } else { off };
        }
        left -= long - done;
        if drawing {
            path.line_to(pair[1]);
        }
    }
    path
}

/// How far out the lines along a coast are, and how pale the water is
/// within them.
const SHORE: &[(f32, f32)] = &[(35.0, 0.12), (23.0, 0.28), (12.5, 0.48)];
/// A coast breaks off now and then, but never for long.
const COAST: Hand = Hand { on: (10.0, 46.0), off: (1.5, 4.5), gaps: 0.45 };

/// Where land is tilled near these, and how many fields they have.
const TILLERS: &[(&str, usize)] = &[
    ("city", 3), ("village", 3), ("community", 2), ("farm", 2),
    ("mansion", 2), ("cottage", 1), ("windmill", 2), ("watermill", 1),
    ("orchard", 1), ("vineyard", 1),
];
const TILLED: &[&str] = &["greenlands", "hills", "drylands", "forest"];

/// A field: where it lies, how it is turned and what grows on it.
struct Field {
    at: Vec2,
    turn: f32,
    crop: Color,
}

struct Map<'a> {
    sheet: &'a Sheet,
    /// How large the signs and the marks are.
    signs: f32,
    marks: f32,
}

impl<'a> Map<'a> {
    fn new(sheet: &'a Sheet) -> Map<'a> {
        let k = sheet.size / 40.0;
        let (signs, marks) = match sheet.kind {
            Kind::World => (k, k * 1.35),
            // The flower is seen from nearer: smaller signs, and more.
            Kind::Flower => (k * 0.72, k * 1.1),
        };
        Map { sheet, signs, marks }
    }

    /// How wide the lines between the hexes are.
    fn grid(&self) -> f32 {
        if self.sheet.kind == Kind::Flower { 0.9 } else { 0.65 }
    }

    fn centre(&self, (q, r): At) -> Vec2 {
        let (q, r, s) = (q as f32, r as f32, self.sheet.size);
        Vec2::new(
            self.sheet.origin.0 + s * 1.5 * q,
            self.sheet.origin.1 + s * ROOT3 * (q / 2.0 + r),
        )
    }

    fn land(&self, at: At) -> Option<&'static Land> {
        self.sheet.hexes.get(&at).map(|h| by_id(&h.land))
    }

    fn water(&self, at: At) -> Option<bool> {
        self.land(at).map(|l| l.id == "water")
    }

    fn ring(&self, at: At) -> PathOps {
        let c = self.centre(at);
        let s = self.sheet.size;
        let corners: Line = CORNERS
            .iter()
            .map(|&(x, y)| {
                Vec2::new(c.x + s * x as f32 / 2.0, c.y + s * ROOT3 / 2.0 * y as f32)
            })
            .collect();
        let mut path = traced(&corners);
        path.close();
        path
    }

    /// A corner between hexes, moved a little: the same point for the
    /// three of them.
    fn corner(&self, (q, r): At, n: usize) -> Vec2 {
        let (x, y) = CORNERS[n % 6];
        let (x, y) = (3 * q + x, q + 2 * r + y);
        let mut dice = Dice::new(self.sheet.seed, &[1, x, y]);
        let (s, by) = (self.sheet.size, 0.09);
        Vec2::new(
            self.sheet.origin.0 + s * (x as f32 / 2.0 + dice.between(-by, by)),
            self.sheet.origin.1
                + s * (y as f32 * ROOT3 / 2.0 + dice.between(-by, by)),
        )
    }

    /// The side of a hex, which wanders; the same for both its hexes.
    fn side(&self, at: At, side: usize) -> Line {
        if side >= 3 {
            let (q, r) = SIDES[side];
            let mut line = self.side((at.0 + q, at.1 + r), side - 3);
            line.reverse();
            return line;
        }
        let mut line =
            vec![self.corner(at, side + 4), self.corner(at, side + 5)];
        let mut dice =
            Dice::new(self.sheet.seed, &[2, at.0, at.1, side as i32]);
        let halvings = if self.sheet.kind == Kind::Flower { 4 } else { 3 };
        for _ in 0..halvings {
            let mut finer = vec![line[0]];
            for pair in line.windows(2) {
                let by = dice.between(-0.17, 0.17);
                let (dx, dy) = (pair[1].x - pair[0].x, pair[1].y - pair[0].y);
                let half = mix(pair[0], pair[1], 0.5);
                finer.push(Vec2::new(half.x - dy * by, half.y + dx * by));
                finer.push(pair[1]);
            }
            line = finer;
        }
        line
    }

    /// A hex as it is drawn, with its wandering sides.
    fn outline(&self, at: At) -> Line {
        let mut ring: Line = Vec::new();
        for side in 0..6 {
            let line = self.side(at, side);
            ring.extend_from_slice(&line[..line.len() - 1]);
        }
        ring
    }

    /// Where a way crosses a side: where the coast goes, too, so that
    /// a river meets the sea.
    fn crossing(&self, at: At, side: usize) -> Vec2 {
        let line = self.side(at, side);
        line[line.len() / 2]
    }

    /// The middle lines of the rivers, or of the roads.
    fn ways(&self, river: bool) -> Vec<Line> {
        if river {
            return self.rivers().into_iter().map(|r| r.line).collect();
        }
        let size = self.sheet.size;
        let flower = self.sheet.kind == Kind::Flower;
        let banks = self.banks();
        let mut lines = Vec::new();
        for way in self.sheet.ways.iter().filter(|w| !w.river) {
            let (middle, step) = if flower {
                (self.centre((0, 0)), size)
            } else {
                (self.centre(way.at), size / 5.0)
            };
            let edge = |side: usize| self.road_crossing(way.at, side);
            // Beside the river, on its left bank.
            let beside = |at: At, off: f32| {
                banks.get(&at).map(|(p, left)| {
                    Vec2::new(p.x + left.x * off * size, p.y + left.y * off * size)
                })
            };
            let mut dice = Dice::new(
                self.sheet.seed,
                &[3, way.at.0, way.at.1, 0, way.through.len() as i32],
            );
            let settled = self
                .sheet
                .hexes
                .get(&way.at)
                .is_some_and(|h| h.feature != "none");
            let last = way.through.len().saturating_sub(1);
            let mut inner: Line = Vec::new();
            for (i, &(q, r)) in way.through.iter().enumerate() {
                let ends = (i == 0 && way.entry.is_none())
                    || (i == last && way.exit.is_none());
                // On the overland map a place stands in the middle of
                // its hex, and a road that ends there goes to it.
                if ends && !flower && settled {
                    inner.push(middle);
                    continue;
                }
                if let (true, Some(p)) = (flower && !ends, beside((q, r), 0.36)) {
                    inner.push(p);
                    continue;
                }
                let by = if ends { 0.0 } else { 0.3 * step };
                inner.push(Vec2::new(
                    middle.x + step * 1.5 * q as f32 + dice.between(-by, by),
                    middle.y
                        + step * ROOT3 * (q as f32 / 2.0 + r as f32)
                        + dice.between(-by, by),
                ));
            }
            if inner.is_empty() {
                let by = if settled { 0.0 } else { 0.2 * size };
                inner.push(Vec2::new(
                    middle.x + dice.between(-by, by),
                    middle.y + dice.between(-by, by),
                ));
            }
            // The overland map is too small for every bend.
            if !flower && way.entry.is_some() && way.exit.is_some() {
                let n = inner.len() as f32;
                let (x, y) = inner
                    .iter()
                    .fold((0.0, 0.0), |(x, y), p| (x + p.x / n, y + p.y / n));
                inner = vec![beside(way.at, 0.36).unwrap_or(Vec2::new(x, y))];
            } else if !flower {
                let end = if way.entry.is_none() { 0 } else { inner.len() - 1 };
                inner = vec![inner[end]];
            }
            // Points too near an end would make a kink.
            let ends: Line =
                way.entry.iter().chain(&way.exit).map(|&s| edge(s)).collect();
            let near = if flower { 0.6 } else { 0.25 } * size;
            let keep = |p: &Vec2| ends.iter().all(|e| far(*p, *e) > near);
            if ends.len() > 1 || inner.iter().any(keep) {
                inner.retain(keep);
            }
            let mut line: Line = way.entry.iter().map(|&s| edge(s)).collect();
            line.extend(inner);
            line.extend(way.exit.iter().map(|&s| edge(s)));
            lines.push(line);
        }
        joined(lines)
            .iter()
            .map(|l| smooth(l, size * 0.09))
            .collect()
    }

    fn draw_land(&self, p: &mut dyn Painter) {
        let sheet = self.sheet;
        p.fill_rect(
            Rect::new(0.0, 0.0, sheet.width, sheet.height),
            &Paint::solid(PAPER),
        );
        let coasts = self.washes(p);
        texture::Ground::new(self).draw(p);
        for &at in sheet.hexes.keys() {
            p.stroke_path(
                &self.ring(at),
                &Paint::solid(INK.with_alpha(0.16)),
                &stroke(self.grid()),
            );
        }
        let k = self.signs;
        let (mut rivers, roads) = (self.rivers(), self.ways(false));
        let courses: Vec<Line> = rivers.iter().map(|r| r.line.clone()).collect();
        let mut coasts = coasts;
        let mut mouths = self.mouths(&mut rivers, &mut coasts);
        let mut banks = self.bank_lines(&rivers);
        self.lead(&mut banks, &mut mouths);
        self.draw_rivers(p, &rivers, &banks);
        self.draw_mouths(p, &mouths);
        let mut lines = [PathOps::new(), PathOps::new()];
        for (n, shore) in coasts.iter().enumerate() {
            let mut dice = Dice::new(sheet.seed, &[15, n as i32]);
            water::broken(&mut lines, shore, &COAST, k, &mut dice);
        }
        water::ink(p, &lines, INK, (1.1 * k, 1.8 * k));
        self.mouth_lines(p, &mouths);
        let rivers = courses;
        let wide = self.ways_scale();
        let bridges = self.bridges(&rivers, &roads);
        for road in &roads {
            p.stroke_path(
                &traced(road),
                &Paint::solid(PAPER.with_alpha(0.85)),
                &stroke(3.8 * wide),
            );
            for part in self.off_bridges(road, &bridges) {
                p.stroke_path(
                    &dashes(&part, 5.0 * wide, 3.8 * wide),
                    &Paint::solid(ROAD),
                    &stroke(1.7 * wide),
                );
            }
        }
        for &(at, along) in &bridges {
            self.bridge(p, at, along, wide);
        }
        // Nothing stands in a mouth, nor in the water that comes out.
        let mut wet = rivers.clone();
        wet.extend(mouths.iter().map(|m| {
            let out = Vec2::new(m.at.x + m.out.x * m.half, m.at.y + m.out.y * m.half);
            vec![m.corners[0], m.at, m.corners[1], out]
        }));
        // Nor before a bridge.
        wet.extend(bridges.iter().map(|&(at, d)| {
            let on = |a: f32, b: f32| Vec2::new(
                at.x + (a * d.x - b * d.y) * wide, at.y + (a * d.y + b * d.x) * wide);
            vec![on(-7.5, -4.5), on(7.5, -4.5), on(7.5, 4.5), on(-7.5, 4.5)]
        }));
        self.signs(p, &wet, &roads);
        self.places(p, &rivers, &roads);
    }

    /// Where the roads go over the rivers, and which way.
    fn bridges(&self, rivers: &[Line], roads: &[Line]) -> Vec<(Vec2, Vec2)> {
        let mut out: Vec<(Vec2, Vec2)> = Vec::new();
        for road in roads.iter().flat_map(|l| l.windows(2)) {
            for river in rivers.iter().flat_map(|l| l.windows(2)) {
                let (a, b) = (road[0], river[0]);
                let (dx, dy) = (road[1].x - a.x, road[1].y - a.y);
                let (ex, ey) = (river[1].x - b.x, river[1].y - b.y);
                let (long, wide) = (dx.hypot(dy), ex.hypot(ey));
                let turn = dx * ey - dy * ex;
                // Side by side they do not cross.
                if turn.abs() <= 0.2 * long * wide {
                    continue;
                }
                let t = ((b.x - a.x) * ey - (b.y - a.y) * ex) / turn;
                let u = ((b.x - a.x) * dy - (b.y - a.y) * dx) / turn;
                if !(0.0..=1.0).contains(&t) || !(0.0..=1.0).contains(&u) {
                    continue;
                }
                let at = mix(a, road[1], t);
                if out.iter().all(|(p, _)| far(*p, at) > self.sheet.size * 0.4) {
                    out.push((at, Vec2::new(dx / long, dy / long)));
                }
            }
        }
        out
    }

    /// A road from its ends to the bridges, and between them: a dash
    /// begins where it comes off the planks.
    fn off_bridges(&self, road: &Line, bridges: &[(Vec2, Vec2)]) -> Vec<Line> {
        let wide = self.ways_scale();
        let even = water::even(road, wide);
        let on = |p: &Vec2| bridges.iter().any(|(at, _)| far(*at, *p) < 8.5 * wide);
        let first = even.iter().position(|p| on(p));
        even.split(on)
            .filter(|part| part.len() > 2)
            .map(|part| {
                let mut part = part.to_vec();
                // The first is drawn from the bridge back to its start.
                if first.is_some_and(|n| n > 0 && part[0] == even[0]) {
                    part.reverse();
                }
                part
            })
            .collect()
    }

    fn bridge(&self, p: &mut dyn Painter, at: Vec2, along: Vec2, k: f32) {
        let on = |a: f32, b: f32| {
            Vec2::new(
                at.x + (a * along.x - b * along.y) * k,
                at.y + (a * along.y + b * along.x) * k,
            )
        };
        let mut deck = traced(&[on(-6., -3.), on(6., -3.), on(6., 3.), on(-6., 3.)]);
        deck.close();
        p.fill_path(
            &deck,
            &Paint::solid(Color::rgb(0xc9, 0xa8, 0x78)),
            FillRule::Winding,
        );
        let ink = Paint::solid(INK);
        for x in [-3.0, 0.0, 3.0] {
            p.stroke_path(&traced(&[on(x, -3.), on(x, 3.)]), &ink, &stroke(0.5 * k));
        }
        for y in [-3.2f32, 3.2] {
            let out = y.signum() * 1.6;
            let rail = [on(-7.5, y + out), on(-6., y), on(6., y), on(7.5, y + out)];
            p.stroke_path(&traced(&rail), &ink, &stroke(1.2 * k));
        }
    }

    /// The fields about a hex where people live, off the ways.
    fn fields(&self, at: At, ways: &[Vec2]) -> Vec<Field> {
        let Some((name, large)) = self.mark(at) else { return Vec::new() };
        let many = TILLERS.iter().find(|(id, _)| *id == name).map_or(0, |t| t.1);
        if many == 0 || !TILLED.contains(&self.land(at).unwrap().id) {
            return Vec::new();
        }
        let (c, size, k) = (self.centre(at), self.sheet.size, self.signs);
        let mut dice = Dice::new(self.sheet.seed, &[8, at.0, at.1]);
        let crops = [(0xe6, 0xcd, 0x7d), (0xb9, 0xc9, 0x82), (0xcd, 0xb0, 0x86)];
        let first = dice.between(0.0, 6.0);
        let reach = (15.0 * large + 5.0 * k).max(size * 0.6).min(size * 0.7);
        let mut out: Vec<Field> = Vec::new();
        for n in 0..12 {
            let a = first + n as f32 * 2.4 + dice.between(-0.2, 0.2);
            let spot = Vec2::new(c.x + reach * a.cos(), c.y + reach * a.sin());
            if out.len() < many
                && ways.iter().all(|w| far(*w, spot) > 10.0 * k)
                && out.iter().all(|f| far(f.at, spot) > 15.0 * k)
            {
                let (r, g, b) = crops[(dice.unit() * 3.0) as usize % 3];
                out.push(Field {
                    at: spot,
                    turn: dice.between(-0.5, 0.5),
                    crop: Color::rgb(r, g, b),
                });
            }
        }
        out
    }

    fn field(&self, p: &mut dyn Painter, field: &Field) {
        let k = self.signs;
        let (sin, cos) = field.turn.sin_cos();
        let on = |a: f32, b: f32| {
            Vec2::new(
                field.at.x + (a * cos - b * sin) * k,
                field.at.y + (a * sin + b * cos) * k,
            )
        };
        let mut plot =
            traced(&[on(-5., -4.), on(7., -4.), on(5., 4.), on(-7., 4.)]);
        plot.close();
        p.fill_path(&plot, &Paint::solid(field.crop), FillRule::Winding);
        let ink = Paint::solid(FAINT);
        for y in [-2.0, 0.0, 2.0] {
            let lean = -y / 4.0;
            let row = [on(lean - 5.0, y), on(lean + 5.0, y)];
            p.stroke_path(&traced(&row), &ink, &stroke(0.5 * k));
        }
        p.stroke_path(&plot, &ink, &stroke(0.8 * k));
    }

    /// Whether the mark of a hex has its left to the right.
    fn mirrored(&self, at: At) -> bool {
        Dice::new(self.sheet.seed, &[9, at.0, at.1]).unit() < 0.5
    }

    /// The colours of the land, and the coasts between them.
    /// The sides between water and land, joined.
    fn coasts(&self) -> Vec<Line> {
        let mut coasts = Vec::new();
        for &at in self.sheet.hexes.keys() {
            for side in 0..3 {
                let next = (at.0 + SIDES[side].0, at.1 + SIDES[side].1);
                if let (Some(a), Some(b)) = (self.water(at), self.water(next)) {
                    if a != b {
                        coasts.push(self.side(at, side));
                    }
                }
            }
        }
        let step = self.sheet.size * 0.06;
        joined(coasts).iter().map(|l| smooth(l, step)).collect()
    }

    fn washes(&self, p: &mut dyn Painter) -> Vec<Line> {
        let sheet = self.sheet;
        let k = sheet.size / 40.0;
        let mut borders = Vec::new();
        for (&at, _) in &sheet.hexes {
            for side in 0..3 {
                let next = (at.0 + SIDES[side].0, at.1 + SIDES[side].1);
                match (self.land(at), self.land(next)) {
                    (Some(a), Some(b)) if a.id != b.id => {
                        if a.id != "water" && b.id != "water" {
                            borders.push(self.side(at, side));
                        }
                    }
                    _ => {}
                }
            }
        }
        let coasts = self.coasts();
        for water in [true, false] {
            for &at in sheet.hexes.keys() {
                if self.water(at) != Some(water) {
                    continue;
                }
                let mut path = traced(&self.outline(at));
                path.close();
                let paint = Paint::solid(self.land(at).unwrap().wash);
                p.fill_path(&path, &paint, FillRule::Winding);
                // And over the seam with the next.
                p.stroke_path(&path, &paint, &stroke(0.9 * k));
            }
            if water {
                // Only on the water: a coast may end at the rim.
                let mut sea = PathOps::new();
                for &at in sheet.hexes.keys().filter(|h| self.water(**h) == Some(true)) {
                    sea.ops.extend(traced(&self.outline(at)).ops);
                    sea.close();
                }
                if !coasts.is_empty() {
                    p.push_clip(&sea, FillRule::Winding);
                    water::shallows(
                        p, &coasts, Some(by_id("water").wash), SHORE, k, sheet.seed);
                    p.pop_clip();
                }
            }
        }
        // A wash is not even, and it dries darker at its edge.
        for &at in sheet.hexes.keys() {
            let c = self.centre(at);
            let mut dice = Dice::new(sheet.seed, &[4, at.0, at.1]);
            blots(p, c, sheet.size, &mut dice);
        }
        for border in joined(borders) {
            let path = traced(&border);
            for (wide, alpha) in [(5.0, 0.07), (2.0, 0.12)] {
                p.stroke_path(
                    &path,
                    &Paint::solid(FAINT.with_alpha(alpha)),
                    &stroke(wide * k),
                );
            }
        }
        coasts
    }

    /// The mark of a hex, and how large it is.
    fn mark(&self, at: At) -> Option<(&'static str, f32)> {
        let hex = self.sheet.hexes.get(&at)?;
        let named = |name: &str| {
            marks::MARKS.iter().find(|(id, _)| *id == name).map(|(id, _)| *id)
        };
        named(&hex.feature)
            .map(|m| (m, self.marks * if GREAT.contains(&m) { 1.4 } else { 1.0 }))
            .or_else(|| named(&hex.minor).map(|m| (m, self.marks * 0.8)))
    }

    /// The signs of a hex: those of its land, but on a field of barrows.
    fn signs_of(&self, at: At) -> &'static [(Sign, usize)] {
        match self.mark(at) {
            Some(("barrow_field", _)) => &[(Sign::Mound, 5), (Sign::Tuft, 4)],
            // Little grows near the fire, and nothing where a star fell.
            Some(("volcano", _)) => &[(Sign::Mountain, 2), (Sign::Crack, 4), (Sign::Dots, 2)],
            Some(("crater", _)) => &[(Sign::Crack, 4), (Sign::Dots, 4)],
            Some(("lava_field", _)) => &[(Sign::Crack, 6), (Sign::DeadTree, 1)],
            _ => self.land(at).unwrap().signs,
        }
    }

    fn signs(&self, p: &mut dyn Painter, rivers: &[Line], roads: &[Line]) {
        let (size, k) = (self.sheet.size, self.signs);
        // What to keep clear of, by the hexes it is near.
        let mut clear: BTreeMap<At, Vec<(Vec2, f32)>> = BTreeMap::new();
        for &at in self.sheet.hexes.keys() {
            if let Some((_, large)) = self.mark(at) {
                clear.entry(at).or_default().push((self.centre(at), 15.0 * large));
            }
        }
        let ways: Vec<Vec2> = rivers.iter().chain(roads).flatten().copied().collect();
        for &at in self.sheet.hexes.keys() {
            for field in self.fields(at, &ways) {
                self.field(p, &field);
                clear.entry(at).or_default().push((field.at, 9.0 * k));
            }
        }
        let coasts = Near::new(
            self.coasts().iter().flat_map(|l| water::even(l, 3.0 * k)),
            14.0 * k,
        );
        let mut standing: Vec<(Vec2, Sign, &Land, f32, i32)> = Vec::new();
        for &at in self.sheet.hexes.keys() {
            let land = self.land(at).unwrap();
            let c = self.centre(at);
            let near: Vec<(Vec2, f32)> = ways
                .iter()
                .filter(|w| far(**w, c) < size * 1.2)
                .map(|w| (*w, 9.0 * k))
                .chain(clear.get(&at).into_iter().flatten().copied())
                .collect();
            let mut dice = Dice::new(self.sheet.seed, &[5, at.0, at.1]);
            // A larger hex holds more signs of the same size.
            let more = (size / 40.0 / k).powi(2) * 0.92;
            // Woods of firs, woods of both, and woods with neither.
            let firs = match dice.unit() {
                _ if land.id != "forest" => 0.0,
                u if u < 0.25 => 1.0,
                u if u < 0.5 => 0.45,
                _ => 0.0,
            };
            let mut wanted: Vec<Sign> = Vec::new();
            for &(sign, many) in self.signs_of(at) {
                if many == 0 && dice.unit() > 0.3 {
                    continue;
                }
                let many = (many as f32 * more).round().max(1.0) as usize;
                for _ in 0..many {
                    let fir = firs > 0.0 && dice.unit() < firs;
                    wanted.push(if fir { Sign::Fir } else { sign });
                }
            }
            // Shuffled: a crowded hex should not run out of one kind.
            for i in (1..wanted.len()).rev() {
                wanted.swap(i, (dice.unit() * (i + 1) as f32) as usize);
            }
            let usual = Dice::new(self.sheet.seed, &[10, at.0, at.1]).unit();
            let mut placed: Vec<Vec2> = Vec::new();
            let mut tries = wanted.len() * 25;
            while placed.len() < wanted.len() && tries > 0 {
                tries -= 1;
                let (dx, dy) = (dice.between(-0.85, 0.85), dice.between(-0.72, 0.8));
                if dx.abs() * ROOT3 + dy.abs() > 1.55 {
                    continue;
                }
                let at = Vec2::new(c.x + dx * size, c.y + dy * size);
                let n = placed.len();
                let sign = wanted[n];
                let body = Vec2::new(at.x, at.y - 4.0 * k);
                // A peak is tall, and would hide what is behind it.
                let tall =
                    matches!(sign, Sign::Mountain | Sign::IcePeak | Sign::Mesa);
                let top = Vec2::new(at.x, at.y - if tall { 13.0 } else { 4.0 } * k);
                // Waves do not run up on the land.
                let ashore = sign == Sign::Wave && coasts.within(at, 13.0 * k);
                if ashore
                    || placed.iter().any(|p| far(*p, at) < land.apart * k)
                    || near
                        .iter()
                        .any(|(p, by)| far(*p, body) < *by || far(*p, top) < *by)
                {
                    continue;
                }
                placed.push(at);
                standing.push((at, sign, land, usual, n as i32));
            }
        }
        // What is further north stands behind.
        standing.sort_by(|a, b| a.0.y.total_cmp(&b.0.y));
        for (at, sign, land, usual, n) in standing {
            let mut dice = Dice::new(
                self.sheet.seed,
                &[6, at.x as i32, at.y as i32, n],
            );
            Pen { to: &mut *p, x: at.x, y: at.y, k }
                .sign(sign, land.tint, usual, &mut dice);
        }
    }

    fn places(&self, p: &mut dyn Painter, rivers: &[Line], roads: &[Line]) {
        for &at in self.sheet.hexes.keys() {
            let Some((name, k)) = self.mark(at) else { continue };
            let c = self.centre(at);
            let flip = self.mirrored(at);
            let look = Dice::new(self.sheet.seed, &[10, at.0, at.1]).unit();
            let look = (look * marks::looks(name) as f32) as usize;
            let land = self.land(at).unwrap();
            let ground = land.wash;
            // On paler ground, unless a way would fade with it.
            let crossed =
                rivers.iter().chain(roads).flatten().any(|w| far(*w, c) < 15.0 * k);
            let pale = if crossed { &[][..] } else { &[(15.0, 0.45), (12.5, 0.6)] };
            for &(r, alpha) in pale {
                p.fill_circle(c.x, c.y - k, r * k, &Paint::solid(ground.with_alpha(alpha)));
            }
            for (tone, d) in marks::mark(name, look).unwrap_or(&[]) {
                let path = marks::path(d, c.x, c.y, k, flip);
                if let Some(color) = tone.on(land) {
                    p.fill_path(&path, &Paint::solid(color), FillRule::Winding);
                }
                p.stroke_path(&path, &Paint::solid(INK), &stroke(0.9 * k));
            }
        }
    }

    fn draw_fog(&self, p: &mut dyn Painter) {
        let sheet = self.sheet;
        p.fill_rect(
            Rect::new(0.0, 0.0, sheet.width, sheet.height),
            &Paint::solid(FOG),
        );
        texture::fog(self, p);
        let (size, k) = (sheet.size, self.signs);
        for &at in sheet.hexes.keys() {
            p.stroke_path(
                &self.ring(at),
                &Paint::solid(FAINT.with_alpha(0.22)),
                &stroke(self.grid()),
            );
        }
        let many = if sheet.kind == Kind::Flower { 4 } else { 2 };
        let mut clouds: Vec<(Vec2, f32, Dice)> = Vec::new();
        for &at in sheet.hexes.keys() {
            let c = self.centre(at);
            for n in 0..many {
                let mut dice = Dice::new(sheet.seed, &[7, at.0, at.1, n]);
                let place = Vec2::new(
                    c.x + size * dice.between(-0.7, 0.7),
                    c.y + size * dice.between(-0.6, 0.8),
                );
                // Clouds go in banks, with open sky between.
                let bank = (place.x / (size * 3.1)).sin()
                    + (place.y / (size * 1.7) + place.x / (size * 6.0)).sin();
                let large = 0.95 + 0.35 * bank + dice.between(-0.25, 0.25);
                if large > 0.55 {
                    clouds.push((place, large, dice));
                }
            }
        }
        clouds.sort_by(|a, b| a.0.y.total_cmp(&b.0.y));
        let (fill, line) =
            (Color::rgb(0xe6, 0xde, 0xcb), Color::rgb(0xb5, 0xa8, 0x8f));
        for (at, large, mut dice) in clouds {
            Pen { to: &mut *p, x: at.x, y: at.y, k: k * large }
                .cloud(&mut dice, fill, line);
        }
    }
}

/// Draw one layer of a sheet.
pub fn draw(sheet: &Sheet, layer: Layer, painter: &mut dyn Painter) {
    let map = Map::new(sheet);
    match layer {
        Layer::Land => map.draw_land(painter),
        Layer::Fog => map.draw_fog(painter),
    }
}

/// Draw one layer of a sheet on a browser canvas, which the caller has
/// made `view * scale` large.
pub fn hexmap_to_canvas<C: Canvas2DCtx>(
    text: &str,
    scale: f32,
    layer: &str,
    ctx: &C,
) -> Result<(u32, u32), String> {
    let sheet = Sheet::parse(text)?;
    let layer = Layer::by_name(layer)?;
    let (w, h) = pixels(&sheet, scale);
    let mut painter = CanvasPainter::new(ctx, w, h);
    painter.push_transform(Transform::scale(scale, scale));
    draw(&sheet, layer, &mut painter);
    painter.pop_transform();
    Ok((w, h))
}

/// Draw one layer of a sheet as a PNG.
pub fn hexmap_to_png(text: &str, scale: f32, layer: &str) -> Result<Vec<u8>, String> {
    let sheet = Sheet::parse(text)?;
    let layer = Layer::by_name(layer)?;
    let (w, h) = pixels(&sheet, scale);
    let mut pixmap = tiny_skia::Pixmap::new(w, h)
        .ok_or_else(|| format!("a picture cannot be {w} by {h}"))?;
    let mut painter = SkiaPainter::with_transform(
        &mut pixmap,
        tiny_skia::Transform::from_scale(scale, scale),
    );
    draw(&sheet, layer, &mut painter);
    drop(painter);
    pixmap.encode_png().map_err(|e| e.to_string())
}

fn pixels(sheet: &Sheet, scale: f32) -> (u32, u32) {
    (
        (sheet.width * scale).ceil().max(0.0) as u32,
        (sheet.height * scale).ceil().max(0.0) as u32,
    )
}

#[cfg(test)]
mod tests;
