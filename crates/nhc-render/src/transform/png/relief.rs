//! Carved and heaped stone that stands up from the ground.
//!
//! The other props are flat: seen straight from above. These lean a
//! little to the north, as on old maps, so that their sides are seen
//! under their tops, and they throw a shade. North stays north when a
//! thing is turned: what turns is its plan, not the light on it.
//!
//! Plans are in tiles about the middle of the square, the front to the
//! south; `z` is a height, in tiles too.

use super::props::{GLOW, INK};
use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOps, Stroke,
    Vec2,
};

const CELL: f32 = 32.0;
const STONE: Color = Color::rgba(0xBE, 0xB8, 0xAC, 1.0);
const SAND: Color = Color::rgba(0xCC, 0xBE, 0xA2, 1.0);
const SLATE: Color = Color::rgba(0x6E, 0x74, 0x7C, 1.0);
const GREENISH: Color = Color::rgba(0xA2, 0xAC, 0x98, 1.0);
const PITCH: Color = Color::rgba(0x1C, 0x19, 0x18, 1.0);
const SHADE: Color = Color::rgba(0x20, 0x1C, 0x18, 0.26);
const LICHEN: Color = Color::rgba(0x92, 0xA4, 0x66, 0.55);

type Plan = Vec<(f32, f32)>;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Relief {
    Toad,
    Figure,
    Guardian,
    Sphere,
    Cube,
    Carved,
    Stacked,
    Taula,
    Naveta,
    Head,
    Torso,
    Hand,
    Foot,
}

pub(super) fn named(name: &str) -> Option<Relief> {
    Some(match name {
        "stone-toad" => Relief::Toad,
        "stone-figure" => Relief::Figure,
        "stone-guardian" => Relief::Guardian,
        "stone-sphere" => Relief::Sphere,
        "black-cube" => Relief::Cube,
        "carved-block" => Relief::Carved,
        "stacked-blocks" => Relief::Stacked,
        "talayotic-table" => Relief::Taula,
        "naveta" => Relief::Naveta,
        "stone-head" => Relief::Head,
        "stone-torso" => Relief::Torso,
        "stone-hand" => Relief::Hand,
        "stone-foot" => Relief::Foot,
        _ => return None,
    })
}

struct Mason<'a> {
    painter: &'a mut dyn Painter,
    x: f32,
    y: f32,
    pen: f32,
    /// Its turn, clockwise: the caller has turned the painter by it.
    sin: f32,
    cos: f32,
    /// What is tall stands so much to the south of the middle, however
    /// it is turned, to be seen over its own square.
    drop: f32,
}

/// Draw one about (`x`, `y`), in pixels, `turn` radians from the south.
pub(super) fn paint(
    kind: Relief, painter: &mut dyn Painter, x: f32, y: f32, turn: f32,
    pen: f32,
) {
    let (sin, cos) = turn.sin_cos();
    let mut m = Mason { painter, x, y, pen, sin, cos, drop: 0.0 };
    match kind {
        Relief::Toad => m.toad(),
        Relief::Figure => m.figure(false),
        Relief::Guardian => m.figure(true),
        Relief::Sphere => m.sphere(),
        Relief::Cube => m.cube(),
        Relief::Carved => m.carved(),
        Relief::Stacked => m.stacked(),
        Relief::Taula => m.taula(),
        Relief::Naveta => m.naveta(),
        Relief::Head => m.head(),
        Relief::Torso => m.torso(),
        Relief::Hand => m.hand(),
        Relief::Foot => m.foot(),
    }
}

fn oval(cx: f32, cy: f32, rx: f32, ry: f32) -> Plan {
    (0..28).map(|i| {
        let a = std::f32::consts::TAU * i as f32 / 28.0;
        (cx + rx * a.cos(), cy + ry * a.sin())
    }).collect()
}

fn slab(cx: f32, cy: f32, rx: f32, ry: f32, turn: f32) -> Plan {
    let (s, c) = turn.sin_cos();
    [(-rx, -ry), (rx, -ry), (rx, ry), (-rx, ry)].iter()
        .map(|(x, y)| (cx + x * c - y * s, cy + x * s + y * c)).collect()
}

/// Lighter over 1, darker under it.
fn lit(c: Color, k: f32) -> Color {
    let f = |v: u8| (f32::from(v) * k).clamp(0.0, 255.0) as u8;
    Color::rgba(f(c.r), f(c.g), f(c.b), c.a)
}

fn area(p: &[(f32, f32)]) -> f32 {
    (0..p.len()).map(|i| {
        let ((ax, ay), (bx, by)) = (p[i], p[(i + 1) % p.len()]);
        ax * by - bx * ay
    }).sum()
}

fn stroke(width: f32) -> Stroke {
    Stroke { width, line_cap: LineCap::Round, line_join: LineJoin::Round }
}

impl Mason<'_> {
    /// A direction of the map, for one who has been turned.
    fn of_map(&self, x: f32, y: f32) -> (f32, f32) {
        (x * self.cos + y * self.sin, y * self.cos - x * self.sin)
    }

    fn at(&self, (x, y): (f32, f32), z: f32) -> Vec2 {
        let (ux, uy) = self.of_map(0.0, self.drop - z);
        Vec2::new(self.x + (x + ux) * CELL, self.y + (y + uy) * CELL)
    }

    fn path(&self, plan: &[(f32, f32)], z: f32) -> PathOps {
        let mut path = PathOps::new();
        for (i, &p) in plan.iter().enumerate() {
            let q = self.at(p, z);
            if i == 0 { path.move_to(q) } else { path.line_to(q) };
        }
        path
    }

    fn fill(&mut self, plan: &[(f32, f32)], z: f32, fill: Color, width: f32) {
        let mut path = self.path(plan, z);
        path.close();
        self.painter.fill_path(&path, &Paint::solid(fill), FillRule::Winding);
        if width > 0.0 {
            self.painter.stroke_path(&path, &Paint::solid(INK),
                                     &stroke(width * self.pen));
        }
    }

    fn line(&mut self, plan: &[(f32, f32)], z: f32, width: f32, ink: Color) {
        let path = self.path(plan, z);
        self.painter.stroke_path(&path, &Paint::solid(ink),
                                 &stroke(width * self.pen));
    }

    /// The shade of something `high`, to the south-east: all in one path,
    /// its pieces wound alike, so that it is even.
    fn shade(&mut self, plan: &[(f32, f32)], high: f32) {
        let (dx, dy) = self.of_map(0.55 * high, 0.22 * high);
        let far: Plan = plan.iter().map(|(x, y)| (x + dx, y + dy)).collect();
        let n = plan.len();
        let mut pieces = vec![plan.to_vec(), far.clone()];
        for i in 0..n {
            let j = (i + 1) % n;
            pieces.push(vec![plan[i], plan[j], far[j], far[i]]);
        }
        let mut path = PathOps::new();
        for mut piece in pieces {
            if area(&piece) < 0.0 {
                piece.reverse();
            }
            for (i, &p) in piece.iter().enumerate() {
                let q = self.at(p, 0.0);
                if i == 0 { path.move_to(q) } else { path.line_to(q) };
            }
            path.close();
        }
        self.painter.fill_path(&path, &Paint::solid(SHADE), FillRule::Winding);
    }

    /// Straight sides from one height to another, and a flat top.
    fn block(&mut self, plan: &[(f32, f32)], (low, high): (f32, f32),
             stone: Color) {
        let mut plan = plan.to_vec();
        if area(&plan) < 0.0 {
            plan.reverse();
        }
        for i in 0..plan.len() {
            let (a, b) = (plan[i], plan[(i + 1) % plan.len()]);
            // Which way that side looks, on the map.
            let (nx, ny) = (b.1 - a.1, a.0 - b.0);
            let far = nx.hypot(ny).max(1e-6);
            let south = (nx * self.sin + ny * self.cos) / far;
            let east = (nx * self.cos - ny * self.sin) / far;
            if south <= 1e-3 {
                continue;
            }
            let mut side = PathOps::new();
            side.move_to(self.at(a, low));
            side.line_to(self.at(b, low));
            side.line_to(self.at(b, high));
            side.line_to(self.at(a, high));
            side.close();
            let tone = lit(stone, 0.68 - 0.16 * east);
            self.painter.fill_path(&side, &Paint::solid(tone),
                                   FillRule::Winding);
            self.painter.stroke_path(&side, &Paint::solid(INK),
                                     &stroke(0.9 * self.pen));
        }
        self.fill(&plan, high, lit(stone, 1.14), 1.1);
    }

    /// A rounded thing: ovals over one another, each (height, half its
    /// width, half its depth) about a point. Drawn first in ink, a
    /// little larger, which leaves an outline about the whole.
    fn round(&mut self, (cx, cy): (f32, f32), profile: &[(f32, f32, f32)],
             stone: Color) {
        let mut rings = Vec::new();
        for pair in profile.windows(2) {
            let ((z0, a0, b0), (z1, a1, b1)) = (pair[0], pair[1]);
            let steps = (((z1 - z0).abs() + (a1 - a0).abs()) * 26.0)
                .ceil().max(1.0) as i32;
            for i in 0..steps {
                let t = i as f32 / steps as f32;
                rings.push((z0 + (z1 - z0) * t, a0 + (a1 - a0) * t,
                            b0 + (b1 - b0) * t));
            }
        }
        rings.extend(profile.last());
        let (low, high) = (rings[0].0, rings[rings.len() - 1].0);
        for &(z, a, b) in &rings {
            let edge = 0.026 * self.pen;
            self.fill(&oval(cx, cy, a + edge, b + edge), z, INK, 0.0);
        }
        for &(z, a, b) in &rings {
            let t = (z - low) / (high - low).max(1e-3);
            self.fill(&oval(cx, cy, a, b), z, lit(stone, 0.70 + 0.32 * t), 0.0);
        }
        // The light comes from the north-west.
        let (lx, ly) = self.of_map(-0.20, -0.10);
        for &(z, a, b) in &rings {
            let t = (z - low) / (high - low).max(1e-3);
            self.fill(&oval(cx + lx * a, cy + ly * b, a * 0.66, b * 0.66), z,
                      lit(stone, 0.84 + 0.36 * t), 0.0);
        }
    }

    fn mound(&mut self, x: f32, y: f32, rx: f32, ry: f32, z: f32, high: f32,
             stone: Color) {
        let profile: Vec<(f32, f32, f32)> = (0..=6).map(|i| {
            let a = std::f32::consts::FRAC_PI_2 * i as f32 / 6.0;
            (z + high * a.sin(), rx * a.cos().max(0.12), ry * a.cos().max(0.12))
        }).collect();
        self.round((x, y), &profile, stone);
    }

    fn toad(&mut self) {
        let base = slab(0.0, 0.04, 0.42, 0.42, 0.0);
        self.shade(&base, 0.42);
        self.block(&base, (0.0, 0.10), STONE);
        let z = 0.10;
        for s in [-1.0, 1.0] {
            self.mound(s * 0.29, 0.26, 0.09, 0.06, z, 0.05, GREENISH);
            self.mound(s * 0.27, -0.06, 0.13, 0.20, z, 0.14, GREENISH);
        }
        self.mound(0.0, -0.02, 0.25, 0.29, z, 0.24, GREENISH);
        self.mound(0.0, 0.20, 0.21, 0.14, z, 0.18, GREENISH);
        // Its wide mouth.
        let grin: Plan = (0..=8).map(|i| {
            let t = i as f32 / 4.0 - 1.0;
            (0.19 * t, 0.33 - 0.09 * t * t)
        }).collect();
        self.line(&grin, z + 0.07, 1.0, INK);
        for s in [-1.0, 1.0] {
            self.mound(s * 0.12, 0.17, 0.065, 0.055, z + 0.15, 0.08, GREENISH);
            self.fill(&oval(s * 0.12, 0.215, 0.030, 0.014), z + 0.18, PITCH, 0.0);
        }
        for (x, y) in [(-0.10, -0.12), (0.07, -0.18), (0.13, -0.04),
                       (-0.03, -0.04), (-0.15, 0.00)] {
            self.fill(&oval(x, y, 0.022, 0.018), z + 0.19,
                      lit(GREENISH, 0.72), 0.0);
        }
    }

    fn figure(&mut self, armed: bool) {
        self.drop = 0.20;
        let y = 0.0;
        let base = if armed {
            slab(0.0, y, 0.36, 0.24, 0.0)
        } else {
            oval(0.0, y, 0.30, 0.22)
        };
        self.shade(&base, 0.95);
        self.block(&base, (0.0, 0.09), STONE);
        let wide = if armed { 0.24 } else { 0.19 };
        self.round((0.0, y - 0.02), &[
            (0.09, 0.20, 0.14), (0.16, 0.17, 0.12), (0.34, 0.14, 0.10),
            (0.48, wide, 0.12), (0.54, wide - 0.03, 0.11), (0.60, 0.07, 0.07),
        ], STONE);
        // Folds of the robe, on the side that faces.
        for x in [-0.09, -0.03, 0.04, 0.10] {
            let (a, b) = (self.at((x, y + 0.09), 0.12),
                          self.at((x * 0.7, y + 0.07), 0.32));
            let mut path = PathOps::new();
            path.move_to(a);
            path.line_to(b);
            self.painter.stroke_path(&path, &Paint::solid(lit(STONE, 0.5)),
                                     &stroke(0.6 * self.pen));
        }
        self.round((0.0, y - 0.01), &[
            (0.60, 0.075, 0.07), (0.66, 0.11, 0.09), (0.74, 0.105, 0.09),
            (0.81, 0.05, 0.05)], STONE);
        if armed {
            // The slit of a helmet, and a sword with its point down.
            self.line(&[(-0.07, y + 0.08), (0.07, y + 0.08)], 0.70, 1.3, PITCH);
            self.line(&[(0.0, y + 0.08), (0.0, y + 0.08 + 0.09)], 0.72, 0.8,
                      PITCH);
            for (width, ink) in [(3.4, INK), (1.8, lit(STONE, 1.2))] {
                self.line(&[(0.0, y - 0.13), (0.0, y + 0.18)], 0.30, width, ink);
                self.line(&[(-0.08, y - 0.06), (0.08, y - 0.06)], 0.30, width,
                          ink);
            }
        } else {
            // No face under the hood; its hands, joined.
            self.fill(&oval(0.0, y + 0.055, 0.060, 0.062), 0.70, PITCH, 0.0);
            self.fill(&oval(0.0, y + 0.10, 0.055, 0.035), 0.38,
                      lit(STONE, 1.15), 0.7);
        }
    }

    fn sphere(&mut self) {
        let base = oval(0.0, 0.10, 0.30, 0.24);
        self.shade(&base, 0.46);
        let r = 0.35;
        let profile: Vec<(f32, f32, f32)> = (0..=14).map(|i| {
            let a = std::f32::consts::PI * (0.12 + 0.86 * i as f32 / 14.0);
            (r * (1.0 - a.cos()) * 0.56, r * a.sin().max(0.05),
             r * a.sin().max(0.05) * 0.8)
        }).collect();
        self.round((0.0, 0.10), &profile, STONE);
        // Rings cut round it, broken here and there.
        for (z, k) in [(0.13, 0.92), (0.23, 0.98)] {
            let arc: Plan = (0..=12).map(|i| {
                let a = std::f32::consts::PI * (0.10 + 0.80 * i as f32 / 12.0);
                (r * k * a.cos(), 0.10 + r * 0.8 * k * a.sin())
            }).collect();
            self.line(&arc[..8], z, 0.8, lit(STONE, 0.45));
            self.line(&arc[9..], z, 0.8, lit(STONE, 0.45));
        }
    }

    fn cube(&mut self) {
        let plan = slab(0.0, 0.14, 0.32, 0.27, 0.0);
        self.shade(&plan, 0.70);
        self.block(&plan, (0.0, 0.42), SLATE);
        // A line of light where it might open, and a sign on its top.
        self.line(&[(-0.31, 0.41), (0.31, 0.41)], 0.21, 1.1, GLOW);
        self.line(&oval(0.0, 0.14, 0.15, 0.13), 0.42, 1.3, GLOW);
        self.line(&[(0.0, 0.01), (0.0, 0.27)], 0.42, 1.0, GLOW);
        self.fill(&oval(0.0, 0.14, 0.045, 0.040), 0.42, GLOW, 0.0);
    }

    fn carved(&mut self) {
        let plan = slab(0.0, 0.12, 0.38, 0.26, 0.0);
        self.shade(&plan, 0.50);
        self.block(&plan, (0.0, 0.34), SAND);
        let dark = lit(SAND, 0.42);
        // Two spirals that are one line.
        for s in [-1.0, 1.0] {
            let curl: Plan = (0..=30).map(|i| {
                let t = i as f32 / 30.0;
                let (a, r) = (t * 14.0, 0.145 * (1.0 - t));
                (s * (0.17 - r * a.cos()), 0.12 + s * r * 0.95 * a.sin())
            }).collect();
            self.line(&curl, 0.34, 1.0, dark);
        }
        // Teeth along its front.
        let teeth: Plan = (0..=12).map(|i| {
            (-0.36 + 0.06 * i as f32, if i % 2 == 0 { 0.44 } else { 0.32 })
        }).collect();
        self.line(&teeth, 0.20, 0.8, dark);
        self.fill(&oval(-0.29, -0.02, 0.06, 0.05), 0.34, LICHEN, 0.0);
    }

    fn stacked(&mut self) {
        let base = slab(0.0, 0.16, 0.36, 0.26, 0.10);
        self.shade(&base, 0.80);
        self.block(&base, (0.0, 0.22), STONE);
        self.block(&slab(0.03, 0.14, 0.27, 0.21, -0.32), (0.22, 0.42), SAND);
        self.block(&slab(-0.03, 0.13, 0.20, 0.16, 0.42), (0.42, 0.60), STONE);
        self.block(&slab(0.01, 0.13, 0.10, 0.09, -0.15), (0.60, 0.74), SLATE);
        self.fill(&oval(-0.24, 0.02, 0.07, 0.05), 0.22, LICHEN, 0.0);
    }

    fn taula(&mut self) {
        self.drop = 0.25;
        let foot = slab(0.0, 0.0, 0.15, 0.09, 0.03);
        self.shade(&slab(0.0, -0.01, 0.34, 0.14, 0.0), 0.95);
        self.block(&foot, (0.0, 0.56), SAND);
        self.block(&slab(0.0, 0.0, 0.42, 0.18, -0.02), (0.56, 0.72), STONE);
        self.fill(&oval(0.22, -0.05, 0.08, 0.05), 0.72, LICHEN, 0.0);
        self.fill(&oval(-0.28, 0.05, 0.05, 0.04), 0.72, LICHEN, 0.0);
    }

    /// Of a colossus: sunk in the ground to its chin, with a band about
    /// its brow.
    fn head(&mut self) {
        self.drop = 0.24;
        self.shade(&oval(0.0, 0.0, 0.32, 0.26), 0.72);
        for s in [-1.0, 1.0] {
            self.round((s * 0.33, 0.0), &[
                (0.16, 0.04, 0.06), (0.30, 0.055, 0.07), (0.40, 0.04, 0.05),
            ], STONE);
        }
        self.round((0.0, 0.0), &[
            (0.0, 0.27, 0.23), (0.12, 0.31, 0.26), (0.36, 0.33, 0.27),
            (0.50, 0.31, 0.25), (0.62, 0.22, 0.18), (0.68, 0.08, 0.07),
        ], STONE);
        let front = |half: f32, deep: f32| -> Plan {
            (0..=16).map(|i| {
                let t = i as f32 / 8.0 - 1.0;
                (half * t, deep * (1.0 - 0.8 * t * t).sqrt())
            }).collect()
        };
        let dark = lit(STONE, 0.42);
        // The band, and the brow under it.
        for (z, width) in [(0.53, 1.0), (0.45, 1.0), (0.385, 1.6)] {
            self.line(&front(0.28, 0.255), z, width, dark);
        }
        for s in [-1.0, 1.0] {
            self.fill(&oval(s * 0.135, 0.245, 0.062, 0.030), 0.32,
                      lit(STONE, 0.55), 0.8);
            self.fill(&oval(s * 0.135, 0.250, 0.024, 0.020), 0.32, PITCH, 0.0);
        }
        self.block(&slab(0.0, 0.265, 0.036, 0.030, 0.0), (0.18, 0.37), STONE);
        self.line(&[(-0.10, 0.26), (-0.03, 0.275), (0.04, 0.27), (0.11, 0.255)],
                  0.10, 1.5, dark);
        // Cracked from the crown to an eye.
        self.line(&[(0.10, 0.02), (0.15, 0.10), (0.12, 0.16), (0.19, 0.22)],
                  0.56, 0.9, INK);
        self.fill(&oval(-0.12, -0.06, 0.09, 0.05), 0.62, LICHEN, 0.0);
    }

    /// On its back, broken at the neck, the arms and the waist.
    fn torso(&mut self) {
        let body = [
            (-0.13, -0.44), (0.12, -0.42), (0.15, -0.34), (0.40, -0.28),
            (0.45, -0.10), (0.35, 0.00), (0.28, 0.20), (0.30, 0.38),
            (0.14, 0.34), (0.04, 0.42), (-0.10, 0.35), (-0.27, 0.40),
            (-0.27, 0.18), (-0.35, 0.02), (-0.43, -0.08), (-0.39, -0.27),
            (-0.15, -0.34),
        ];
        self.shade(&body, 0.36);
        self.block(&body, (0.0, 0.20), STONE);
        let dark = lit(STONE, 0.55);
        for s in [-1.0, 1.0] {
            self.fill(&oval(s * 0.145, -0.14, 0.135, 0.105), 0.205,
                      lit(STONE, 1.24), 0.6);
        }
        self.line(&[(0.0, -0.30), (0.01, -0.05), (0.0, 0.18)], 0.20, 0.8, dark);
        for y in [0.06, 0.15] {
            self.line(&[(-0.17, y), (0.0, y + 0.025), (0.17, y)], 0.20, 0.7,
                      dark);
        }
        // A belt with its boss.
        for y in [0.225, 0.285] {
            self.line(&[(-0.26, y), (0.0, y + 0.02), (0.27, y)], 0.20, 1.0, dark);
        }
        self.fill(&oval(0.0, 0.27, 0.055, 0.050), 0.20, SAND, 0.9);
        self.line(&[(0.40, -0.18), (0.27, -0.10), (0.30, -0.02), (0.20, 0.06)],
                  0.20, 0.9, INK);
        self.fill(&oval(-0.25, -0.24, 0.09, 0.05), 0.20, LICHEN, 0.0);
    }

    /// It comes out of the ground and holds nothing.
    fn hand(&mut self) {
        self.drop = 0.22;
        self.shade(&oval(0.0, 0.02, 0.21, 0.14), 0.70);
        self.round((0.0, 0.0), &[
            (0.0, 0.15, 0.12), (0.12, 0.13, 0.11), (0.20, 0.19, 0.12),
            (0.38, 0.22, 0.12), (0.42, 0.20, 0.10),
        ], STONE);
        for (x, high) in [(-0.165, 0.62), (-0.055, 0.74), (0.055, 0.78),
                          (0.165, 0.50)] {
            self.round((x, 0.0), &[
                (0.36, 0.052, 0.060), (high - 0.04, 0.048, 0.055),
                (high, 0.026, 0.030)], STONE);
            for z in [0.50, 0.62] {
                if z < high - 0.06 {
                    self.line(&[(x - 0.035, 0.05), (x + 0.035, 0.05)], z, 0.6,
                              lit(STONE, 0.5));
                }
            }
        }
        // The thumb, away from the others.
        for (i, z) in [0.20, 0.27, 0.34, 0.41].iter().enumerate() {
            let out = 0.19 + 0.035 * i as f32;
            self.round((out, 0.04), &[
                (*z, 0.050, 0.050), (z + 0.07, 0.044, 0.044)], STONE);
        }
        // The lines of its palm.
        let dark = lit(STONE, 0.5);
        self.line(&[(-0.14, 0.11), (-0.02, 0.12), (0.08, 0.115)], 0.32, 0.8,
                  dark);
        self.line(&[(0.10, 0.11), (0.03, 0.12), (0.0, 0.12)], 0.25, 0.8, dark);
        self.fill(&oval(-0.08, 0.11, 0.05, 0.03), 0.10, LICHEN, 0.0);
    }

    /// Still on its plinth, broken over the ankle.
    fn foot(&mut self) {
        let base = slab(0.0, 0.06, 0.32, 0.42, 0.0);
        self.shade(&base, 0.50);
        self.block(&base, (0.0, 0.12), SAND);
        self.round((0.0, -0.10), &[
            (0.12, 0.155, 0.17), (0.24, 0.125, 0.13), (0.40, 0.115, 0.115),
        ], STONE);
        self.fill(&[(-0.11, -0.10), (-0.06, -0.20), (0.03, -0.17),
                    (0.11, -0.12), (0.08, -0.02), (0.0, -0.04), (-0.07, 0.0)],
                  0.40, lit(STONE, 0.72), 0.9);
        self.mound(0.0, 0.13, 0.17, 0.19, 0.12, 0.13, STONE);
        for (i, x) in [-0.13, -0.065, 0.0, 0.06, 0.115].iter().enumerate() {
            let big = 0.050 - 0.005 * i as f32;
            self.mound(*x, 0.36 - 0.018 * i as f32, big, big, 0.12, 0.07,
                       STONE);
        }
        // The straps of a sandal.
        for y in [0.10, 0.20] {
            self.line(&[(-0.15, y), (0.0, y + 0.03), (0.15, y)], 0.215, 1.3,
                      lit(STONE, 0.5));
        }
    }

    /// A tomb like a ship turned over: a round prow behind, a flat front
    /// with a small door, and courses of dry stone that lean inwards.
    fn naveta(&mut self) {
        let hull = |inset: f32| -> Plan {
            let (half, back, front) = (0.30 - inset, -0.40 + inset, 0.42 - inset * 0.7);
            let mut plan = vec![(-half * 0.92, front), (-half, front - 0.20)];
            for i in 0..=14 {
                let a = std::f32::consts::PI * i as f32 / 14.0;
                plan.push((-half * a.cos(), -0.02 - (-0.02 - back) * a.sin()));
            }
            plan.extend([(half, front - 0.20), (half * 0.92, front)]);
            plan
        };
        self.shade(&hull(0.0), 0.46);
        const COURSES: usize = 5;
        const RISE: f32 = 0.062;
        // So many joints and edges want a finer pen.
        let pen = self.pen;
        self.pen *= 0.6;
        for i in 0..COURSES {
            let plan = hull(0.028 * i as f32);
            let (low, high) = (RISE * i as f32, RISE * (i + 1) as f32);
            self.block(&plan, (low, high), if i % 2 == 0 { SAND } else { STONE });
            // Joints, on its top edge.
            let inner = hull(0.028 * i as f32 + 0.030);
            for k in (i % 2..plan.len()).step_by(2) {
                self.line(&[plan[k], inner[k]], high, 0.5, INK);
            }
        }
        self.pen = pen;
        // The slabs of its back.
        let top = RISE * COURSES as f32;
        let last = hull(0.028 * (COURSES - 1) as f32 + 0.02);
        let half = last[1].0.abs();
        for i in 0..6 {
            let v = -0.18 + 0.095 * i as f32;
            self.line(&[(-half, v), (-half * 0.2, v + 0.012), (half, v - 0.006)],
                      top, 0.6, INK);
        }
        self.fill(&oval(-0.08, -0.10, 0.07, 0.05), top, LICHEN, 0.0);
        self.fill(&oval(0.09, 0.16, 0.05, 0.06), top, LICHEN, 0.0);
        // The door, low in the front, with its lintel: if it is seen.
        if self.cos < 0.3 {
            return;
        }
        let front = 0.425;
        let mut door = PathOps::new();
        door.move_to(self.at((-0.065, front), 0.0));
        door.line_to(self.at((0.065, front), 0.0));
        door.line_to(self.at((0.055, front - 0.02), RISE * 2.0));
        door.line_to(self.at((-0.055, front - 0.02), RISE * 2.0));
        door.close();
        self.painter.fill_path(&door, &Paint::solid(PITCH), FillRule::Winding);
        self.painter.stroke_path(&door, &Paint::solid(INK),
                                 &stroke(1.0 * self.pen));
        self.line(&[(-0.10, front - 0.02), (0.10, front - 0.02)],
                  RISE * 2.0 + 0.012, 1.8, INK);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::test_util::{MockPainter, PainterCall};
    use crate::painter::PathOp;

    const ALL: [Relief; 13] = [
        Relief::Toad, Relief::Figure, Relief::Guardian, Relief::Sphere,
        Relief::Cube, Relief::Carved, Relief::Stacked, Relief::Taula,
        Relief::Naveta, Relief::Head, Relief::Torso, Relief::Hand,
        Relief::Foot,
    ];

    /// The fills of one: colour and points, as they lie on the map.
    fn fills(kind: Relief, turn: f32) -> Vec<(Color, Vec<(f32, f32)>)> {
        let mut p = MockPainter::default();
        paint(kind, &mut p, 0.0, 0.0, turn, 1.0);
        let (s, c) = turn.sin_cos();
        p.calls.iter().filter_map(|call| match call {
            PainterCall::FillPath(path, paint, ..) => Some((
                paint.color,
                path.ops.iter().filter_map(|op| match op {
                    PathOp::MoveTo(q) | PathOp::LineTo(q) => Some(
                        ((q.x * c - q.y * s) / CELL, (q.x * s + q.y * c) / CELL)),
                    _ => None,
                }).collect(),
            )),
            _ => None,
        }).collect()
    }

    #[test]
    fn they_stay_about_their_square() {
        for kind in ALL {
            for turn in [0.0, 1.57, 3.14, 4.71] {
                for (_, points) in fills(kind, turn) {
                    for (x, y) in points {
                        assert!(x.abs() < 1.0 && y > -1.05 && y < 0.8,
                                "{kind:?} at {x}, {y}");
                    }
                }
            }
        }
    }

    #[test]
    fn the_shade_falls_to_the_same_side_however_they_are_turned() {
        for kind in ALL {
            for turn in [0.0, 1.57, 3.14, 4.71] {
                let all = fills(kind, turn);
                let (color, shade) = &all[0];
                assert_eq!(color.a, SHADE.a, "{kind:?}");
                let n = shade.len() as f32;
                let mut p = MockPainter::default();
                paint(kind, &mut p, 0.0, 0.0, turn, 1.0);
                let east = shade.iter().map(|q| q.0).fold(f32::MIN, f32::max);
                let west = shade.iter().map(|q| q.0).fold(f32::MAX, f32::min);
                assert!(east > -west, "{kind:?} turned {turn}, of {n}");
            }
        }
    }

    #[test]
    fn a_block_shows_the_side_that_faces_south() {
        let mut p = MockPainter::default();
        let mut m = Mason { painter: &mut p, x: 0.0, y: 0.0, pen: 1.0,
                            sin: 0.0, cos: 1.0, drop: 0.0 };
        m.block(&slab(0.0, 0.0, 0.4, 0.4, 0.0), (0.0, 0.5), STONE);
        let fills: Vec<u8> = p.calls.iter().filter_map(|call| match call {
            PainterCall::FillPath(_, paint, ..) => Some(paint.color.r),
            _ => None,
        }).collect();
        assert_eq!(fills.len(), 2, "one side and its top");
        assert!(fills[0] < fills[1], "the top has the light");
    }
}
