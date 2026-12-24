//! Openings pass: doors, gates and gaps drawn on the wall line.
//!
//! The wall painters stroke whole outlines and the browser lays its
//! own doors on top, so a plain render leaves every room closed. Maps
//! that leave the game ask for this pass (`RenderOptions::doors`): it
//! runs after every other op, opens the wall at each `Cut`, and draws
//! what stands in the opening according to its `CutStyle`.
//!
//! Palisades and fortifications read their cuts themselves and are
//! skipped here.

use crate::ir::{CutStyle, FloorIR, Op, WallTreatment};
use crate::painter::material::{substance_color, Family, PaletteRole};
use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOp, PathOps,
    Stroke, Vec2,
};

use super::material_from_fb;

const INK: Color = Color { r: 0, g: 0, b: 0, a: 1.0 };
const PAPER: Color = Color { r: 0xFF, g: 0xFF, b: 0xFF, a: 1.0 };

/// Local frame of one opening: `u` runs along the wall, `v` across it.
struct Frame {
    mid: Vec2,
    u: Vec2,
    v: Vec2,
    len: f32,
}

impl Frame {
    fn new(a: (f32, f32), b: (f32, f32)) -> Option<Self> {
        let (dx, dy) = (b.0 - a.0, b.1 - a.1);
        let len = (dx * dx + dy * dy).sqrt();
        if len < 1e-3 {
            return None;
        }
        let u = Vec2::new(dx / len, dy / len);
        Some(Self {
            mid: Vec2::new((a.0 + b.0) / 2.0, (a.1 + b.1) / 2.0),
            u,
            v: Vec2::new(-u.y, u.x),
            len,
        })
    }

    fn at(&self, along: f32, across: f32) -> Vec2 {
        Vec2::new(
            self.mid.x + self.u.x * along + self.v.x * across,
            self.mid.y + self.u.y * along + self.v.y * across,
        )
    }

    /// A box centred on the wall line, `along` x `across`, moved by
    /// `shift` along the wall.
    fn block(&self, along: f32, across: f32, shift: f32) -> [Vec2; 4] {
        let (a, c) = (along / 2.0, across / 2.0);
        [
            self.at(shift - a, -c),
            self.at(shift + a, -c),
            self.at(shift + a, c),
            self.at(shift - a, c),
        ]
    }
}

fn fill(painter: &mut dyn Painter, poly: &[Vec2], color: Color) {
    painter.fill_polygon(poly, &Paint::solid(color), FillRule::Winding);
}

fn outline(painter: &mut dyn Painter, poly: &[Vec2], width: f32) {
    let mut path = PathOps::new();
    path.move_to(poly[0]);
    for p in &poly[1..] {
        path.line_to(*p);
    }
    path.close();
    painter.stroke_path(
        &path,
        &Paint::solid(INK),
        &Stroke {
            width,
            line_cap: LineCap::Butt,
            line_join: LineJoin::Miter,
        },
    );
}

fn line(painter: &mut dyn Painter, a: Vec2, b: Vec2, width: f32) {
    let mut path = PathOps::new();
    path.move_to(a);
    path.line_to(b);
    painter.stroke_path(
        &path,
        &Paint::solid(INK),
        &Stroke {
            width,
            line_cap: LineCap::Butt,
            line_join: LineJoin::Miter,
        },
    );
}

/// What stands in an opening: the leaf's colour and size, as shares
/// of the opening (along) and pixels (across).
fn leaf(style: CutStyle) -> (Color, f32, f32) {
    let wood = substance_color(Family::Wood, 0, 1, PaletteRole::Base);
    let oak = substance_color(Family::Wood, 1, 2, PaletteRole::Base);
    let grey = |v: u8| Color { r: v, g: v, b: v, a: 1.0 };
    match style {
        CutStyle::DoorStone => (grey(0xC8), 0.80, 13.0),
        CutStyle::DoorIron => (grey(0x8C), 0.72, 8.0),
        CutStyle::DoorIronBanded => (oak, 0.72, 10.0),
        CutStyle::DoorWoodOak => (oak, 0.72, 10.0),
        CutStyle::DoorBronze => {
            (Color { r: 0xB0, g: 0x8D, b: 0x57, a: 1.0 }, 0.72, 9.0)
        }
        CutStyle::DoorMagical => (PAPER, 0.72, 10.0),
        _ => (wood, 0.72, 10.0),
    }
}

/// Draw one opening over the wall already on the canvas.
pub(crate) fn draw_opening(
    a: (f32, f32),
    b: (f32, f32),
    style: CutStyle,
    wall_width: f32,
    floor: Color,
    painter: &mut dyn Painter,
) {
    let Some(f) = Frame::new(a, b) else { return };
    // The wall's own thickness stays at both ends, as jambs.
    let clear = (f.len - wall_width).max(4.0);

    if style == CutStyle::DoorSecret {
        draw_secret(&f, wall_width, floor, painter);
        return;
    }
    fill(painter, &f.block(clear, wall_width + 1.5, 0.0), floor);
    match style {
        CutStyle::None => {}
        CutStyle::Archway => {
            for side in [-1.0, 1.0] {
                let jamb = f.block(5.0, 9.0, side * (clear / 2.0 - 1.5));
                fill(painter, &jamb, INK);
            }
        }
        CutStyle::PortcullisGate => {
            let n = 5;
            for i in 0..n {
                let t = (i as f32 + 0.5) / n as f32 - 0.5;
                let c = f.at(t * clear, 0.0);
                painter.fill_circle(c.x, c.y, 1.9, &Paint::solid(INK));
            }
        }
        CutStyle::DoorIris => draw_iris(&f, clear, painter),
        CutStyle::DoorSliding => {
            // Two leaves that meet, thinner than the wall they slide into.
            for side in [-1.0, 1.0] {
                let leaf = f.block(
                    clear / 2.0 - 0.8, 4.6, side * (clear / 4.0 + 0.4));
                fill(painter, &leaf, PAPER);
                outline(painter, &leaf, 1.3);
                jamb(&f, side, clear, wall_width, painter);
            }
        }
        CutStyle::DoorBlast => {
            let half = wall_width.max(9.0) / 2.0 + 1.5;
            let block = f.block(clear + 2.0, half * 2.0, 0.0);
            fill(painter, &block, Color { r: 0x9C, g: 0xA4, b: 0xAC, a: 1.0 });
            outline(painter, &block, 1.8);
            // The teeth of the two leaves.
            let teeth = [-1.0, -0.5, 0.0, 0.5, 1.0];
            let mut seam = PathOps::new();
            for (i, t) in teeth.iter().enumerate() {
                let p = f.at(if i % 2 == 0 { -2.6 } else { 2.6 }, t * half);
                if i == 0 { seam.move_to(p) } else { seam.line_to(p) };
            }
            painter.stroke_path(
                &seam, &Paint::solid(INK), &Stroke { width: 1.6, ..Stroke::default() });
        }
        CutStyle::Window => {
            // The sill on both faces, and the pane between them.
            let face = (wall_width / 2.0 - 0.6).max(2.0);
            let half = clear / 2.0;
            for across in [-face, face] {
                line(painter, f.at(-half, across), f.at(half, across), 1.1);
            }
            line(painter, f.at(-half, 0.0), f.at(half, 0.0), 1.1);
            for side in [-1.0, 1.0] {
                line(painter, f.at(side * half, -face - 0.5),
                     f.at(side * half, face + 0.5), 1.6);
            }
        }
        CutStyle::ForceField => {
            let n = (clear / 4.0).round().max(3.0) as i32;
            for i in 0..n {
                let t = (i as f32 + 0.5) / n as f32 - 0.5;
                for across in [-1.6, 1.6] {
                    let shift = if across > 0.0 { 0.25 } else { -0.25 };
                    let c = f.at((t + shift / n as f32) * clear, across);
                    painter.fill_circle(c.x, c.y, 0.95, &Paint::solid(INK));
                }
            }
            for side in [-1.0, 1.0] {
                jamb(&f, side, clear, wall_width + 3.0, painter);
            }
        }
        _ => {
            let (color, share, depth) = leaf(style);
            let along = f.len * share;
            // Wall stubs reach the leaf from both jambs.
            line(painter, f.at(-f.len / 2.0, 0.0),
                 f.at(-along / 2.0, 0.0), wall_width.min(5.0));
            line(painter, f.at(along / 2.0, 0.0),
                 f.at(f.len / 2.0, 0.0), wall_width.min(5.0));
            let block = f.block(along, depth, 0.0);
            fill(painter, &block, color);
            outline(painter, &block, 1.6);
            let half = depth / 2.0;
            match style {
                CutStyle::WoodGate => {
                    line(painter, f.at(0.0, -half), f.at(0.0, half), 1.6);
                }
                CutStyle::DoorIron => {
                    line(painter, f.at(-along / 2.0, 0.0),
                         f.at(along / 2.0, 0.0), 1.2);
                }
                CutStyle::DoorIronBanded => {
                    for t in [-0.25, 0.25] {
                        line(painter, f.at(along * t, -half),
                             f.at(along * t, half), 2.2);
                    }
                }
                CutStyle::DoorMagical => {
                    let star = [
                        f.at(-5.0, 0.0), f.at(0.0, -half + 1.0),
                        f.at(5.0, 0.0), f.at(0.0, half - 1.0),
                    ];
                    fill(painter, &star, INK);
                }
                _ => {}
            }
        }
    }
}

/// The post at one side of an opening.
fn jamb(f: &Frame, side: f32, clear: f32, across: f32, painter: &mut dyn Painter) {
    let post = f.block(3.0, across + 1.0, side * (clear / 2.0 + 0.6));
    fill(painter, &post, INK);
}

/// Blades that close on the middle of the opening.
fn draw_iris(f: &Frame, clear: f32, painter: &mut dyn Painter) {
    const BLADES: usize = 6;
    let r = clear * 0.40;
    for side in [-1.0, 1.0] {
        line(painter, f.at(side * r, 0.0), f.at(side * f.len / 2.0, 0.0), 5.0);
    }
    painter.fill_circle(f.mid.x, f.mid.y, r + 1.0, &Paint::solid(INK));
    painter.fill_circle(f.mid.x, f.mid.y, r - 0.7, &Paint::solid(PAPER));
    let at = |a: f32, r: f32| f.at(r * a.cos(), r * a.sin());
    for i in 0..BLADES {
        let a = std::f32::consts::TAU * i as f32 / BLADES as f32;
        line(painter, at(a, r), at(a + 1.15, r * 0.30), 1.1);
    }
}

/// A secret door: the wall stays, and the traditional S crosses it.
fn draw_secret(
    f: &Frame,
    wall_width: f32,
    floor: Color,
    painter: &mut dyn Painter,
) {
    line(painter, f.at(-f.len / 2.0, 0.0), f.at(f.len / 2.0, 0.0),
         wall_width);
    painter.fill_circle(f.mid.x, f.mid.y, 9.0, &Paint::solid(floor));
    // Upright on the page whatever the wall's direction.
    let p = |x: f32, y: f32| Vec2::new(f.mid.x + x, f.mid.y + y);
    let mut s = PathOps::new();
    s.move_to(p(3.6, -3.9));
    s.cubic_to(p(2.2, -7.2), p(-4.2, -6.8), p(-3.8, -3.0));
    s.cubic_to(p(-3.4, 0.4), p(3.6, -0.6), p(3.8, 3.0));
    s.cubic_to(p(4.2, 6.8), p(-2.4, 7.2), p(-3.8, 3.9));
    painter.stroke_path(
        &s,
        &Paint::solid(INK),
        &Stroke {
            width: 2.4,
            line_cap: LineCap::Round,
            line_join: LineJoin::Round,
        },
    );
}

const CELL: f32 = 32.0;

/// How far inside the mouth its jaws take over from the wall.
const JAW: f32 = 0.2 * CELL;

/// Where a wall crosses the mouth, at each side of it: places along the
/// cut, nearest to its two ends.
fn crossings(f: &Frame, wall: &PathOps) -> (f32, f32) {
    let local = |p: Vec2| {
        let (dx, dy) = (p.x - f.mid.x, p.y - f.mid.y);
        (dx * f.u.x + dy * f.u.y, dx * f.v.x + dy * f.v.y)
    };
    let mut line: Vec<Vec2> = Vec::new();
    let mut found: Vec<f32> = Vec::new();
    let mut scan = |line: &mut Vec<Vec2>| {
        for pair in line.windows(2) {
            let (a, b) = (local(pair[0]), local(pair[1]));
            if (a.1 + JAW) * (b.1 + JAW) <= 0.0 && a.1 != b.1 {
                let t = (-JAW - a.1) / (b.1 - a.1);
                found.push(a.0 + (b.0 - a.0) * t);
            }
        }
        line.clear();
    };
    for op in &wall.ops {
        match *op {
            PathOp::MoveTo(p) => {
                scan(&mut line);
                line.push(p);
            }
            PathOp::LineTo(p) => line.push(p),
            PathOp::QuadTo(c, p) => {
                let a = *line.last().unwrap_or(&p);
                for i in 1..=8 {
                    let t = i as f32 / 8.0;
                    let m = 1.0 - t;
                    line.push(Vec2::new(
                        m * m * a.x + 2.0 * m * t * c.x + t * t * p.x,
                        m * m * a.y + 2.0 * m * t * c.y + t * t * p.y,
                    ));
                }
            }
            PathOp::CubicTo(c, d, p) => {
                let a = *line.last().unwrap_or(&p);
                for i in 1..=8 {
                    let t = i as f32 / 8.0;
                    let m = 1.0 - t;
                    let (w0, w1, w2, w3) = (
                        m * m * m, 3.0 * m * m * t, 3.0 * m * t * t, t * t * t,
                    );
                    line.push(Vec2::new(
                        w0 * a.x + w1 * c.x + w2 * d.x + w3 * p.x,
                        w0 * a.y + w1 * c.y + w2 * d.y + w3 * p.y,
                    ));
                }
            }
            PathOp::Close => {
                if let Some(first) = line.first().copied() {
                    line.push(first);
                }
                scan(&mut line);
            }
        }
    }
    scan(&mut line);
    let nearest = |end: f32| {
        found
            .iter()
            .copied()
            .filter(|u| (u - end).abs() < 0.8 * CELL)
            .min_by(|a, b| (a - end).abs().total_cmp(&(b - end).abs()))
            .unwrap_or(end)
    };
    (nearest(-f.len / 2.0), nearest(f.len / 2.0))
}

/// The mouth of a cave: its winding wall gives way to the open air
/// between two broken jaws that spread outwards. The cut runs so that
/// the outside is on its `v` side.
fn draw_mouth(
    f: &Frame, wall: &PathOps, wall_width: f32, floor: Color,
    painter: &mut dyn Painter,
) {
    let (from, to) = crossings(f, wall);
    // Spread and height of each break, in tiles.
    let jaw = |start: f32, side: f32| {
        [(0.0, -JAW / CELL), (0.10, 0.10), (0.02, 0.34), (0.24, 0.62),
         (0.20, 0.88), (0.48, 1.20)]
            .map(|(out, v)| f.at(start + side * out * CELL, v * CELL))
    };
    let (left, right) = (jaw(from, -1.0), jaw(to, 1.0));
    // What is cleared reaches a little into the wall's own line, where
    // the old end of the cave bulges.
    let edge = wall_width;
    let mut open = vec![
        f.at(from - edge, -JAW + wall_width * 0.5),
        f.at(from - 0.30 * CELL, 0.50 * CELL),
        f.at(from - 0.75 * CELL, 3.4 * CELL),
        f.at(to + 0.75 * CELL, 3.4 * CELL),
        f.at(to + 0.30 * CELL, 0.50 * CELL),
        f.at(to + edge, -JAW + wall_width * 0.5),
    ];
    open.dedup();
    fill(painter, &open, floor);
    for side in [left, right] {
        let mut path = PathOps::new();
        path.move_to(side[0]);
        for p in &side[1..] {
            path.line_to(*p);
        }
        painter.stroke_path(
            &path,
            &Paint::solid(INK),
            &Stroke {
                width: wall_width,
                line_cap: LineCap::Round,
                line_join: LineJoin::Round,
            },
        );
    }
}

/// Colour of the floor the named region was painted with.
fn floor_color(fir: &FloorIR<'_>, region: &str) -> Color {
    if let Some(ops) = fir.ops() {
        for entry in ops.iter() {
            if entry.op_type() != Op::PaintOp {
                continue;
            }
            let Some(op) = entry.op_as_paint_op() else { continue };
            if op.region_ref() != Some(region) {
                continue;
            }
            if let Some(m) = op.material() {
                let m = material_from_fb(m);
                return substance_color(
                    m.family, m.style, m.tone, PaletteRole::Base,
                );
            }
        }
    }
    PAPER
}

/// A cut of a room's wall: its two ends and the room's floor.
type SharedCut = ((f32, f32), (f32, f32), Color);

/// What shows through an opening of a wall without a floor of its own
/// (a ship's hull): the floor of the room that has the same cut in its
/// wall (a cave out in the rock), or else the paper.
fn seen_through(a: (f32, f32), b: (f32, f32), shared: &[SharedCut]) -> Color {
    let near = |p: (f32, f32), q: (f32, f32)| {
        (p.0 - q.0).abs() < 0.5 && (p.1 - q.1).abs() < 0.5
    };
    shared
        .iter()
        .find(|(c, d, _)| {
            (near(a, *c) && near(b, *d)) || (near(a, *d) && near(b, *c))
        })
        .map_or(PAPER, |(_, _, floor)| *floor)
}

/// The cuts of the walls of every room, with the room's floor.
fn shared_cuts(fir: &FloorIR<'_>) -> Vec<SharedCut> {
    let mut shared = Vec::new();
    let Some(ops) = fir.ops() else { return shared };
    for entry in ops.iter() {
        let Some(op) = entry.op_as_stroke_op() else { continue };
        let (Some(region), Some(cuts)) = (op.region_ref(), op.cuts()) else {
            continue;
        };
        if region.is_empty() || cuts.is_empty() {
            continue;
        }
        let floor = floor_color(fir, region);
        for cut in cuts.iter() {
            if let (Some(a), Some(b)) = (cut.start(), cut.end()) {
                shared.push(((a.x(), a.y()), (b.x(), b.y()), floor));
            }
        }
    }
    shared
}

/// Run the pass over every wall of the floor.
pub(crate) fn draw(
    fir: &FloorIR<'_>,
    painter: &mut dyn Painter,
) {
    let Some(ops) = fir.ops() else { return };
    let shared = shared_cuts(fir);
    for entry in ops.iter() {
        if entry.op_type() != Op::StrokeOp {
            continue;
        }
        let Some(op) = entry.op_as_stroke_op() else { continue };
        let (Some(wm), Some(cuts)) = (op.wall_material(), op.cuts())
        else {
            continue;
        };
        let width = match wm.treatment() {
            WallTreatment::Palisade | WallTreatment::Fortification => {
                continue;
            }
            WallTreatment::Masonry | WallTreatment::Partition => 8.0,
            WallTreatment::Hull => super::hull::HULL_WIDTH,
            WallTreatment::Bulkhead => super::hull::BULKHEAD_WIDTH,
            _ => 5.0,
        };
        let region = op.region_ref().unwrap_or("");
        let floor = floor_color(fir, region);
        if cuts.is_empty() {
            continue;
        }
        let winding = fir.regions().and_then(
            |regions| super::stroke_op::cave_wall(&op, regions));
        for cut in cuts.iter() {
            let (Some(a), Some(b)) = (cut.start(), cut.end()) else {
                continue;
            };
            if let (Some(wall), CutStyle::None) = (&winding, cut.style()) {
                if let Some(f) = Frame::new((a.x(), a.y()), (b.x(), b.y())) {
                    draw_mouth(&f, wall, width, floor, painter);
                }
                continue;
            }
            let (a, b) = ((a.x(), a.y()), (b.x(), b.y()));
            let floor = if region.is_empty() {
                seen_through(a, b, &shared)
            } else {
                floor
            };
            draw_opening(a, b, cut.style(), width, floor, painter);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::test_util::MockPainter;

    fn calls(style: CutStyle) -> usize {
        let mut p = MockPainter::default();
        draw_opening((0.0, 0.0), (0.0, 32.0), style, 5.0, PAPER, &mut p);
        p.calls.len()
    }

    #[test]
    fn a_way_into_the_rock_shows_the_floor_of_the_cave() {
        // The hull has no floor of its own to show in its openings; one
        // shared with a room beyond (a cave in the rock) shows that
        // room's, whichever way round the cut was written.
        let rock = Color { r: 0xF5, g: 0xEB, b: 0xD8, a: 1.0 };
        let shared = [((10.0, 20.0), (40.0, 20.0), rock)];
        assert_eq!(seen_through((40.0, 20.0), (10.0, 20.0), &shared), rock);
        assert_eq!(seen_through((10.2, 20.0), (40.0, 19.9), &shared), rock);
        assert_eq!(seen_through((10.0, 60.0), (40.0, 60.0), &shared), PAPER);
    }

    #[test]
    fn a_gap_only_clears_the_wall() {
        assert_eq!(calls(CutStyle::None), 1);
    }

    #[test]
    fn every_style_draws_something_in_the_gap() {
        for style in [
            CutStyle::WoodGate, CutStyle::PortcullisGate,
            CutStyle::DoorWood, CutStyle::DoorStone, CutStyle::DoorIron,
            CutStyle::DoorSecret, CutStyle::Archway,
            CutStyle::DoorWoodOak, CutStyle::DoorIronBanded,
            CutStyle::DoorMagical, CutStyle::DoorBronze, CutStyle::DoorIris,
            CutStyle::DoorSliding, CutStyle::DoorBlast, CutStyle::ForceField,
            CutStyle::Window,
        ] {
            assert!(calls(style) > 1, "{style:?}");
        }
    }

    #[test]
    fn a_mouth_is_open_ground_between_two_jaws() {
        let mut p = MockPainter::default();
        let f = Frame::new((32.0, 0.0), (0.0, 0.0)).unwrap();
        assert!(f.v.y < 0.0, "a cut that runs west opens northwards");
        // Walls that come up to it off their squares, and a cap.
        let mut wall = PathOps::new();
        wall.move_to(Vec2::new(-4.0, 60.0));
        wall.line_to(Vec2::new(-4.0, -6.0));
        wall.line_to(Vec2::new(30.0, -6.0));
        wall.line_to(Vec2::new(30.0, 60.0));
        let (from, to) = crossings(&f, &wall);
        assert!((from + 14.0).abs() < 0.01 && (to - 20.0).abs() < 0.01);
        draw_mouth(&f, &wall, 5.0, PAPER, &mut p);
        assert_eq!(p.calls.len(), 3);
    }

    #[test]
    fn a_cut_without_length_is_ignored() {
        let mut p = MockPainter::default();
        draw_opening(
            (3.0, 3.0), (3.0, 3.0), CutStyle::DoorWood, 5.0, PAPER,
            &mut p,
        );
        assert!(p.calls.is_empty());
    }
}
