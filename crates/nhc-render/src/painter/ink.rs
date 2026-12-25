//! Ink on paper: a painter that prints in black, white and grey.
//!
//! [`InkPainter`] wraps any backend and remaps colours on their way
//! through, so every op handler, primitive and prop gets a printed
//! look without knowing of it. Lines turn to ink; fills turn to paper
//! or to a light grey, along a curve that keeps dark things dark.
//! Greens are lightened first: a lawn printed at its own lightness
//! would be a grey slab.
//!
//! [`InkPainter::soft`] does the same for what stands on a map in water
//! colours: fills turn pale and lines turn to brown ink, so that trees,
//! things and roofs belong with the washes they stand on.

use super::{
    Color, FillRule, Paint, Painter, PainterFilter, PathOps, Rect,
    SpriteCacheKey, Stroke, Transform, Vec2,
};

pub struct InkPainter<'a> {
    inner: &'a mut dyn Painter,
    broad: bool,
    soft: bool,
}

impl<'a> InkPainter<'a> {
    pub fn new(inner: &'a mut dyn Painter) -> Self {
        Self { inner, broad: false, soft: false }
    }

    /// In water colours, and not in ink.
    pub fn soft(inner: &'a mut dyn Painter) -> Self {
        Self { inner, broad: false, soft: true }
    }

    fn fill(&self, c: Color) -> Color {
        if self.soft {
            return if self.broad { soft_roof(c) } else { soft_fill(c) };
        }
        if self.broad {
            return grey(0.50 + lightness(c) * 1.05, c.a);
        }
        ink_fill(c)
    }

    fn line(&self, c: Color) -> Color {
        if self.soft {
            return soft_stroke(c);
        }
        if self.broad { grey(0.30 + lightness(c) * 0.4, c.a) }
        else { ink_stroke(c) }
    }
}

fn lightness(c: Color) -> f32 {
    (0.299 * f32::from(c.r) + 0.587 * f32::from(c.g)
        + 0.114 * f32::from(c.b)) / 255.0
}

fn grey(v: f32, a: f32) -> Color {
    let v = (v.clamp(0.0, 1.0) * 255.0).round() as u8;
    Color { r: v, g: v, b: v, a }
}

/// Raise the lightness of a colour, most in the middle: what is black or
/// white stays so. Strong colours lose some of their strength.
fn raised(c: Color, by: f32) -> Color {
    let (h, s, l) = super::rgb_to_hsl(c.r, c.g, c.b);
    // Stone would turn to chalk.
    let by = by * (0.45 + 2.2 * s).min(1.0);
    // The shaded side of a tree would be a hole in the meadow.
    let leaf = (75.0..165.0).contains(&(h * 360.0));
    let l = if leaf && l < 0.4 { l + (0.4 - l) * 0.35 } else { l };
    let l = l + by * l * (1.0 - l);
    let s = if s > 0.4 { 0.4 + (s - 0.4) * 0.6 } else { s };
    let h = h * 360.0;
    let (h, s) = match h {
        // Leaves turn to the yellow greens of the meadows,
        _ if leaf => (75.0 + (h - 75.0) * 0.35, s * 1.05),
        // and wood to ochre, away from pink.
        _ if (15.0..38.0).contains(&h) => (h + (38.0 - h) * 0.45, s),
        // Water is the same everywhere,
        _ if (185.0..230.0).contains(&h) => (199.0 + (h - 199.0) * 0.3, s * 0.85),
        // and red is brick.
        _ if !(15.0..345.0).contains(&h) => (h, s * 0.8),
        _ => (h, s),
    };
    let h = h / 360.0;
    let (r, g, b) = super::hsl_to_rgb(h, s, l);
    Color { r, g, b, a: c.a }
}

/// Fill colour → a wash of it.
pub(crate) fn soft_fill(c: Color) -> Color {
    raised(warm(c), 0.75)
}

/// A roof is the largest thing on a map, and its shaded side was the
/// darkest: both sides are brought nearer to each other and to the paper.
pub(crate) fn soft_roof(c: Color) -> Color {
    let (h, s, l) = super::rgb_to_hsl(c.r, c.g, c.b);
    let (r, g, b) = super::hsl_to_rgb(h, s * 0.8, 0.33 + l * 0.58);
    raised(warm(Color { r, g, b, a: c.a }), 0.15)
}

/// There is no black in the paint box: the darkest is a brown.
fn warm(c: Color) -> Color {
    const DARK: (f32, f32, f32) = (62.0, 52.0, 45.0);
    let own = (lightness(c) * 5.0).min(1.0);
    let to = |c: u8, dark: f32| {
        let c = f32::from(c);
        (c + (dark - c).max(0.0) * (1.0 - own)).round() as u8
    };
    Color { r: to(c.r, DARK.0), g: to(c.g, DARK.1), b: to(c.b, DARK.2), a: c.a }
}

/// Stroke colour → the brown ink of the maps, with a little of its own.
pub(crate) fn soft_stroke(c: Color) -> Color {
    const INK: (f32, f32, f32) = (46.0, 38.0, 32.0);
    let c = raised(c, 0.25);
    // The darker it is, the more it is ink.
    let own = (lightness(c) * 1.6).clamp(0.0, 1.0);
    let to = |c: u8, ink: f32| (ink + (f32::from(c) - ink) * own).round() as u8;
    Color { r: to(c.r, INK.0), g: to(c.g, INK.1), b: to(c.b, INK.2), a: c.a }
}

/// Fill colour → paper, light grey, or ink.
pub(crate) fn ink_fill(c: Color) -> Color {
    let mut l = lightness(c);
    // Water: a wash of its own, or a lake would print as floor.
    if i32::from(c.b) > i32::from(c.r) + 40 && c.b >= c.g && l > 0.25 {
        return grey(0.80 + 0.12 * l, c.a);
    }
    if c.g > c.r && c.g > c.b {
        l *= 1.7;
    }
    grey((l - 0.20) / 0.36, c.a)
}

/// Stroke colour → ink; only near-white strokes stay light.
pub(crate) fn ink_stroke(c: Color) -> Color {
    let l = lightness(c);
    if l > 0.9 { grey(1.0, c.a) } else { grey((l - 0.45) * 0.5, c.a) }
}

impl Painter for InkPainter<'_> {
    fn fill_rect(&mut self, rect: Rect, paint: &Paint) {
        let paint = Paint::solid(self.fill(paint.color));
        self.inner.fill_rect(rect, &paint);
    }
    fn stroke_rect(&mut self, rect: Rect, paint: &Paint, stroke: &Stroke) {
        let paint = Paint::solid(self.line(paint.color));
        self.inner.stroke_rect(
            rect, &paint, stroke,
        );
    }
    fn fill_circle(&mut self, cx: f32, cy: f32, r: f32, paint: &Paint) {
        let paint = Paint::solid(self.fill(paint.color));
        self.inner.fill_circle(
            cx, cy, r, &paint,
        );
    }
    fn fill_ellipse(
        &mut self, cx: f32, cy: f32, rx: f32, ry: f32, paint: &Paint,
    ) {
        let paint = Paint::solid(self.fill(paint.color));
        self.inner.fill_ellipse(
            cx, cy, rx, ry, &paint,
        );
    }
    fn fill_polygon(
        &mut self, vertices: &[Vec2], paint: &Paint, fill_rule: FillRule,
    ) {
        let paint = Paint::solid(self.fill(paint.color));
        self.inner.fill_polygon(
            vertices, &paint, fill_rule,
        );
    }
    fn stroke_polyline(
        &mut self, vertices: &[Vec2], paint: &Paint, stroke: &Stroke,
    ) {
        let paint = Paint::solid(self.line(paint.color));
        self.inner.stroke_polyline(
            vertices, &paint, stroke,
        );
    }
    fn fill_path(
        &mut self, path: &PathOps, paint: &Paint, fill_rule: FillRule,
    ) {
        let paint = Paint::solid(self.fill(paint.color));
        self.inner.fill_path(
            path, &paint, fill_rule,
        );
    }
    fn stroke_path(
        &mut self, path: &PathOps, paint: &Paint, stroke: &Stroke,
    ) {
        let paint = Paint::solid(self.line(paint.color));
        self.inner.stroke_path(
            path, &paint, stroke,
        );
    }
    fn begin_group(&mut self, opacity: f32) {
        self.inner.begin_group(opacity);
    }
    fn end_group(&mut self) {
        self.inner.end_group();
    }
    fn push_clip(&mut self, path: &PathOps, fill_rule: FillRule) {
        self.inner.push_clip(path, fill_rule);
    }
    fn pop_clip(&mut self) {
        self.inner.pop_clip();
    }
    fn push_transform(&mut self, transform: Transform) {
        self.inner.push_transform(transform);
    }
    fn pop_transform(&mut self) {
        self.inner.pop_transform();
    }
    fn stamp_cached_sprite(
        &mut self,
        key: SpriteCacheKey,
        bbox: Rect,
        anchor_x: f32,
        anchor_y: f32,
        builder: &mut dyn FnMut(&mut dyn Painter),
    ) {
        let (broad, soft) = (self.broad, self.soft);
        self.inner.stamp_cached_sprite(
            key, bbox, anchor_x, anchor_y,
            &mut |p| {
                let mut ink = InkPainter::new(p);
                ink.broad = broad;
                ink.soft = soft;
                builder(&mut ink);
            },
        );
    }
    fn set_broad(&mut self, broad: bool) -> bool {
        self.broad = broad;
        !self.soft
    }
    fn push_filter(&mut self, filter: PainterFilter) {
        self.inner.push_filter(filter);
    }
    fn pop_filter(&mut self) {
        self.inner.pop_filter();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const fn rgb(r: u8, g: u8, b: u8) -> Color {
        Color { r, g, b, a: 1.0 }
    }

    #[test]
    fn everything_turns_grey_and_keeps_its_opacity() {
        for c in [rgb(0xC8, 0x40, 0x30), rgb(0x4A, 0x78, 0x88)] {
            for out in [ink_fill(c), ink_stroke(c)] {
                assert_eq!((out.r, out.r), (out.g, out.b));
            }
        }
        let faint = Color { r: 9, g: 9, b: 9, a: 0.3 };
        assert_eq!(ink_fill(faint).a, 0.3);
    }

    #[test]
    fn roofs_stay_light_enough_to_write_on() {
        let mut mock = crate::painter::test_util::MockPainter::default();
        let mut ink = InkPainter::new(&mut mock);
        let shade = rgb(0x2E, 0x22, 0x18);
        assert!(ink.fill(shade).r < 20);
        ink.set_broad(true);
        assert!(ink.fill(shade).r > 0x90);
    }

    #[test]
    fn the_two_sides_of_a_soft_roof_are_near_each_other() {
        let (sun, shade) = (rgb(0xa0, 0x70, 0x40), rgb(0x50, 0x38, 0x20));
        let (a, b) = (soft_roof(sun), soft_roof(shade));
        assert!(lightness(b) > 0.4 && lightness(a) > lightness(b) + 0.05);
        assert!(lightness(a) - lightness(b) < lightness(sun) - lightness(shade));
    }

    #[test]
    fn soft_tones_are_pale_but_keep_white_and_hue() {
        let leaf = rgb(0x6B, 0x8A, 0x56);
        let soft = soft_fill(leaf);
        assert!(lightness(soft) > lightness(leaf) + 0.12);
        assert!(soft.g > soft.r && soft.r > soft.b, "still green: {soft:?}");
        assert!(soft_fill(rgb(255, 255, 255)).r > 250);
        let dark = soft_fill(rgb(0, 0, 0));
        assert!(dark.r > dark.b && dark.b > 30, "brown, not black: {dark:?}");
        let line = soft_stroke(rgb(0, 0, 0));
        assert!(line.r > line.b && line.r < 0x40, "brown ink: {line:?}");
        let mut mock = crate::painter::test_util::MockPainter::default();
        assert!(!InkPainter::soft(&mut mock).set_broad(true), "it is no print");
    }

    #[test]
    fn floors_are_paper_and_walls_are_ink() {
        assert_eq!(ink_fill(rgb(0xF5, 0xEB, 0xD8)).r, 255, "cave floor");
        assert_eq!(ink_fill(rgb(0x6F, 0x8F, 0x50)).r, 255, "grass");
        let water = ink_fill(rgb(0x7B, 0xA8, 0xC8)).r;
        assert!((0xC0..0xE8).contains(&water), "a grey wash: {water}");
        assert!(ink_stroke(rgb(0x98, 0x8D, 0x7A)).r < 20, "walls");
        assert!(ink_fill(rgb(0x2A, 0x24, 0x1C)).r < 20, "outlines");
    }
}
