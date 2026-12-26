//! Props seen from above: furniture and landmarks for maps.
//!
//! `fixture_op.rs` paints many fixtures in side view (an altar, a
//! statue, a barrel), which suits a screen but not a floor plan. This
//! module paints plan views of those, chosen by setting
//! [`PLAN`] in `Anchor.variant`, and the fixture kinds that only exist
//! in plan view. Every shape has a dark outline, so that it still
//! reads when a map is printed in ink.
//!
//! Shapes are given in the unit tile, facing south: the front of a
//! thing is towards `y = 1`. Turning and placing is the caller's work.
//!
//! A thing may be several tiles long or deep (`Anchor.scale`, see
//! [`extent`]). It stretches like a frame: what lies near its edges
//! moves out with them and what lies in the middle stays, so the lines
//! keep their weight and round things stay round. Things that are a
//! row of equal parts repeat instead.

use super::bridges;
use super::relief;
use super::skeletons;
use super::webs;
use super::prop_shapes::{Prop, Shape, PROPS};
use crate::ir::{Anchor, FixtureKind};
use crate::primitives::tree;
use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOps, Stroke,
    Transform, Vec2,
};

const CELL: f32 = 32.0;

/// `Anchor.variant` flag: paint the plan view.
pub(crate) const PLAN: u8 = 0x80;

pub(super) const INK: Color = Color::rgba(0x2A, 0x24, 0x1C, 1.0);
pub(super) const STONE: Color = Color::rgba(0xD4, 0xD0, 0xC6, 1.0);
pub(super) const STONE_DARK: Color = Color::rgba(0xA4, 0x9E, 0x92, 1.0);
pub(super) const WOOD: Color = Color::rgba(0xB0, 0x86, 0x56, 1.0);
pub(super) const WOOD_DARK: Color = Color::rgba(0x7C, 0x58, 0x34, 1.0);
pub(super) const IRON: Color = Color::rgba(0x6C, 0x70, 0x74, 1.0);
pub(super) const BRASS: Color = Color::rgba(0xC8, 0xA2, 0x4C, 1.0);
pub(super) const CLOTH: Color = Color::rgba(0xA8, 0x44, 0x3C, 1.0);
pub(super) const LINEN: Color = Color::rgba(0xF0, 0xEA, 0xDA, 1.0);
pub(super) const CANVAS_SHADE: Color = Color::rgba(0xD6, 0xC8, 0xA4, 1.0);
pub(super) const FLAME: Color = Color::rgba(0xF2, 0x9C, 0x38, 1.0);
pub(super) const CRYSTAL: Color = Color::rgba(0xA8, 0xD8, 0xD4, 1.0);
pub(super) const GLOW: Color = Color::rgba(0x9A, 0x8C, 0xD8, 1.0);

/// Kinds that have a plan view besides their side view.
pub(crate) fn has_plan(kind: FixtureKind) -> bool {
    matches!(
        kind,
        FixtureKind::Altar | FixtureKind::Statue | FixtureKind::Pillar
            | FixtureKind::Pedestal | FixtureKind::Barrel
            | FixtureKind::Brazier | FixtureKind::Chest
            | FixtureKind::Gravestone | FixtureKind::Bed
            | FixtureKind::Bookshelf | FixtureKind::Table
            | FixtureKind::Chair | FixtureKind::Tent
            | FixtureKind::Trapdoor | FixtureKind::Boulder
    )
}

/// Kinds that this module alone paints.
pub(crate) fn is_prop(kind: FixtureKind) -> bool {
    kind.0 >= FixtureKind::Sarcophagus.0 && kind.0 <= FixtureKind::Prop.0
}

/// The names of the data props, in wire order.
pub fn prop_names() -> Vec<&'static str> {
    PROPS.iter().map(|p| p.name).collect()
}

/// Draw the prop called `name` about the origin, `size` units wide and
/// turned `degrees` clockwise. False when there is none of that name.
pub(crate) fn portrait(
    name: &str, size: f32, degrees: f32, painter: &mut dyn Painter,
) -> bool {
    let Some(index) = PROPS.iter().position(|p| p.name == name) else {
        return false;
    };
    let anchor = Anchor::new(
        0, 0, (index % 256) as u8, 0, 0, 0, (index / 256) as _, 0, 0);
    let by = size / CELL;
    painter.push_transform(
        Transform::rotate(degrees.to_radians())
            .pre_concat(Transform::scale(by, by))
            .pre_concat(Transform::translate(-CELL / 2.0, -CELL / 2.0)));
    paint(FixtureKind::Prop, &anchor, 1.0, painter);
    painter.pop_transform();
    true
}

/// Drawing surface in unit-tile coordinates.
struct Tile<'a> {
    painter: &'a mut dyn Painter,
    x: f32,
    y: f32,
    /// How far each edge is moved out, in tiles.
    out: (f32, f32),
    /// Share of their width that the lines keep.
    pen: f32,
}

/// Grown past three times its size a thing is a machine or a boat, and
/// its outline would be as thick as a wall: the pen stays at twice.
fn pen(scale: f32) -> f32 {
    if scale > 3.0 { 2.0 / scale } else { 1.0 }
}

/// Part of a tile, at each side, that moves out with the edge.
const RIM: f32 = 0.35;

fn pulled(v: f32, out: f32) -> f32 {
    if v < RIM {
        v - out
    } else if v > 1.0 - RIM {
        v + out
    } else {
        v
    }
}

/// Length and depth in tiles: half tiles beyond the first, in the low
/// and the high half of `Anchor.scale`.
pub(crate) fn extent(scale: u8) -> (f32, f32) {
    (
        1.0 + f32::from(scale & 0x0F) / 2.0,
        1.0 + f32::from(scale >> 4) / 2.0,
    )
}

/// Kinds here made of equal parts, which repeat when they are long.
fn repeats(kind: FixtureKind, variant: u16) -> bool {
    match kind {
        FixtureKind::Bars | FixtureKind::Bookshelf
            | FixtureKind::WeaponRack => true,
        FixtureKind::Prop => PROPS
            .get(variant as usize)
            .is_some_and(|p| p.repeats),
        _ => false,
    }
}

impl Tile<'_> {
    fn at(&self, x: f32, y: f32) -> Vec2 {
        Vec2::new(
            self.x + pulled(x, self.out.0) * CELL,
            self.y + pulled(y, self.out.1) * CELL,
        )
    }

    fn prop(&mut self, prop: &Prop) {
        for shape in prop.shapes {
            match *shape {
                Shape::R(x0, y0, x1, y1, fill, w) => {
                    self.rect(x0, y0, x1, y1, fill, w);
                }
                Shape::D(x, y, r, fill, w) => self.disc(x, y, r, fill, w),
                Shape::E(x, y, rx, ry, fill, w) => {
                    let points: Vec<(f32, f32)> = (0..24)
                        .map(|i| {
                            let a = std::f32::consts::TAU * i as f32 / 24.0;
                            (x + rx * a.cos(), y + ry * a.sin())
                        })
                        .collect();
                    self.shape(&points, fill, w);
                }
                Shape::P(points, fill, w) => self.shape(points, fill, w),
                Shape::L(points, w) => self.line(points, w),
                Shape::S(n, outer, inner, fill, w) => {
                    self.shape(&ring(n, outer, inner, 0.0), fill, w);
                }
                Shape::O(r, w) => {
                    for i in 0..10 {
                        let arc: Vec<(f32, f32)> = (0..4)
                            .map(|j| {
                                let a = std::f32::consts::TAU
                                    * (i as f32 + j as f32 * 0.19) / 10.0;
                                (0.5 + r * a.cos(), 0.5 + r * a.sin())
                            })
                            .collect();
                        self.line(&arc, w);
                    }
                }
            }
        }
    }

    fn shape(&mut self, points: &[(f32, f32)], fill: Color, width: f32) {
        let width = width * self.pen;
        let mut path = PathOps::new();
        for (i, (x, y)) in points.iter().enumerate() {
            let p = self.at(*x, *y);
            if i == 0 { path.move_to(p) } else { path.line_to(p) };
        }
        path.close();
        self.painter.fill_path(
            &path, &Paint::solid(fill), FillRule::Winding,
        );
        if width > 0.0 {
            self.painter.stroke_path(
                &path, &Paint::solid(INK), &stroke(width),
            );
        }
    }

    fn rect(
        &mut self, x0: f32, y0: f32, x1: f32, y1: f32, fill: Color,
        width: f32,
    ) {
        self.shape(&[(x0, y0), (x1, y0), (x1, y1), (x0, y1)], fill, width);
    }

    /// Dark disc with the filled one inside: an outlined circle.
    fn disc(&mut self, x: f32, y: f32, r: f32, fill: Color, width: f32) {
        let width = width * self.pen;
        let c = self.at(x, y);
        let r = r * CELL;
        if width > 0.0 {
            self.painter.fill_circle(
                c.x, c.y, r + width / 2.0, &Paint::solid(INK),
            );
        }
        self.painter.fill_circle(
            c.x, c.y, (r - width / 2.0).max(0.1), &Paint::solid(fill),
        );
    }

    fn line(&mut self, points: &[(f32, f32)], width: f32) {
        let width = width * self.pen;
        let mut path = PathOps::new();
        for (i, (x, y)) in points.iter().enumerate() {
            let p = self.at(*x, *y);
            if i == 0 { path.move_to(p) } else { path.line_to(p) };
        }
        self.painter.stroke_path(
            &path, &Paint::solid(INK), &stroke(width),
        );
    }
}

fn stroke(width: f32) -> Stroke {
    Stroke {
        width,
        line_cap: LineCap::Round,
        line_join: LineJoin::Round,
    }
}

/// Points of a regular star or polygon around the tile's centre.
fn ring(n: usize, outer: f32, inner: f32, turn: f32) -> Vec<(f32, f32)> {
    let steps = if (outer - inner).abs() < 1e-6 { n } else { n * 2 };
    (0..steps)
        .map(|i| {
            let r = if i % 2 == 0 { outer } else { inner };
            let r = if steps == n { outer } else { r };
            let a = std::f32::consts::TAU * i as f32 / steps as f32 + turn;
            (0.5 + r * a.sin(), 0.5 - r * a.cos())
        })
        .collect()
}

/// How far a thing is turned, clockwise, in radians.
pub(crate) fn turn_of(a: &Anchor) -> f32 {
    std::f32::consts::TAU * if a.orientation() & 0x80 != 0 {
        f32::from(a.orientation() & 0x7F) / 128.0
    } else {
        f32::from(a.orientation() & 3) / 4.0
    }
}

/// Paint the plan view of `kind` about the anchor's tile. `scale` is
/// how much the caller is enlarging it.
pub(crate) fn paint(
    kind: FixtureKind, a: &Anchor, scale: f32, painter: &mut dyn Painter,
) {
    // There are more props than one byte tells apart: `group_id`, which
    // they have no other use for, counts the rounds of 256.
    let variant = if kind == FixtureKind::Prop {
        u16::from(a.variant()) + 256 * a.group_id()
    } else {
        u16::from(a.variant() & !PLAN)
    };
    let (long, deep) = extent(a.scale());
    let mut t = Tile {
        painter,
        x: a.x() as f32 * CELL,
        y: a.y() as f32 * CELL,
        out: ((long - 1.0) / 2.0, (deep - 1.0) / 2.0),
        pen: pen(scale),
    };
    if kind == FixtureKind::Prop {
        // It must know its turn, for the light not to turn with it.
        let stone = PROPS.get(variant as usize)
            .and_then(|p| relief::named(p.name));
        if let Some(stone) = stone {
            let turn = turn_of(a);
            relief::paint(stone, t.painter, t.x + CELL / 2.0,
                          t.y + CELL / 2.0, turn, t.pen);
            return;
        }
        let bones = PROPS.get(variant as usize)
            .and_then(|p| skeletons::named(p.name));
        if let Some(bones) = bones {
            let turn = turn_of(a);
            skeletons::paint(bones, t.painter, t.x + CELL / 2.0,
                             t.y + CELL / 2.0, turn, t.pen);
            return;
        }
    }
    if long > 1.0 && repeats(kind, variant) {
        let first = t.x - t.out.0 * CELL;
        t.out.0 = 0.0;
        for i in 0..long as i32 {
            t.x = first + i as f32 * CELL;
            paint_one(kind, variant, &mut t);
        }
        return;
    }
    paint_one(kind, variant, &mut t);
}

fn paint_one(kind: FixtureKind, variant: u16, t: &mut Tile) {
    match kind {
        FixtureKind::Prop => {
            let Some(prop) = PROPS.get(variant as usize) else {
                return;
            };
            if let Some(kind) = webs::named(prop.name) {
                let place = (t.x / CELL) as i32 * 31 + (t.y / CELL) as i32 * 17;
                webs::paint(kind, t.painter, t.x + CELL / 2.0,
                            t.y + CELL / 2.0, t.pen, place);
                return;
            }
            if let Some(kind) = bridges::named(prop.name) {
                let (out, x, y) = (t.out, t.x, t.y);
                bridges::paint(
                    kind, t.painter, x - out.0 * CELL, y - out.1 * CELL,
                    1.0 + 2.0 * out.0, 1.0 + 2.0 * out.1, t.pen,
                    (x / CELL) as i32 * 31 + (y / CELL) as i32);
                return;
            }
            let of_leaves = match prop.name {
                "great-tree" => Some(tree::paint_ancient
                                     as fn(&mut dyn Painter, f64, f64, f32)),
                "palm" => Some(tree::paint_palm as _),
                _ => None,
            };
            if let Some(paint) = of_leaves {
                paint(t.painter, f64::from(t.x + CELL / 2.0),
                      f64::from(t.y + CELL / 2.0), t.pen);
                return;
            }
            t.prop(prop);
        }
        FixtureKind::Altar => {
            t.rect(0.06, 0.24, 0.94, 0.76, STONE, 1.4);
            t.rect(0.14, 0.32, 0.86, 0.68, LINEN, 0.8);
            if variant == 1 {
                t.disc(0.45, 0.50, 0.10, CLOTH, 0.0);
                t.disc(0.60, 0.56, 0.05, CLOTH, 0.0);
            } else {
                t.line(&[(0.5, 0.38), (0.5, 0.62)], 1.6);
                t.line(&[(0.42, 0.45), (0.58, 0.45)], 1.6);
            }
        }
        FixtureKind::Statue => {
            t.disc(0.5, 0.5, 0.36, STONE, 1.4);
            t.shape(&ring(5, 0.27, 0.11, 0.0), STONE_DARK, 0.9);
        }
        FixtureKind::Pillar => {
            if variant == 1 {
                t.rect(0.24, 0.24, 0.76, 0.76, STONE_DARK, 1.4);
            } else {
                t.disc(0.5, 0.5, 0.28, STONE_DARK, 1.4);
            }
        }
        FixtureKind::Pedestal => {
            t.rect(0.22, 0.22, 0.78, 0.78, STONE, 1.2);
            t.disc(0.5, 0.5, 0.16, STONE_DARK, 1.0);
        }
        FixtureKind::Barrel => {
            t.disc(0.5, 0.5, 0.33, WOOD, 1.4);
            t.line(&[(0.38, 0.21), (0.38, 0.79)], 0.6);
            t.line(&[(0.62, 0.21), (0.62, 0.79)], 0.6);
            t.line(&[(0.5, 0.19), (0.5, 0.81)], 0.6);
        }
        FixtureKind::Brazier => {
            t.disc(0.5, 0.5, 0.30, IRON, 1.4);
            t.disc(0.5, 0.5, 0.19, FLAME, 0.8);
            for (x, y) in [(0.22, 0.22), (0.78, 0.22), (0.22, 0.78),
                           (0.78, 0.78)] {
                t.line(&[(0.5 + (x - 0.5) * 0.76, 0.5 + (y - 0.5) * 0.76),
                         (x, y)], 1.6);
            }
        }
        FixtureKind::Chest => {
            t.rect(0.14, 0.28, 0.86, 0.74, WOOD, 1.4);
            if variant == 1 {
                t.rect(0.20, 0.34, 0.80, 0.68, INK, 0.0);
                t.rect(0.14, 0.12, 0.86, 0.28, WOOD_DARK, 1.2);
            } else {
                t.line(&[(0.30, 0.28), (0.30, 0.74)], 1.0);
                t.line(&[(0.70, 0.28), (0.70, 0.74)], 1.0);
                t.rect(0.44, 0.62, 0.56, 0.80, BRASS, 0.8);
            }
        }
        FixtureKind::Gravestone => {
            t.rect(0.22, 0.30, 0.78, 0.96, STONE, 0.8);
            t.rect(0.18, 0.08, 0.82, 0.26, STONE_DARK, 1.2);
            if variant >= 1 {
                t.line(&[(0.5, 0.40), (0.5, 0.80)], 1.2);
                t.line(&[(0.38, 0.52), (0.62, 0.52)], 1.2);
            }
        }
        FixtureKind::Bed => {
            t.rect(0.16, 0.03, 0.84, 0.97, WOOD, 1.2);
            t.rect(0.21, 0.08, 0.79, 0.92, LINEN, 0.6);
            t.rect(0.28, 0.12, 0.72, 0.28, LINEN, 0.8);
            t.rect(0.21, 0.40, 0.79, 0.92, CLOTH, 0.7);
        }
        FixtureKind::Bookshelf => {
            t.rect(0.02, 0.04, 0.98, 0.36, WOOD, 1.2);
            let mut x = 0.10;
            while x < 0.94 {
                t.line(&[(x, 0.09), (x, 0.31)], 0.9);
                x += 0.105;
            }
        }
        FixtureKind::Table => {
            if variant == 1 {
                t.disc(0.5, 0.5, 0.38, WOOD, 1.4);
            } else {
                t.rect(0.06, 0.20, 0.94, 0.80, WOOD, 1.4);
                t.line(&[(0.08, 0.40), (0.92, 0.40)], 0.5);
                t.line(&[(0.08, 0.60), (0.92, 0.60)], 0.5);
            }
        }
        FixtureKind::Chair => {
            t.rect(0.30, 0.30, 0.70, 0.70, WOOD, 1.0);
            t.rect(0.28, 0.24, 0.72, 0.33, WOOD_DARK, 0.9);
        }
        FixtureKind::Tent => {
            // Ridge tent, its flaps open at the front.
            t.rect(0.08, 0.10, 0.50, 0.90, LINEN, 0.0);
            t.rect(0.50, 0.10, 0.92, 0.90, CANVAS_SHADE, 0.0);
            t.line(&[(0.08, 0.90), (0.08, 0.10), (0.92, 0.10),
                     (0.92, 0.90)], 0.7);
            t.line(&[(0.5, 0.04), (0.5, 0.80)], 0.7);
            t.shape(&[(0.08, 0.90), (0.5, 0.80), (0.92, 0.90)], INK, 0.5);
            for (x, y) in [(0.08, 0.10), (0.92, 0.10), (0.08, 0.90),
                           (0.92, 0.90)] {
                let (ox, oy) = ((x - 0.5) * 1.14 + 0.5,
                                (y - 0.5) * 1.14 + 0.5);
                t.line(&[(x, y), (ox, oy)], 0.4);
            }
        }
        FixtureKind::Trapdoor => {
            // Variant 0: a hole in the ground, for dens and shafts.
            t.shape(&[(0.22, 0.30), (0.50, 0.14), (0.80, 0.26),
                      (0.90, 0.54), (0.72, 0.84), (0.38, 0.88),
                      (0.12, 0.62)], STONE_DARK, 1.2);
            t.shape(&[(0.30, 0.38), (0.51, 0.25), (0.72, 0.34),
                      (0.79, 0.54), (0.66, 0.74), (0.41, 0.77),
                      (0.23, 0.59)], INK, 0.0);
        }
        FixtureKind::Boulder => {
            let r = if variant == 1 { 0.6 } else { 1.0 };
            let s = |p: f32| 0.5 + (p - 0.5) * r;
            let body: Vec<(f32, f32)> = [
                (0.14, 0.52), (0.28, 0.22), (0.60, 0.14), (0.86, 0.38),
                (0.82, 0.72), (0.52, 0.88), (0.24, 0.78),
            ].iter().map(|(x, y)| (s(*x), s(*y))).collect();
            t.shape(&body, STONE, 1.2);
            t.line(&[(s(0.60), s(0.14)), (s(0.50), s(0.46)),
                     (s(0.82), s(0.72))], 0.7);
            t.line(&[(s(0.50), s(0.46)), (s(0.24), s(0.78))], 0.7);
        }
        FixtureKind::Sarcophagus => {
            t.shape(&[(0.30, 0.02), (0.70, 0.02), (0.84, 0.26),
                      (0.70, 0.98), (0.30, 0.98), (0.16, 0.26)],
                    STONE, 1.4);
            t.shape(&[(0.36, 0.10), (0.64, 0.10), (0.74, 0.28),
                      (0.63, 0.90), (0.37, 0.90), (0.26, 0.28)],
                    if variant == 1 { INK } else { STONE_DARK }, 0.9);
            if variant == 0 {
                t.line(&[(0.5, 0.20), (0.5, 0.60)], 1.2);
                t.line(&[(0.38, 0.32), (0.62, 0.32)], 1.2);
            }
        }
        FixtureKind::Throne => {
            t.rect(0.12, 0.10, 0.88, 0.90, STONE, 1.4);
            t.rect(0.12, 0.10, 0.88, 0.30, STONE_DARK, 1.2);
            t.rect(0.28, 0.34, 0.72, 0.84, CLOTH, 0.9);
        }
        FixtureKind::Rug => {
            t.rect(0.03, 0.14, 0.97, 0.86, CLOTH, 1.0);
            t.rect(0.11, 0.23, 0.89, 0.77, LINEN, 0.7);
            t.shape(&[(0.5, 0.30), (0.74, 0.5), (0.5, 0.70), (0.26, 0.5)],
                    CLOTH, 0.7);
        }
        FixtureKind::Bars => {
            t.line(&[(0.0, 0.5), (1.0, 0.5)], 1.0);
            for i in 0..4 {
                t.disc(0.125 + 0.25 * i as f32, 0.5, 0.055, IRON, 1.0);
            }
        }
        FixtureKind::WeaponRack => {
            t.rect(0.04, 0.06, 0.96, 0.24, WOOD, 1.2);
            for x in [0.20, 0.50, 0.80] {
                t.line(&[(x, 0.15), (x, 0.62)], 1.4);
                t.shape(&[(x - 0.06, 0.60), (x + 0.06, 0.60), (x, 0.78)],
                        IRON, 0.7);
            }
        }
        FixtureKind::Telescope => {
            for (x, y) in [(0.5, 0.86), (0.18, 0.30), (0.82, 0.30)] {
                t.line(&[(0.5, 0.5), (x, y)], 1.4);
            }
            t.shape(&[(0.43, 0.96), (0.57, 0.96), (0.63, 0.04),
                      (0.37, 0.04)], BRASS, 1.2);
            t.line(&[(0.40, 0.40), (0.60, 0.40)], 0.9);
            t.line(&[(0.42, 0.70), (0.58, 0.70)], 0.9);
        }
        FixtureKind::Bench => {
            t.rect(0.02, 0.36, 0.98, 0.64, WOOD, 1.2);
            t.line(&[(0.04, 0.50), (0.96, 0.50)], 0.5);
        }
        FixtureKind::Crystal => {
            t.shape(&[(0.30, 0.92), (0.16, 0.52), (0.28, 0.30),
                      (0.44, 0.56)], CRYSTAL, 1.0);
            t.shape(&[(0.66, 0.92), (0.86, 0.60), (0.78, 0.38),
                      (0.60, 0.58)], CRYSTAL, 1.0);
            t.shape(&[(0.48, 0.96), (0.36, 0.40), (0.52, 0.06),
                      (0.66, 0.42)], CRYSTAL, 1.2);
            t.line(&[(0.52, 0.06), (0.49, 0.90)], 0.7);
        }
        FixtureKind::Portal => {
            t.disc(0.5, 0.5, 0.47, STONE, 1.4);
            t.disc(0.5, 0.5, 0.36, GLOW, 1.0);
            t.shape(&ring(6, 0.32, 0.14, 0.0), LINEN, 0.7);
            t.disc(0.5, 0.5, 0.08, GLOW, 0.8);
        }
        FixtureKind::Cart => {
            t.rect(0.18, 0.26, 0.82, 0.96, WOOD, 1.3);
            t.line(&[(0.40, 0.28), (0.40, 0.94)], 0.5);
            t.line(&[(0.60, 0.28), (0.60, 0.94)], 0.5);
            t.rect(0.06, 0.48, 0.16, 0.78, WOOD_DARK, 1.0);
            t.rect(0.84, 0.48, 0.94, 0.78, WOOD_DARK, 1.0);
            t.line(&[(0.34, 0.26), (0.40, 0.02)], 1.4);
            t.line(&[(0.66, 0.26), (0.60, 0.02)], 1.4);
        }
        FixtureKind::Boat => {
            t.shape(&[(0.5, 0.0), (0.74, 0.22), (0.80, 0.55),
                      (0.70, 0.96), (0.30, 0.96), (0.20, 0.55),
                      (0.26, 0.22)], WOOD, 1.4);
            t.shape(&[(0.5, 0.12), (0.66, 0.28), (0.71, 0.55),
                      (0.63, 0.88), (0.37, 0.88), (0.29, 0.55),
                      (0.34, 0.28)], WOOD_DARK, 0.7);
            t.rect(0.28, 0.40, 0.72, 0.50, WOOD, 0.8);
            t.rect(0.30, 0.68, 0.70, 0.78, WOOD, 0.8);
        }
        FixtureKind::Cage => {
            t.rect(0.12, 0.12, 0.88, 0.88, LINEN, 1.6);
            for i in 1..4 {
                let p = 0.12 + 0.19 * i as f32;
                t.line(&[(p, 0.12), (p, 0.88)], 0.9);
                t.line(&[(0.12, p), (0.88, p)], 0.9);
            }
        }
        FixtureKind::Anvil => {
            t.rect(0.30, 0.28, 0.70, 0.84, WOOD_DARK, 0.9);
            t.shape(&[(0.06, 0.50), (0.26, 0.38), (0.90, 0.38),
                      (0.90, 0.62), (0.26, 0.62)], IRON, 1.2);
        }
        FixtureKind::Monolith => {
            t.shape(&[(0.28, 0.16), (0.62, 0.10), (0.84, 0.34),
                      (0.78, 0.80), (0.40, 0.90), (0.16, 0.60)],
                    STONE, 1.4);
            t.shape(&[(0.38, 0.28), (0.60, 0.24), (0.72, 0.40),
                      (0.66, 0.68), (0.42, 0.74), (0.30, 0.54)],
                    STONE_DARK, 0.7);
        }
        FixtureKind::Cairn => {
            for (x, y, r) in [(0.30, 0.66, 0.19), (0.68, 0.68, 0.20),
                              (0.50, 0.36, 0.20), (0.50, 0.58, 0.16)] {
                t.disc(x, y, r, STONE, 1.1);
            }
        }
        _ => {}
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::test_util::MockPainter;

    const PLAN_VIEWS: [FixtureKind; 15] = [
        FixtureKind::Tent, FixtureKind::Trapdoor, FixtureKind::Boulder,
        FixtureKind::Altar, FixtureKind::Statue, FixtureKind::Pillar,
        FixtureKind::Pedestal, FixtureKind::Barrel, FixtureKind::Brazier,
        FixtureKind::Chest, FixtureKind::Gravestone, FixtureKind::Bed,
        FixtureKind::Bookshelf, FixtureKind::Table, FixtureKind::Chair,
    ];

    fn painted(kind: FixtureKind) -> usize {
        let mut p = MockPainter::default();
        paint(kind, &Anchor::new(1, 1, PLAN, 0, 0, 0, 0, 0, 0), 1.0, &mut p);
        p.calls.len()
    }

    #[test]
    fn every_plan_view_is_painted() {
        for kind in PLAN_VIEWS {
            assert!(has_plan(kind) && painted(kind) >= 2, "{kind:?}");
        }
    }

    #[test]
    fn every_prop_is_painted() {
        for id in FixtureKind::Sarcophagus.0..=FixtureKind::Cairn.0 {
            let kind = FixtureKind(id);
            assert!(is_prop(kind) && painted(kind) >= 2, "{kind:?}");
        }
        assert!(!is_prop(FixtureKind::Flower));
        assert!(is_prop(FixtureKind::Prop));
    }

    #[test]
    fn a_prop_past_the_first_256_is_told_apart_by_its_round() {
        let last = PROPS.len() - 1;
        assert!(last >= 256);
        let drawn = |n: usize| {
            let a = Anchor::new(
                0, 0, (n % 256) as u8, 0, 0, 0, (n / 256) as u16, 0, 0);
            let mut p = MockPainter::default();
            paint(FixtureKind::Prop, &a, 1.0, &mut p);
            p.calls
        };
        assert!(!drawn(last).is_empty());
        assert_ne!(drawn(last), drawn(last - 256));
    }

    #[test]
    fn the_props_fit_the_wire_and_their_tile() {
        // A byte, and the rounds of 256 in `group_id`.
        assert!(PROPS.len() < 1 << 16);
        for (i, p) in PROPS.iter().enumerate() {
            assert!(!p.shapes.is_empty(), "{}", p.name);
            assert!(PROPS[..i].iter().all(|q| q.name != p.name), "{}", p.name);
            // The wind takes the smoke, windows are in the wall and light
            // falls where it will.
            if ["smoking-chimney", "window", "stained-window", "daylight",
                "stained-light"].contains(&p.name) {
                continue;
            }
            for shape in p.shapes {
                let points: Vec<(f32, f32)> = match *shape {
                    Shape::R(x0, y0, x1, y1, ..) => vec![(x0, y0), (x1, y1)],
                    Shape::D(x, y, r, ..) => {
                        vec![(x - r, y - r), (x + r, y + r)]
                    }
                    Shape::E(x, y, rx, ry, ..) => {
                        vec![(x - rx, y - ry), (x + rx, y + ry)]
                    }
                    Shape::P(points, ..) | Shape::L(points, _) => {
                        points.to_vec()
                    }
                    Shape::S(_, r, ..) | Shape::O(r, _) => {
                        vec![(0.5 - r, 0.5 - r), (0.5 + r, 0.5 + r)]
                    }
                };
                for (x, y) in points {
                    assert!((0.0..=1.0).contains(&x) && (0.0..=1.0).contains(&y),
                            "{} leaves its tile at {x}, {y}", p.name);
                }
            }
        }
    }

    #[test]
    fn long_things_stretch_or_repeat() {
        assert_eq!(extent(0), (1.0, 1.0));
        assert_eq!(extent(0x24), (3.0, 2.0));
        assert_eq!(pulled(0.1, 1.0), -0.9);
        assert_eq!(pulled(0.5, 1.0), 0.5);
        let count = |kind, scale| {
            let mut p = MockPainter::default();
            paint(kind, &Anchor::new(1, 1, PLAN, 0, scale, 0, 0, 0, 0), 1.0, &mut p);
            p.calls.len()
        };
        let table = FixtureKind::Table;
        assert_eq!(count(table, 4), count(table, 0));
        let shelf = FixtureKind::Bookshelf;
        assert_eq!(count(shelf, 4), 3 * count(shelf, 0));
    }

    #[test]
    fn hangings_wave_on_from_square_to_square() {
        for name in ["curtain", "tapestry", "blue-tapestry", "green-tapestry",
                     "gold-tapestry"] {
            let prop = PROPS.iter().find(|p| p.name == name).expect(name);
            assert!(prop.repeats, "{name}");
            let edges: Vec<&[(f32, f32)]> = prop.shapes.iter().filter_map(|s| match s {
                Shape::L(points, _) if points.len() > 8 => Some(*points),
                _ => None,
            }).collect();
            assert_eq!(edges.len(), 2, "{name}: cloth has two sides");
            for edge in edges {
                let (first, last) = (edge[0], edge[edge.len() - 1]);
                assert_eq!((first.0, last.0), (0.0, 1.0), "{name}");
                assert_eq!(first.1, last.1, "{name} breaks between squares");
                let turns = edge.windows(3).filter(|w| {
                    (w[1].1 - w[0].1) * (w[2].1 - w[1].1) < 0.0
                }).count();
                assert!(turns >= 3, "{name} hangs flat");
                assert!(edge.iter().all(|p| (0.08..0.42).contains(&p.1)),
                        "{name} keeps by the wall, not in it");
            }
        }
    }

    #[test]
    fn a_big_thing_is_drawn_with_a_thinner_pen() {
        assert_eq!((pen(1.0), pen(3.0)), (1.0, 1.0));
        for scale in [3.5, 4.4, 8.0] {
            assert!((pen(scale) * scale - 2.0).abs() < 1e-4);
        }
    }
}
