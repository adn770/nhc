//! Stairs, seen from above.
//!
//! Which way they go must be plain at a glance, so the two are not one
//! drawing turned round. A flight **down** is a hole in the floor: a kerb
//! about it, and steps that get narrower and darker until there is only
//! the dark. A flight **up** stands on the floor: it casts a shade, and
//! its steps get wider and lighter as they come nearer to the eye.
//!
//! Both start at the west and lead to the east; turning them is the
//! caller's work (`fixture_op::placement`).

use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOps, Stroke, Vec2,
};

const CELL: f32 = 32.0;
const STEPS: usize = 6;
const OUTLINE: f32 = 1.6;
const STEP_LINE: f32 = 0.9;
/// Half the width of a flight at its near and at its far end.
const UP: (f32, f32) = (8.0, 13.6);
const DOWN: (f32, f32) = (11.6, 5.0);
/// Half the width of the hole of a flight down, with its kerb.
const HOLE: f32 = 11.6;
const KERB: f32 = 14.4;

/// Discriminant matching `StairDirection` in `floor_ir.fbs`.
const DIR_DOWN: u8 = 1;

const INK: Color = Color::rgba(0x1E, 0x1A, 0x16, 1.0);
const DARK: Color = Color::rgba(0x1C, 0x19, 0x18, 1.0);
const SHADE: Color = Color::rgba(0x20, 0x1C, 0x18, 0.26);
const KERB_STONE: Color = Color::rgba(0xD8, 0xD3, 0xC8, 1.0);
/// The first and the last step of each.
const UP_TONES: (f32, f32) = (150.0, 255.0);
const DOWN_TONES: (f32, f32) = (214.0, 48.0);

fn stroke(width: f32) -> Stroke {
    Stroke {
        width,
        line_cap: LineCap::Round,
        line_join: LineJoin::Round,
    }
}

/// The stone of step `i` of `n`: a grey with a little warmth.
fn tone((from, to): (f32, f32), i: usize, n: usize) -> Color {
    let v = from + (to - from) * i as f32 / (n - 1) as f32;
    Color::rgb(v as u8, (v * 0.98) as u8, (v * 0.94) as u8)
}

fn shape(painter: &mut dyn Painter, points: &[Vec2], fill: Color, width: f32) {
    let mut path = PathOps::with_capacity(points.len() + 1);
    for (i, p) in points.iter().enumerate() {
        if i == 0 { path.move_to(*p) } else { path.line_to(*p) };
    }
    path.close();
    painter.fill_path(&path, &Paint::solid(fill), FillRule::Winding);
    if width > 0.0 {
        painter.stroke_path(&path, &Paint::solid(INK), &stroke(width));
    }
}

/// Straight flights: `(x, y, direction)` of each.
pub fn paint_stairs(painter: &mut dyn Painter, stairs: &[(i32, i32, u8)]) {
    for &(x, y, direction) in stairs {
        let left = x as f32 * CELL;
        let middle = (y as f32 + 0.5) * CELL;
        if direction == DIR_DOWN {
            flight_down(painter, left, middle);
        } else {
            flight_up(painter, left, middle);
        }
    }
}

fn across(x0: f32, h0: f32, x1: f32, h1: f32, y: f32) -> [Vec2; 4] {
    [Vec2::new(x0, y - h0), Vec2::new(x1, y - h1),
     Vec2::new(x1, y + h1), Vec2::new(x0, y + h0)]
}

/// Where the steps of a flight begin and end, each `grow` times as long
/// as the one before.
fn edges(from: f32, to: f32, grow: f32) -> [f32; STEPS + 1] {
    let all: f32 = (0..STEPS).map(|i| grow.powi(i as i32)).sum();
    let mut out = [from; STEPS + 1];
    for i in 0..STEPS {
        out[i + 1] = out[i] + (to - from) * grow.powi(i as i32) / all;
    }
    out
}

fn flight_up(painter: &mut dyn Painter, left: f32, y: f32) {
    let (x0, x1) = (left + 1.6, left + CELL - 1.6);
    let half = |x: f32| UP.0 + (UP.1 - UP.0) * (x - x0) / (x1 - x0);
    // The higher, the longer its shade.
    shape(painter, &across(x0 + 2.0, UP.0, x1 + 3.4, UP.1 + 4.4, y), SHADE, 0.0);
    let at = edges(x0, x1, 1.13);
    for i in 0..STEPS {
        let (a, b) = (at[i], at[i + 1]);
        shape(painter, &across(a, half(a), b, half(b), y),
              tone(UP_TONES, i, STEPS), STEP_LINE);
        if i > 0 {
            // The step above it stands over this edge.
            let lip = a - 1.5;
            shape(painter, &across(lip, half(lip), a, half(a), y), SHADE, 0.0);
        }
    }
    outline(painter, &across(x0, UP.0, x1, UP.1, y), 1.9);
}

fn flight_down(painter: &mut dyn Painter, left: f32, y: f32) {
    let (x0, x1) = (left + 1.6, left + CELL - 1.6);
    let end = x1 - 2.8;
    shape(painter, &across(x0, KERB, x1, KERB, y), KERB_STONE, OUTLINE);
    shape(painter, &across(x0, HOLE, end, HOLE, y), DARK, STEP_LINE);
    // They stop short of the end, where nothing can be seen.
    let last = end - 4.0;
    let half = |x: f32| DOWN.0 + (DOWN.1 - DOWN.0) * (x - x0) / (last - x0);
    let at = edges(x0, last, 0.88);
    for i in 0..STEPS {
        let (a, b) = (at[i], at[i + 1]);
        shape(painter, &across(a, half(a), b, half(b), y),
              tone(DOWN_TONES, i, STEPS), STEP_LINE);
    }
}

fn outline(painter: &mut dyn Painter, points: &[Vec2], width: f32) {
    let mut path = PathOps::with_capacity(points.len() + 1);
    for (i, p) in points.iter().enumerate() {
        if i == 0 { path.move_to(*p) } else { path.line_to(*p) };
    }
    path.close();
    painter.stroke_path(&path, &Paint::solid(INK), &stroke(width));
}

/// A spiral stair: steps about a newel, from the west round to the west
/// again. It climbs clockwise, so seen from above it goes down the other
/// way round: both floors draw the same stair. Up and down differ as in
/// a straight flight.
pub fn paint_spiral_stair(
    painter: &mut dyn Painter, (x, y, direction): (i32, i32, u8),
) {
    const TREADS: usize = 11;
    const SWEEP: f32 = std::f32::consts::TAU * 0.92;
    let down = direction == DIR_DOWN;
    let cx = (x as f32 + 0.5) * CELL;
    let cy = (y as f32 + 0.5) * CELL;
    let newel = CELL * 0.08;
    let (from, to, sweep, tones) = if down {
        (CELL * 0.42, CELL * 0.20, -SWEEP, DOWN_TONES)
    } else {
        (CELL * 0.24, CELL * 0.48, SWEEP, UP_TONES)
    };
    let point = |t: f32, r: f32| {
        let angle = std::f32::consts::PI + sweep * t;
        Vec2::new(cx + r * angle.cos(), cy + r * angle.sin())
    };
    // The part of the stair between two of its turns.
    let wedge = |t0: f32, t1: f32, more: f32| {
        let mut points = vec![point(t0, newel)];
        for i in 0..=4 {
            let t = t0 + (t1 - t0) * i as f32 / 4.0;
            points.push(point(t, from + (to - from) * t + more * t));
        }
        points.push(point(t1, newel));
        points
    };
    if down {
        let ring = |r: f32| -> Vec<Vec2> {
            (0..32).map(|i| {
                let a = std::f32::consts::TAU * i as f32 / 32.0;
                Vec2::new(cx + r * a.cos(), cy + r * a.sin())
            }).collect()
        };
        shape(painter, &ring(CELL * 0.49), KERB_STONE, OUTLINE);
        shape(painter, &ring(CELL * 0.42), DARK, STEP_LINE);
    }
    let each = 1.0 / TREADS as f32;
    if !down {
        for i in 0..TREADS {
            let t = i as f32 * each;
            shape(painter, &wedge(t, t + each, CELL * 0.12), SHADE, 0.0);
        }
    }
    for i in 0..TREADS {
        let t = i as f32 * each;
        shape(painter, &wedge(t, t + each, 0.0), tone(tones, i, TREADS),
              STEP_LINE);
    }
    painter.fill_circle(cx, cy, newel, &Paint::solid(INK));
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::test_util::{MockPainter, PainterCall};
    use crate::painter::PathOp;

    /// The opaque fills, in order: (lightness, least x, height).
    fn fills(p: &MockPainter) -> Vec<(u8, f32, f32)> {
        p.calls.iter().filter_map(|call| match call {
            PainterCall::FillPath(path, paint, ..) if paint.color.a == 1.0 => {
                let points: Vec<Vec2> = path.ops.iter().filter_map(|op| match op {
                    PathOp::MoveTo(q) | PathOp::LineTo(q) => Some(*q),
                    _ => None,
                }).collect();
                let low = |f: fn(&Vec2) -> f32| {
                    points.iter().map(f).fold(f32::MAX, f32::min)
                };
                let high = points.iter().map(|q| q.y).fold(f32::MIN, f32::max);
                Some((paint.color.r, low(|q| q.x), high - low(|q| q.y)))
            }
            _ => None,
        }).collect()
    }

    fn flight(direction: u8) -> Vec<(u8, f32, f32)> {
        let mut p = MockPainter::default();
        paint_stairs(&mut p, &[(0, 0, direction)]);
        fills(&p)
    }

    fn spiral(direction: u8) -> Vec<(u8, f32, f32)> {
        let mut p = MockPainter::default();
        paint_spiral_stair(&mut p, (0, 0, direction));
        fills(&p)
    }

    #[test]
    fn going_up_gets_lighter_and_wider() {
        let steps = flight(0);
        assert_eq!(steps.len(), STEPS);
        for pair in steps.windows(2) {
            assert!(pair[1].0 > pair[0].0 && pair[1].1 > pair[0].1
                    && pair[1].2 > pair[0].2, "{pair:?}");
        }
    }

    #[test]
    fn going_down_gets_narrower_and_ends_in_the_dark() {
        let all = flight(1);
        let (hole, steps) = (all[1], &all[2..]);
        assert!(hole.0 < 40, "a dark hole under the steps: {hole:?}");
        assert_eq!(steps.len(), STEPS);
        for pair in steps.windows(2) {
            assert!(pair[1].0 < pair[0].0 && pair[1].1 > pair[0].1
                    && pair[1].2 < pair[0].2, "{pair:?}");
        }
        assert!(steps[STEPS - 1].0 < 60);
    }

    #[test]
    fn a_spiral_darkens_down_and_lightens_up() {
        let (up, down) = (spiral(0), spiral(1));
        assert!(up.windows(2).all(|p| p[1].0 > p[0].0));
        assert!(down[2..].windows(2).all(|p| p[1].0 < p[0].0));
        assert!(down[1].0 < 40);
    }

    #[test]
    fn no_stairs_nothing_drawn() {
        let mut p = MockPainter::default();
        paint_stairs(&mut p, &[]);
        assert!(p.calls.is_empty());
    }
}
