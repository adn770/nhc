//! `Family::Metal` painter — the decks of ships and stranger places.
//!
//! Each style is a flat base and a pattern in the shadow and highlight
//! tones, laid on the whole page so that neighbouring rooms match. Only
//! `RADIAL` looks at its region: its rings go about the middle of it.
//! The seams are faint lines: they must not be taken for walls.

use crate::painter::material::Material;
use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOp, PathOps,
    Stroke, Vec2,
};

#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct MetalPalette {
    pub base: Color,
    pub highlight: Color,
    pub shadow: Color,
}

const fn pal(base: [u8; 3], highlight: [u8; 3], shadow: [u8; 3]) -> MetalPalette {
    MetalPalette {
        base: Color::rgba(base[0], base[1], base[2], 1.0),
        highlight: Color::rgba(highlight[0], highlight[1], highlight[2], 1.0),
        shadow: Color::rgba(shadow[0], shadow[1], shadow[2], 1.0),
    }
}

pub(crate) const DECK_PLATE: u8 = 0;
pub(crate) const HEX_PLATE: u8 = 1;
pub(crate) const GRATING: u8 = 2;
pub(crate) const TREAD: u8 = 3;
pub(crate) const BLACK_GLASS: u8 = 4;
pub(crate) const CIRCUIT: u8 = 5;
pub(crate) const RIBBED: u8 = 6;
pub(crate) const SCALES: u8 = 7;
pub(crate) const MACHINERY: u8 = 8;
pub(crate) const RADIAL: u8 = 9;
pub(crate) const MEMBRANE: u8 = 10;
/// How many styles there are.
pub(crate) const STYLES: u8 = 11;

pub(crate) fn palette(style: u8) -> MetalPalette {
    match style {
        DECK_PLATE => pal([0xBC, 0xC6, 0xCE], [0xE0, 0xE8, 0xEC], [0x58, 0x64, 0x70]),
        HEX_PLATE => pal([0xC4, 0xCC, 0xD2], [0xE6, 0xEC, 0xF0], [0x5C, 0x68, 0x74]),
        GRATING => pal([0xA8, 0xB0, 0xB6], [0xD0, 0xD8, 0xDC], [0x4C, 0x56, 0x60]),
        TREAD => pal([0xB4, 0xBC, 0xC2], [0xDC, 0xE2, 0xE6], [0x54, 0x5E, 0x68]),
        BLACK_GLASS => pal([0x5A, 0x62, 0x6A], [0xC8, 0xD4, 0xDC], [0x22, 0x28, 0x2E]),
        CIRCUIT => pal([0xC0, 0xCC, 0xC8], [0x9C, 0xD8, 0xB8], [0x3C, 0x64, 0x58]),
        RIBBED => pal([0xB0, 0xBA, 0xC2], [0xD8, 0xE0, 0xE6], [0x50, 0x5C, 0x68]),
        SCALES => pal([0xB4, 0xC2, 0xB4], [0xDC, 0xE6, 0xD8], [0x44, 0x5C, 0x4C]),
        MACHINERY => pal([0x74, 0x7C, 0x84], [0x9C, 0xA4, 0xAC], [0x2C, 0x32, 0x38]),
        RADIAL => pal([0xC2, 0xCA, 0xD2], [0xE4, 0xEA, 0xEE], [0x58, 0x64, 0x70]),
        MEMBRANE => pal([0xCC, 0xB8, 0xB4], [0xE8, 0xDC, 0xD6], [0x74, 0x48, 0x48]),
        _ => pal([0xFF, 0x00, 0xFF], [0xFF, 0x00, 0xFF], [0xFF, 0x00, 0xFF]),
    }
}

pub fn paint<P: Painter + ?Sized>(painter: &mut P, region_path: &PathOps, material: &Material) {
    let tones = palette(material.style);
    // A room can go round another: its holes stay open.
    painter.fill_path(region_path, &Paint::solid(tones.base), FillRule::EvenOdd);
    if region_path.is_empty() || material.style >= STYLES {
        return;
    }
    let mut marks = Marks::new(material, bounds(region_path));
    marks.lay(material.style);
    painter.push_clip(region_path, FillRule::EvenOdd);
    marks.flush(painter, &tones, material.style);
    painter.pop_clip();
}

const TILE: f32 = 32.0;
const TAU: f32 = std::f32::consts::TAU;

type Bounds = (f32, f32, f32, f32);

fn bounds(path: &PathOps) -> Bounds {
    let mut b = (f32::MAX, f32::MAX, f32::MIN, f32::MIN);
    let mut see = |p: Vec2| {
        b = (b.0.min(p.x), b.1.min(p.y), b.2.max(p.x), b.3.max(p.y));
    };
    for op in &path.ops {
        match *op {
            PathOp::MoveTo(p) | PathOp::LineTo(p) => see(p),
            PathOp::QuadTo(c, p) => { see(c); see(p); }
            PathOp::CubicTo(c, d, p) => { see(c); see(d); see(p); }
            PathOp::Close => {}
        }
    }
    b
}

/// What a pattern is made of, gathered so that a floor is a few draws.
struct Marks {
    seed: u64,
    upright: bool,
    b: Bounds,
    fine: PathOps,
    bold: PathOps,
    dots: PathOps,
    glints: PathOps,
}

impl Marks {
    fn new(material: &Material, b: Bounds) -> Self {
        Self {
            seed: material.seed,
            upright: material.sub_pattern == 1,
            b,
            fine: PathOps::new(),
            bold: PathOps::new(),
            dots: PathOps::new(),
            glints: PathOps::new(),
        }
    }

    /// A number in 0..1 that depends on the place and nothing else.
    fn roll(&self, i: i32, j: i32, salt: u32) -> f32 {
        let mut h = self.seed
            ^ (i as u32 as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15)
            ^ (j as u32 as u64).wrapping_mul(0xBF58_476D_1CE4_E5B9)
            ^ u64::from(salt).wrapping_mul(0x94D0_49BB_1331_11EB);
        h = (h ^ (h >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        h = (h ^ (h >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        ((h ^ (h >> 31)) >> 40) as f32 / (1u64 << 24) as f32
    }

    /// The cells of a lattice that the region reaches.
    fn cells(&self, w: f32, h: f32) -> Vec<(i32, i32)> {
        let (x0, y0) = ((self.b.0 / w).floor() as i32 - 1, (self.b.1 / h).floor() as i32 - 1);
        let (x1, y1) = ((self.b.2 / w).ceil() as i32 + 1, (self.b.3 / h).ceil() as i32 + 1);
        (y0..y1).flat_map(|j| (x0..x1).map(move |i| (i, j))).collect()
    }

    fn lay(&mut self, style: u8) {
        match style {
            DECK_PLATE => self.plates(),
            HEX_PLATE => self.hexagons(),
            GRATING => self.grating(),
            TREAD => self.tread(),
            BLACK_GLASS => self.glass(),
            CIRCUIT => self.circuit(),
            RIBBED => self.ribs(),
            SCALES => self.scales(),
            MACHINERY => self.machinery(),
            RADIAL => self.radial(),
            _ => self.membrane(),
        }
    }

    fn plates(&mut self) {
        let (w, h) = (TILE * 2.0, TILE);
        for (i, j) in self.cells(w, h) {
            let x = i as f32 * w + (j.rem_euclid(2) as f32) * TILE;
            let y = j as f32 * h;
            rect(&mut self.fine, x, y, x + w, y + h);
            for (dx, dy) in [(4.0, 4.0), (w - 4.0, 4.0), (4.0, h - 4.0), (w - 4.0, h - 4.0)] {
                disc(&mut self.dots, x + dx, y + dy, 0.8, 6);
            }
            let r = self.roll(i, j, 1);
            if r < 0.16 {
                rect(&mut self.fine, x + 9.0, y + 8.0, x + w - 9.0, y + h - 8.0);
            } else if r < 0.28 {
                line(&mut self.fine, &[(x + TILE, y), (x + TILE, y + h)]);
            }
        }
    }

    fn hexagons(&mut self) {
        let r = 11.0f32;
        let (w, h) = (r * 3.0f32.sqrt(), r * 1.5);
        for (i, j) in self.cells(w, h) {
            let cx = i as f32 * w + (j.rem_euclid(2) as f32) * w / 2.0;
            let cy = j as f32 * h;
            let at = |k: i32| {
                let a = TAU * (k as f32 + 0.5) / 6.0;
                (cx + r * a.cos(), cy + r * a.sin())
            };
            // Three sides each: the neighbours bring the others.
            line(&mut self.fine, &[at(3), at(4), at(5), at(0)]);
            if self.roll(i, j, 2) < 0.06 {
                let inner: Vec<_> = (0..6).map(|k| {
                    let a = TAU * (k as f32 + 0.5) / 6.0;
                    (cx + r * 0.72 * a.cos(), cy + r * 0.72 * a.sin())
                }).collect();
                closed(&mut self.fine, &inner);
            }
        }
    }

    fn grating(&mut self) {
        let step = TILE / 6.0;
        let (x0, y0, x1, y1) = self.b;
        for k in (x0 / step).floor() as i32..=(x1 / step).ceil() as i32 {
            let x = k as f32 * step;
            let path = if k.rem_euclid(6) == 0 { &mut self.bold } else { &mut self.fine };
            line(path, &[(x, y0), (x, y1)]);
        }
        for k in (y0 / step).floor() as i32..=(y1 / step).ceil() as i32 {
            let y = k as f32 * step;
            let path = if k.rem_euclid(6) == 0 { &mut self.bold } else { &mut self.fine };
            line(path, &[(x0, y), (x1, y)]);
        }
    }

    fn tread(&mut self) {
        let step = TILE / 4.0;
        for (i, j) in self.cells(step, step) {
            let (x, y) = ((i as f32 + 0.5) * step, (j as f32 + 0.5) * step);
            let (a, b) = if (i + j).rem_euclid(2) == 0 { (2.1, 2.1) } else { (2.1, -2.1) };
            line(&mut self.bold, &[(x - a, y - b), (x + a, y + b)]);
        }
    }

    fn glass(&mut self) {
        for (i, j) in self.cells(TILE * 2.0, TILE * 2.0) {
            let (x, y) = (i as f32 * TILE * 2.0, j as f32 * TILE * 2.0);
            rect(&mut self.fine, x, y, x + TILE * 2.0, y + TILE * 2.0);
            if self.roll(i, j, 3) < 0.45 {
                let (dx, dy) = (self.roll(i, j, 4) * 30.0 + 8.0, self.roll(i, j, 5) * 24.0 + 8.0);
                let long = 10.0 + 12.0 * self.roll(i, j, 6);
                line(&mut self.glints, &[(x + dx, y + dy + long), (x + dx + long, y + dy)]);
                line(&mut self.glints, &[
                    (x + dx + 5.0, y + dy + long), (x + dx + long, y + dy + 5.0)]);
            }
        }
    }

    fn circuit(&mut self) {
        let g = TILE / 4.0;
        for (i, j) in self.cells(TILE, TILE) {
            let (x, y) = (i as f32 * TILE, j as f32 * TILE);
            for n in 0..3u32 {
                // A track from a node: straight, a slant, straight.
                let (c, r) = ((self.roll(i, j, 10 + n) * 4.0).floor(),
                              (self.roll(i, j, 20 + n) * 4.0).floor());
                let (ax, ay) = (x + (c + 0.5) * g, y + (r + 0.5) * g);
                let reach = g * (1.0 + (self.roll(i, j, 30 + n) * 4.0).floor());
                let turn = if self.roll(i, j, 40 + n) < 0.5 { g } else { -g };
                let end = if self.roll(i, j, 50 + n) < 0.5 {
                    line(&mut self.fine, &[(ax, ay), (ax + reach, ay), (ax + reach + g, ay + turn)]);
                    (ax + reach + g, ay + turn)
                } else {
                    line(&mut self.fine, &[(ax, ay), (ax, ay + reach), (ax + turn, ay + reach + g)]);
                    (ax + turn, ay + reach + g)
                };
                disc(&mut self.dots, ax, ay, 1.3, 8);
                disc(&mut self.dots, end.0, end.1, 1.3, 8);
            }
            if self.roll(i, j, 60) < 0.10 {
                rect(&mut self.bold, x + 10.0, y + 10.0, x + 22.0, y + 22.0);
            }
        }
    }

    fn ribs(&mut self) {
        let step = TILE / 4.0;
        let (x0, y0, x1, y1) = self.b;
        let (lo, hi) = if self.upright { (x0, x1) } else { (y0, y1) };
        for k in (lo / step).floor() as i32..=(hi / step).ceil() as i32 {
            let v = k as f32 * step;
            let path = if k.rem_euclid(4) == 0 { &mut self.bold } else { &mut self.fine };
            if self.upright {
                line(path, &[(v, y0), (v, y1)]);
            } else {
                line(path, &[(x0, v), (x1, v)]);
            }
        }
    }

    fn scales(&mut self) {
        let (w, h) = (TILE * 0.5, TILE * 0.3);
        for (i, j) in self.cells(w, h) {
            let cx = i as f32 * w + (j.rem_euclid(2) as f32) * w / 2.0;
            let cy = j as f32 * h;
            let arc: Vec<_> = (0..=8).map(|k| {
                let a = TAU * 0.5 * k as f32 / 8.0;
                (cx + w * 0.5 * a.cos(), cy + w * 0.62 * a.sin())
            }).collect();
            line(&mut self.fine, &arc);
        }
    }

    /// The works behind the walls: pipes, boxes, coils and struts, in
    /// blocks of several sizes so that no chequer shows.
    fn machinery(&mut self) {
        let big = TILE * 3.0;
        for (i, j) in self.cells(big, big) {
            let (x, y) = (i as f32 * big, j as f32 * big);
            let third = TILE;
            // How the block is shared out: whole strips, or a big piece
            // with small ones about it.
            let r = self.roll(i, j, 7);
            let parts: &[(f32, f32, f32, f32)] = if r < 0.25 {
                &[(0.0, 0.0, 2.0, 2.0), (2.0, 0.0, 1.0, 3.0), (0.0, 2.0, 1.0, 1.0),
                  (1.0, 2.0, 1.0, 1.0)]
            } else if r < 0.50 {
                &[(0.0, 0.0, 3.0, 1.0), (0.0, 1.0, 1.0, 1.0), (0.0, 2.0, 1.0, 1.0),
                  (1.0, 1.0, 2.0, 2.0)]
            } else if r < 0.75 {
                &[(0.0, 0.0, 1.0, 2.0), (1.0, 0.0, 2.0, 1.0), (1.0, 1.0, 1.0, 1.0),
                  (2.0, 1.0, 1.0, 2.0), (0.0, 2.0, 2.0, 1.0)]
            } else {
                &[(0.0, 0.0, 1.0, 1.0), (1.0, 0.0, 1.0, 1.0), (2.0, 0.0, 1.0, 1.0),
                  (0.0, 1.0, 3.0, 2.0)]
            };
            for (n, (a, b, w, h)) in parts.iter().enumerate() {
                let roll = self.roll(i * 8 + n as i32, j, 11);
                self.works(x + a * third, y + b * third, w * third, h * third, roll);
            }
        }
    }

    /// One piece of the works, as wide and high as it is given.
    fn works(&mut self, x: f32, y: f32, w: f32, h: f32, roll: f32) {
        let long = w.max(h) > w.min(h) * 1.4;
        let (cx, cy, r) = (x + w / 2.0, y + h / 2.0, w.min(h) / 2.0 - 3.0);
        if long || roll < 0.22 {
            // Pipes along it, with a collar.
            let across = if long { w > h } else { roll < 0.11 };
            let side = if across { h } else { w };
            let n = (side / 6.5).floor() as i32;
            for k in 0..n {
                let v = side * (k as f32 + 0.5) / n as f32;
                if across {
                    line(&mut self.fine, &[(x, y + v), (x + w, y + v)]);
                } else {
                    line(&mut self.fine, &[(x + v, y), (x + v, y + h)]);
                }
            }
            let t = 0.25 + 0.5 * (roll * 7.0).fract();
            if across {
                rect(&mut self.bold, x + w * t - 3.0, y + 2.0, x + w * t + 3.0, y + h - 2.0);
            } else {
                rect(&mut self.bold, x + 2.0, y + h * t - 3.0, x + w - 2.0, y + h * t + 3.0);
            }
        } else if roll < 0.44 {
            // A coil.
            let mut rr = r;
            while rr > 3.0 {
                ring(&mut self.fine, cx, cy, rr);
                rr -= 4.5;
            }
            disc(&mut self.dots, cx, cy, 2.0, 8);
        } else if roll < 0.64 {
            // A braced box.
            rect(&mut self.bold, cx - r, cy - r, cx + r, cy + r);
            line(&mut self.fine, &[(cx - r, cy - r), (cx + r, cy + r)]);
            line(&mut self.fine, &[(cx + r, cy - r), (cx - r, cy + r)]);
        } else if roll < 0.82 {
            // Cells.
            let n = if r > 20.0 { 3 } else { 2 };
            let step = 2.0 * r / n as f32;
            for a in 0..n {
                for b in 0..n {
                    let (ax, ay) = (cx - r + a as f32 * step, cy - r + b as f32 * step);
                    rect(&mut self.fine, ax + 1.5, ay + 1.5, ax + step - 1.5, ay + step - 1.5);
                    disc(&mut self.dots, ax + step / 2.0, ay + step / 2.0, 1.6, 8);
                }
            }
        } else {
            // A wheel.
            ring(&mut self.bold, cx, cy, r);
            ring(&mut self.fine, cx, cy, r * 0.35);
            for k in 0..8 {
                let a = TAU * k as f32 / 8.0;
                line(&mut self.fine, &[
                    (cx + r * 0.35 * a.cos(), cy + r * 0.35 * a.sin()),
                    (cx + r * a.cos(), cy + r * a.sin())]);
            }
        }
    }

    /// Rings and spokes about the middle of the room.
    fn radial(&mut self) {
        let (x0, y0, x1, y1) = self.b;
        let (cx, cy) = ((x0 + x1) / 2.0, (y0 + y1) / 2.0);
        let far = ((x1 - x0).powi(2) + (y1 - y0).powi(2)).sqrt() / 2.0;
        let rings = (far / TILE).ceil() as i32;
        for k in 1..=rings {
            ring(&mut self.fine, cx, cy, k as f32 * TILE);
            // Plates of much the same size in every ring.
            let n = match k { 1 => continue, 2 => 8, 3 | 4 => 16, 5..=8 => 32, _ => 64 };
            let (a, b) = ((k - 1) as f32 * TILE, k as f32 * TILE);
            for s in 0..n {
                let t = TAU * s as f32 / n as f32;
                line(&mut self.fine, &[
                    (cx + a * t.cos(), cy + a * t.sin()), (cx + b * t.cos(), cy + b * t.sin())]);
            }
        }
    }

    /// Veins between wandering knots.
    fn membrane(&mut self) {
        let step = TILE * 0.75;
        let knot = |m: &Self, i: i32, j: i32| (
            (i as f32 + 0.15 + 0.7 * m.roll(i, j, 8)) * step,
            (j as f32 + 0.15 + 0.7 * m.roll(i, j, 9)) * step,
        );
        for (i, j) in self.cells(step, step) {
            let a = knot(self, i, j);
            for (n, (di, dj)) in [(1, 0), (0, 1), (1, 1)].into_iter().enumerate() {
                if n == 2 && self.roll(i, j, 13) < 0.5 {
                    continue;
                }
                let b = knot(self, i + di, j + dj);
                let bend = (self.roll(i, j, 14 + n as u32) - 0.5) * 10.0;
                let mid = Vec2::new(
                    (a.0 + b.0) / 2.0 - (b.1 - a.1) / step * bend,
                    (a.1 + b.1) / 2.0 + (b.0 - a.0) / step * bend);
                let path = if self.roll(i, j, 17 + n as u32) < 0.25 {
                    &mut self.bold
                } else {
                    &mut self.fine
                };
                path.move_to(Vec2::new(a.0, a.1));
                path.quad_to(mid, Vec2::new(b.0, b.1));
            }
            if self.roll(i, j, 18) < 0.3 {
                disc(&mut self.dots, a.0, a.1, 1.5, 8);
            }
        }
    }

    fn flush<P: Painter + ?Sized>(&self, painter: &mut P, tones: &MetalPalette, style: u8) {
        let faint = if style == MACHINERY { 0.85 } else { 0.42 };
        let stroke = |width: f32| Stroke {
            width, line_cap: LineCap::Round, line_join: LineJoin::Round,
        };
        let shadow = Paint::solid(tones.shadow.with_alpha(faint));
        if !self.fine.is_empty() {
            painter.stroke_path(&self.fine, &shadow, &stroke(0.6));
        }
        if !self.bold.is_empty() {
            painter.stroke_path(&self.bold, &shadow, &stroke(1.1));
        }
        if !self.dots.is_empty() {
            painter.fill_path(&self.dots, &shadow, FillRule::Winding);
        }
        if !self.glints.is_empty() {
            painter.stroke_path(
                &self.glints, &Paint::solid(Color::rgba(0xFF, 0xFF, 0xFF, 0.8)), &stroke(1.1));
        }
    }
}

fn line(path: &mut PathOps, points: &[(f32, f32)]) {
    for (i, (x, y)) in points.iter().enumerate() {
        let p = Vec2::new(*x, *y);
        if i == 0 { path.move_to(p) } else { path.line_to(p) };
    }
}

fn closed(path: &mut PathOps, points: &[(f32, f32)]) {
    line(path, points);
    path.close();
}

fn rect(path: &mut PathOps, x0: f32, y0: f32, x1: f32, y1: f32) {
    closed(path, &[(x0, y0), (x1, y0), (x1, y1), (x0, y1)]);
}

fn disc(path: &mut PathOps, cx: f32, cy: f32, r: f32, sides: usize) {
    let points: Vec<_> = (0..sides).map(|k| {
        let a = TAU * k as f32 / sides as f32;
        (cx + r * a.cos(), cy + r * a.sin())
    }).collect();
    closed(path, &points);
}

fn ring(path: &mut PathOps, cx: f32, cy: f32, r: f32) {
    disc(path, cx, cy, r, (r as usize).clamp(16, 96));
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::material::Family;
    use crate::painter::test_util::{MockPainter, PainterCall};

    fn painted(style: u8, seed: u64) -> MockPainter {
        let mut path = PathOps::new();
        rect(&mut path, 32.0, 32.0, 224.0, 160.0);
        let mut p = MockPainter::default();
        paint(&mut p, &path, &Material::new(Family::Metal, style, 0, 0, seed));
        p
    }

    #[test]
    fn every_style_has_a_base_and_a_pattern_within_the_room() {
        for style in 0..STYLES {
            let p = painted(style, 5);
            assert!(matches!(
                p.calls[0], PainterCall::FillPath(_, _, FillRule::EvenOdd)), "{style}");
            assert!(p.calls.len() >= 4, "{style}: {}", p.calls.len());
            assert_eq!((p.clip_depth, p.max_clip_depth), (0, 1), "{style}");
            assert_ne!(palette(style).base, palette(STYLES).base, "{style}");
        }
    }

    #[test]
    fn the_same_seed_lays_the_same_floor() {
        for style in 0..STYLES {
            assert_eq!(painted(style, 5).calls, painted(style, 5).calls);
        }
        assert_ne!(painted(CIRCUIT, 5).calls, painted(CIRCUIT, 6).calls);
    }

    #[test]
    fn radial_rings_go_about_the_middle_of_the_room() {
        let mut marks = Marks::new(
            &Material::new(Family::Metal, RADIAL, 0, 0, 0), (0.0, 0.0, 64.0, 64.0));
        marks.lay(RADIAL);
        let b = bounds(&marks.fine);
        assert!((b.0 + b.2 - 64.0).abs() < 0.5 && (b.1 + b.3 - 64.0).abs() < 0.5, "{b:?}");
    }
}
