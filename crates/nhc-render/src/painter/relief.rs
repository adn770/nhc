//! High and low ground: knolls, crags and hollows, drawn as on an old
//! map with strokes that run down the slope. The light comes from the
//! north-west, so the slopes to the south-east are the dark ones.

use crate::painter::families::liquid::{lines, uncut};
use crate::painter::ground::{bounds, inside, round, Dice};
use crate::painter::water::even;
use crate::painter::{Color, FillRule, Paint, Painter, PathOps, Vec2};

/// Sub-patterns of the earth family, after those of `earth.rs`.
pub const KNOLL: u8 = 3;
pub const CRAG: u8 = 4;
pub const HOLLOW: u8 = 5;
/// A bowl with walls of rock, seen over its southern rim.
pub const CRATER: u8 = 6;

/// How far apart the strokes are, and how wide a slope is.
const STEP: f32 = 7.0;
const SLOPE: f32 = 26.0;
/// The rock of a crag, lit and in the shade.
const LIT: Color = Color::rgb(0xD8, 0xD2, 0xC4);
const DARK: Color = Color::rgb(0x9C, 0x95, 0x8A);
const INK: Color = Color::rgb(0x4A, 0x44, 0x3C);

/// A point of the foot of a slope: where it is, the way up from there,
/// and how much it lies in the shade, from 0 to 1.
#[derive(Clone, Copy)]
struct Foot {
    at: Vec2,
    up: Vec2,
    shade: f32,
}

impl Foot {
    fn along(&self, far: f32) -> Vec2 {
        Vec2::new(self.at.x + self.up.x * far, self.at.y + self.up.y * far)
    }
}

fn feet(rim: &[Vec2], rings: &[Vec<Vec2>]) -> Vec<Foot> {
    let line = even(rim, STEP);
    let n = line.len();
    if n < 4 {
        return Vec::new();
    }
    let within = |p: Vec2| rings.iter().filter(|r| inside(r, p)).count() % 2 == 1;
    let closed = rim.first() == rim.last();
    let mut out: Vec<Foot> = (0..n).map(|i| {
        // The way over some points: a slope does not follow each bend.
        let (a, b) = if closed {
            (line[(i + n - 2) % n], line[(i + 2) % n])
        } else {
            (line[i.saturating_sub(2)], line[(i + 2).min(n - 1)])
        };
        let (dx, dy) = (b.x - a.x, b.y - a.y);
        let long = dx.hypot(dy).max(0.01);
        let mut up = Vec2::new(-dy / long, dx / long);
        let at = line[i];
        if !within(Vec2::new(at.x + up.x * 4.0, at.y + up.y * 4.0)) {
            up = Vec2::new(-up.x, -up.y);
        }
        // Up to the north-west is a slope that looks south-east.
        let shade = (0.5 - 0.5 * (up.x * 0.6 + up.y * 0.8)).powf(1.3);
        Foot { at, up, shade }
    }).collect();
    if closed {
        out.push(out[0]);
    }
    out
}

/// The slopes about a region that is washed already. In ink there are
/// only the strokes.
pub fn paint<P: Painter + ?Sized>(
    painter: &mut P, region: &PathOps, kind: u8, tone: Color, ink: bool, seed: u64,
) {
    let Some((x0, y0, x1, y1)) = bounds(region) else { return };
    let small = ((x1 - x0).min(y1 - y0) / 150.0).clamp(0.45, 1.0);
    let wide = SLOPE * small;
    let rings = lines(region);
    painter.push_clip(region, FillRule::EvenOdd);
    for (n, rim) in lines(&uncut(region)).iter().enumerate() {
        let mut dice = Dice::new(seed, &[95, n as i32]);
        let feet = feet(rim, &rings);
        match kind {
            CRAG => crag(painter, &feet, wide, false, ink, &mut dice),
            CRATER => {
                slope(painter, &feet, wide * 2.2, tone, true, ink, &mut dice);
                crag(painter, &feet, wide * 1.25, true, ink, &mut dice);
            }
            _ => slope(painter, &feet, wide, tone, kind == HOLLOW, ink, &mut dice),
        }
    }
    painter.pop_clip();
}

fn quad(a: Vec2, b: Vec2, c: Vec2, d: Vec2) -> PathOps {
    let mut path = PathOps::new();
    path.move_to(a).line_to(b).line_to(c).line_to(d).close();
    path
}

fn slope<P: Painter + ?Sized>(
    painter: &mut P, feet: &[Foot], wide: f32, tone: Color, sinks: bool, ink: bool,
    dice: &mut Dice,
) {
    // A hollow goes down where a knoll goes up.
    let dark = |f: &Foot| if sinks { 1.0 - f.shade } else { f.shade };
    if !ink {
        for pair in feet.windows(2) {
            // Three bands, one within another, so that no edge shows.
            for part in [1.0, 0.7, 0.4] {
                let deep = wide * part;
                let band = quad(pair[0].at, pair[1].at, pair[1].along(deep), pair[0].along(deep));
                let shade = tone.with_alpha(0.03 + 0.13 * dark(&pair[0]));
                painter.fill_path(&band, &Paint::solid(shade), FillRule::Winding);
            }
        }
    }
    let mut strokes = [PathOps::new(), PathOps::new()];
    for foot in feet {
        let dark = dark(foot);
        if dice.unit() > 0.45 + 0.55 * dark {
            continue;
        }
        let (top, low) = (wide * dice.between(0.85, 1.1), wide * dice.between(0.1, 0.55));
        let (from, to) = if sinks { (wide * 0.08, top - low) } else { (top, low) };
        let bend = dice.between(-1.5, 1.5);
        let end = foot.along(to);
        strokes[usize::from(dark > 0.5)].move_to(foot.along(from))
            .line_to(Vec2::new(end.x + bend, end.y));
    }
    for (path, width) in strokes.iter().zip([0.9, 1.5]) {
        if !path.is_empty() {
            let paint = Paint::solid(tone.with_alpha(0.85));
            painter.stroke_path(path, &paint, &round(width));
        }
    }
}

fn crag<P: Painter + ?Sized>(
    painter: &mut P, feet: &[Foot], wide: f32, sinks: bool, ink: bool, dice: &mut Dice,
) {
    if feet.is_empty() {
        return;
    }
    // The face shows most where it looks at the reader: that is to the
    // north, if it goes down.
    let to_us = |f: &Foot| if sinks { f.up.y } else { -f.up.y };
    let mut tops: Vec<f32> = feet.iter().map(|f| {
        wide * (0.35 + 1.0 * to_us(f).max(0.0)) * dice.between(0.85, 1.15)
    }).collect();
    let whole = feet[0].at == feet[feet.len() - 1].at;
    if whole {
        *tops.last_mut().unwrap() = tops[0];
    }
    let edge = |k: f32| -> PathOps {
        let mut path = PathOps::new();
        for (i, foot) in feet.iter().enumerate() {
            let p = foot.along(tops[i] * k);
            if i == 0 { path.move_to(p); } else { path.line_to(p); }
        }
        path
    };
    for i in 1..feet.len() {
        let (a, b) = (&feet[i - 1], &feet[i]);
        let face = quad(a.at, b.at, b.along(tops[i]), a.along(tops[i - 1]));
        let k = (if sinks { 1.0 - a.shade } else { a.shade }) * dice.between(0.8, 1.1);
        let of = |x: u8, y: u8| (x as f32 + (y as f32 - x as f32) * k.min(1.0)) as u8;
        let rock = if ink { Color::rgb(0xFF, 0xFF, 0xFF) } else {
            Color::rgb(of(LIT.r, DARK.r), of(LIT.g, DARK.g), of(LIT.b, DARK.b))
        };
        painter.fill_path(&face, &Paint::solid(rock), FillRule::Winding);
        painter.stroke_path(&face, &Paint::solid(rock), &round(0.8));
    }
    let mut clefts = PathOps::new();
    let mut ledges = PathOps::new();
    for (i, foot) in feet.iter().enumerate() {
        let tall = tops[i];
        if dice.unit() < 0.75 {
            let low = tall * dice.between(0.0, 0.5);
            let end = foot.along(low);
            clefts.move_to(foot.along(tall))
                .line_to(Vec2::new(end.x + dice.between(-2.0, 2.0), end.y));
        }
        if i > 0 && tall > wide * 0.6 && dice.unit() < 0.5 {
            let k = dice.between(0.35, 0.7);
            ledges.move_to(feet[i - 1].along(tops[i - 1] * k)).line_to(foot.along(tall * k));
        }
    }
    let line = Paint::solid(INK.with_alpha(0.8));
    // The edge above is the heavy one.
    let (foot, top) = if sinks { (2.0, 1.0) } else { (1.0, 2.0) };
    for (path, width) in [(&clefts, 1.0), (&ledges, 0.8), (&edge(0.0), foot), (&edge(1.0), top)] {
        if !path.is_empty() {
            painter.stroke_path(path, &line, &round(width));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::test_util::{MockPainter, PainterCall};

    /// A round hill, of many short sides.
    fn hill() -> PathOps {
        let mut p = PathOps::new();
        for i in 0..40 {
            let a = i as f32 / 40.0 * std::f32::consts::TAU;
            let at = Vec2::new(200.0 + 120.0 * a.cos(), 200.0 + 120.0 * a.sin());
            if i == 0 { p.move_to(at); } else { p.line_to(at); }
        }
        p.close();
        p
    }

    fn drawn(kind: u8, ink: bool) -> Vec<PainterCall> {
        let mut p = MockPainter::default();
        paint(&mut p, &hill(), kind, Color::rgb(0x50, 0x60, 0x30), ink, 4);
        p.calls
    }

    fn dark_strokes(kind: u8) -> (usize, usize) {
        let mut sides = (0, 0);
        for call in drawn(kind, false) {
            if let PainterCall::StrokePath(path, _, stroke) = call {
                if stroke.width == 1.5 {
                    for line in lines(&path) {
                        let far = line[0].x + line[0].y;
                        if far > 400.0 { sides.0 += 1 } else { sides.1 += 1 }
                    }
                }
            }
        }
        sides
    }

    #[test]
    fn a_knoll_is_dark_to_the_south_east_and_a_hollow_to_the_north_west() {
        let (low, high) = dark_strokes(KNOLL);
        assert!(low > 4 * high.max(1), "{low} {high}");
        let (low, high) = dark_strokes(HOLLOW);
        assert!(high > 4 * low.max(1), "{low} {high}");
    }

    #[test]
    fn a_crag_shows_most_of_its_southern_face() {
        let mut tall = (0.0f32, 0.0f32);
        for call in drawn(CRAG, false) {
            if let PainterCall::FillPath(path, _, _) = call {
                let (_, y0, _, y1) = bounds(&path).unwrap();
                if y1 > 315.0 { tall.0 = tall.0.max(y1 - y0) }
                if y0 < 85.0 { tall.1 = tall.1.max(y1 - y0) }
            }
        }
        assert!(tall.0 > 2.0 * tall.1, "{tall:?}");
    }

    #[test]
    fn a_crater_shows_most_of_its_northern_wall() {
        let mut tall = (0.0f32, 0.0f32);
        for call in drawn(CRATER, false) {
            if let PainterCall::FillPath(path, paint, _) = call {
                let (_, y0, _, y1) = bounds(&path).unwrap();
                if paint.color.a < 1.0 { continue }
                if y0 < 85.0 { tall.0 = tall.0.max(y1 - y0) }
                if y1 > 315.0 { tall.1 = tall.1.max(y1 - y0) }
            }
        }
        assert!(tall.0 > 2.0 * tall.1, "{tall:?}");
    }

    #[test]
    fn in_ink_a_slope_is_strokes_alone() {
        for kind in [KNOLL, HOLLOW] {
            assert!(!drawn(kind, true).iter().any(|c| matches!(c, PainterCall::FillPath(..))));
            assert!(drawn(kind, true).iter().any(|c| matches!(c, PainterCall::StrokePath(..))));
        }
    }
}
