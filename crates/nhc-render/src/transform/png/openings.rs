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
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOps, Stroke,
    Vec2,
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

/// Run the pass over every wall of the floor.
pub(crate) fn draw(
    fir: &FloorIR<'_>,
    painter: &mut dyn Painter,
) {
    let Some(ops) = fir.ops() else { return };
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
            _ => 5.0,
        };
        let floor = floor_color(fir, op.region_ref().unwrap_or(""));
        for cut in cuts.iter() {
            let (Some(a), Some(b)) = (cut.start(), cut.end()) else {
                continue;
            };
            draw_opening(
                (a.x(), a.y()), (b.x(), b.y()), cut.style(), width,
                floor, painter,
            );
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
            CutStyle::DoorMagical, CutStyle::DoorBronze,
        ] {
            assert!(calls(style) > 1, "{style:?}");
        }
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
