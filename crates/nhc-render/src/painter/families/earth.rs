//! `Family::Earth` painter — outdoor / surface-site substrate.
//!
//! Phase 2.5 of `plans/nhc_pure_ir_v5_migration_plan.md`. Per-style
//! palette holds (base, highlight, shadow) triples. A ground is a wash
//! of water colour with the marks of `painter::ground` on it, the same
//! that the lands have on the hex maps. Tilled land, gravel and dirt have
//! besides a texture drawn tile by tile with the shadow and highlight
//! tones: furrows, crops, pebbles. Printed in ink, every ground has only
//! such a texture, on paper, and grass has none. Crops grow in rows, along the tile's x axis or, with
//! `sub_pattern` 1, its y axis.

use crate::painter::ground::{self, blots, coat, Coat, Dice, Grain::*, Net, Weave};
use crate::painter::material::{fill_region, Material};
use crate::painter::relief;
use crate::painter::{
    Color, FillRule, LineCap, LineJoin, Paint, Painter, PathOp, PathOps,
    Stroke, Vec2,
};

#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct EarthPalette {
    pub base: Color,
    pub highlight: Color,
    pub shadow: Color,
}

const DIRT: EarthPalette = EarthPalette {
    base: Color::rgba(0x8B, 0x6F, 0x4F, 1.0),
    highlight: Color::rgba(0xA8, 0x8A, 0x66, 1.0),
    shadow: Color::rgba(0x66, 0x4F, 0x36, 1.0),
};

const GRASS: EarthPalette = EarthPalette {
    base: Color::rgba(0x6F, 0x8E, 0x4F, 1.0),
    highlight: Color::rgba(0x8C, 0xA8, 0x68, 1.0),
    shadow: Color::rgba(0x52, 0x6E, 0x36, 1.0),
};

const SAND: EarthPalette = EarthPalette {
    base: Color::rgba(0xD8, 0xC2, 0x8E, 1.0),
    highlight: Color::rgba(0xE8, 0xD3, 0xA8, 1.0),
    shadow: Color::rgba(0xB8, 0xA0, 0x6C, 1.0),
};

const MUD: EarthPalette = EarthPalette {
    base: Color::rgba(0x55, 0x42, 0x2E, 1.0),
    highlight: Color::rgba(0x72, 0x5A, 0x40, 1.0),
    shadow: Color::rgba(0x36, 0x28, 0x1A, 1.0),
};

// Post-Phase-5 deferred-polish additions.

/// Snow — pure white with faint blue tint for the cool surface.
const SNOW: EarthPalette = EarthPalette {
    base: Color::rgba(0xF0, 0xF0, 0xF8, 1.0),
    highlight: Color::rgba(0xFF, 0xFF, 0xFF, 1.0),
    shadow: Color::rgba(0xC0, 0xC0, 0xC8, 1.0),
};

/// Gravel — mottled gray-brown loose surface.
const GRAVEL: EarthPalette = EarthPalette {
    base: Color::rgba(0x9C, 0x8E, 0x78, 1.0),
    highlight: Color::rgba(0xBC, 0xAA, 0x90, 1.0),
    shadow: Color::rgba(0x6E, 0x5F, 0x50, 1.0),
};

/// CobbleDirt — rough beaten dirt with cobble pebbles.
const COBBLE_DIRT: EarthPalette = EarthPalette {
    base: Color::rgba(0x7A, 0x60, 0x48, 1.0),
    highlight: Color::rgba(0x9C, 0x7E, 0x5C, 1.0),
    shadow: Color::rgba(0x4F, 0x38, 0x26, 1.0),
};

/// CropField — tilled brown soil with a hint of greenish chaff
/// in the highlight tone (suggests young sprouts).
const CROP_FIELD: EarthPalette = EarthPalette {
    base: Color::rgba(0x6E, 0x5C, 0x42, 1.0),
    highlight: Color::rgba(0x8C, 0x88, 0x56, 1.0),
    shadow: Color::rgba(0x4A, 0x37, 0x28, 1.0),
};

const fn pal(base: [u8; 3], highlight: [u8; 3], shadow: [u8; 3]) -> EarthPalette {
    EarthPalette {
        base: Color::rgba(base[0], base[1], base[2], 1.0),
        highlight: Color::rgba(highlight[0], highlight[1], highlight[2], 1.0),
        shadow: Color::rgba(shadow[0], shadow[1], shadow[2], 1.0),
    }
}

const WHEAT: EarthPalette = pal([0xD6, 0xB4, 0x5C], [0xF0, 0xD8, 0x8C], [0xA0, 0x7C, 0x30]);
const VEGETABLES: EarthPalette = pal([0x7C, 0x62, 0x46], [0x8C, 0xB0, 0x50], [0x54, 0x40, 0x2C]);
const VINEYARD: EarthPalette = pal([0xB4, 0x98, 0x6C], [0x5E, 0x88, 0x42], [0x5C, 0x46, 0x2E]);
const STUBBLE: EarthPalette = pal([0xC8, 0xB2, 0x78], [0xE2, 0xD0, 0x9C], [0x96, 0x7E, 0x4C]);
const MEADOW: EarthPalette = pal([0x7E, 0x9E, 0x56], [0xF4, 0xEE, 0xC8], [0x56, 0x76, 0x3A]);
const MARSH: EarthPalette = pal([0x70, 0x82, 0x5A], [0x8C, 0xB0, 0xB6], [0x46, 0x56, 0x36]);
const HEATH: EarthPalette = pal([0x8E, 0x88, 0x60], [0x98, 0x70, 0x92], [0x5E, 0x5C, 0x3C]);
const FOREST_FLOOR: EarthPalette = pal([0x68, 0x6E, 0x44], [0xB0, 0x84, 0x48], [0x44, 0x48, 0x2C]);
const ASH: EarthPalette = pal([0x78, 0x72, 0x6C], [0x9C, 0x96, 0x90], [0x48, 0x42, 0x3E]);
const DRY_GRASS: EarthPalette = pal([0xB6, 0xA4, 0x66], [0xD0, 0xC0, 0x84], [0x86, 0x74, 0x40]);
/// Chalk, where the turf of a hillside is cut away.
const CHALK: EarthPalette = pal([0xE8, 0xE4, 0xD8], [0xFA, 0xF8, 0xF0], [0xB0, 0xA8, 0x98]);

/// Snow that lies on in a hollow of green or stony land.
const OLD_SNOW: EarthPalette = pal([0xF0, 0xF2, 0xF4], [0xFF, 0xFF, 0xFF], [0xB4, 0xBC, 0xC4]);

/// Lava that has gone cold.
const BASALT: EarthPalette = pal([0x4C, 0x48, 0x4A], [0x6E, 0x68, 0x68], [0x2A, 0x27, 0x29]);
/// The crust about vents of hot gas.
const SULPHUR: EarthPalette = pal([0xD8, 0xC6, 0x5C], [0xF0, 0xE4, 0x94], [0x9A, 0x86, 0x34]);

/// How many grounds there are.
pub(crate) const STYLES: u8 = 22;

const SENTINEL: EarthPalette = EarthPalette {
    base: Color::rgba(0xFF, 0x00, 0xFF, 1.0),
    highlight: Color::rgba(0xFF, 0x00, 0xFF, 1.0),
    shadow: Color::rgba(0xFF, 0x00, 0xFF, 1.0),
};

pub(crate) fn palette(style: u8) -> EarthPalette {
    match style {
        0 => DIRT,
        1 => GRASS,
        2 => SAND,
        3 => MUD,
        4 => SNOW,
        5 => GRAVEL,
        6 => COBBLE_DIRT,
        7 => CROP_FIELD,
        8 => WHEAT,
        9 => VEGETABLES,
        10 => VINEYARD,
        11 => STUBBLE,
        12 => MEADOW,
        13 => MARSH,
        14 => HEATH,
        15 => FOREST_FLOOR,
        16 => ASH,
        17 => DRY_GRASS,
        18 => CHALK,
        19 => OLD_SNOW,
        20 => BASALT,
        21 => SULPHUR,
        _ => SENTINEL,
    }
}

/// Earth sub-pattern: a trail, an earth road drawn as a path.
/// (Sub-pattern 1 is crops running up the map.)
pub(crate) const TRAIL: u8 = 2;
/// The width of a trail's broken edges.
const TRAIL_EDGE: f32 = 1.1;

/// The soft tones of a ground that is washed with colour, those of the
/// hex maps; `palette` has what is printed in ink, and walls of earth.
const WASHES: [EarthPalette; STYLES as usize] = [
    pal([0xDC, 0xC2, 0x98], [0xEE, 0xDD, 0xBC], [0xA8, 0x86, 0x5E]), // dirt
    pal([0xD3, 0xDC, 0xA8], [0xE6, 0xEA, 0xC8], [0x8F, 0xA3, 0x62]), // grass
    pal([0xF3, 0xE1, 0xAB], [0xFB, 0xF1, 0xCF], [0xC6, 0xA0, 0x5C]), // sand
    pal([0xB9, 0xA2, 0x86], [0xCC, 0xBA, 0xA2], [0x82, 0x6A, 0x50]), // mud
    pal([0xE2, 0xED, 0xF1], [0xFF, 0xFF, 0xFF], [0xA9, 0xC2, 0xD0]), // snow
    pal([0xD3, 0xCA, 0xB8], [0xEA, 0xE4, 0xD6], [0x9C, 0x90, 0x7E]), // gravel
    pal([0xCB, 0xB4, 0x92], [0xE2, 0xD0, 0xB4], [0x94, 0x78, 0x58]), // cobbled dirt
    pal([0xC9, 0xAE, 0x86], [0xD8, 0xCC, 0x98], [0x9A, 0x7C, 0x58]), // ploughed
    pal([0xEE, 0xD9, 0x96], [0xF8, 0xEA, 0xBC], [0xBE, 0x9A, 0x54]), // wheat
    pal([0xCE, 0xB4, 0x8E], [0xA8, 0xC0, 0x7A], [0x90, 0x76, 0x56]), // vegetables
    pal([0xE0, 0xCB, 0xA2], [0x9A, 0xB6, 0x72], [0x8E, 0x76, 0x54]), // vineyard
    pal([0xEB, 0xDC, 0xAE], [0xF6, 0xEC, 0xCC], [0xBC, 0xA2, 0x6C]), // stubble
    pal([0xC8, 0xD8, 0x98], [0xFB, 0xF4, 0xD8], [0x7B, 0x94, 0x4E]), // meadow
    pal([0xBD, 0xD3, 0xB8], [0x9F, 0xC6, 0xCD], [0x77, 0x98, 0x6D]), // marsh
    pal([0xD2, 0xCC, 0xA2], [0xBC, 0x9A, 0xB4], [0x92, 0x92, 0x5E]), // heath
    pal([0xBC, 0xC6, 0x94], [0xCE, 0xA8, 0x72], [0x7E, 0x8C, 0x58]), // forest floor
    pal([0xBD, 0xB1, 0xA8], [0xD2, 0xC8, 0xC0], [0x7E, 0x70, 0x68]), // ash
    pal([0xE4, 0xCF, 0xA4], [0xF0, 0xE2, 0xC2], [0xA8, 0x86, 0x54]), // dry grass
    pal([0xF3, 0xEF, 0xE3], [0xFD, 0xFB, 0xF5], [0xA9, 0x9E, 0x88]), // chalk
    pal([0xF5, 0xF6, 0xF4], [0xFF, 0xFF, 0xFF], [0xA8, 0xAC, 0xAC]), // old snow
    pal([0x8C, 0x82, 0x80], [0xA6, 0x9C, 0x98], [0x52, 0x48, 0x48]), // basalt
    pal([0xEC, 0xE0, 0xA0], [0xF8, 0xF0, 0xC8], [0xB4, 0x9C, 0x52]), // sulphur
];

const GRASS_COATS: &[Coat] = &[
    coat(Stains, (0x8f, 0xae, 0x62, 0.17), 0.0, 17.0, 0.5),
    coat(Blades, (0x7b, 0x94, 0x4e, 0.7), 0.4, 5.6, 0.45),
    coat(Dots, (0xfb, 0xf4, 0xd8, 0.95), 1.0, 7.5, 0.12),
];
const BARE_COATS: &[Coat] = &[coat(Stains, (0x8a, 0x68, 0x44, 0.12), 0.0, 13.0, 0.5)];

/// The texture of a ground, tone upon tone: that of its land on the hex
/// maps (`hexmap::texture`), as it is seen from near.
fn coats(style: u8) -> &'static [Coat] {
    match style {
        1 => GRASS_COATS,
        2 => const { &[
            coat(Stains, (0xdc, 0xb4, 0x62, 0.16), 0.0, 18.0, 0.5),
            coat(Flow(0.12), (0xc6, 0x9c, 0x4e, 0.55), 0.4, 4.4, 0.5),
            coat(Dots, (0xc6, 0x9c, 0x4e, 0.6), 0.5, 5.0, 0.2),
        ] },
        3 => const { &[
            coat(Stains, (0x5e, 0x46, 0x30, 0.16), 0.0, 11.0, 0.6),
            coat(Level, (0x82, 0x6a, 0x50, 0.6), 0.45, 5.2, 0.4),
        ] },
        4 => const { &[
            coat(Stains, (0x9c, 0xc0, 0xd4, 0.18), 0.0, 17.0, 0.5),
            coat(Flow(-0.35), (0x8f, 0xb2, 0xc6, 0.55), 0.4, 6.0, 0.3),
            coat(Glints, (0xff, 0xff, 0xff, 1.0), 0.5, 9.0, 0.35),
        ] },
        12 => const { &[
            coat(Stains, (0x8f, 0xae, 0x52, 0.2), 0.0, 12.0, 0.55),
            coat(Blades, (0x7b, 0x94, 0x4e, 0.8), 0.45, 4.2, 0.7),
            coat(Dots, (0xfd, 0xf6, 0xda, 1.0), 1.3, 5.0, 0.35),
        ] },
        13 => const { &[
            coat(Stains, (0x72, 0xa9, 0xb4, 0.24), 0.0, 12.0, 0.5),
            coat(Level, (0x6d, 0x9f, 0x9f, 0.7), 0.45, 5.0, 0.5),
            coat(Blades, (0x77, 0x98, 0x6d, 0.75), 0.45, 5.6, 0.45),
        ] },
        14 => const { &[
            coat(Stains, (0x9a, 0x93, 0x4b, 0.15), 0.0, 15.0, 0.5),
            coat(Blades, (0x92, 0x92, 0x4d, 0.65), 0.4, 5.6, 0.45),
            coat(Dots, (0xb0, 0x88, 0xa8, 0.8), 1.2, 4.6, 0.3),
        ] },
        15 => const { &[
            coat(Stains, (0x5d, 0x85, 0x49, 0.18), 0.0, 13.0, 0.6),
            coat(Leaves, (0x75, 0x88, 0x4c, 0.7), 0.45, 5.6, 0.55),
            coat(Dots, (0xb8, 0x84, 0x4c, 0.7), 1.0, 6.0, 0.35),
        ] },
        16 => const { &[
            coat(Stains, (0x5e, 0x4c, 0x48, 0.13), 0.0, 14.0, 0.55),
            coat(Cracks, (0x71, 0x60, 0x59, 0.6), 0.45, 7.5, 0.45),
            coat(Dots, (0x5e, 0x50, 0x4a, 0.6), 0.6, 5.0, 0.35),
        ] },
        17 => const { &[
            coat(Stains, (0xb5, 0x8d, 0x55, 0.15), 0.0, 16.0, 0.5),
            coat(Cracks, (0xa8, 0x81, 0x50, 0.5), 0.4, 6.4, 0.3),
            coat(Blades, (0xa8, 0x86, 0x54, 0.75), 0.4, 6.0, 0.4),
        ] },
        18 => const { &[
            coat(Stains, (0xb4, 0xa8, 0x90, 0.14), 0.0, 13.0, 0.5),
            coat(Dots, (0xb4, 0xa8, 0x90, 0.6), 0.5, 5.0, 0.3),
        ] },
        19 => const { &[
            coat(Stains, (0xa4, 0xb4, 0xbe, 0.16), 0.0, 13.0, 0.5),
            coat(Dots, (0x9c, 0x9c, 0x94, 0.5), 0.45, 6.0, 0.2),
        ] },
        20 => const { &[
            coat(Stains, (0x3c, 0x30, 0x32, 0.22), 0.0, 12.0, 0.6),
            coat(Cracks, (0x4a, 0x40, 0x40, 0.75), 0.55, 5.6, 0.75),
            coat(Dots, (0x44, 0x3a, 0x3a, 0.6), 0.6, 5.0, 0.25),
        ] },
        21 => const { &[
            coat(Stains, (0xd0, 0xa8, 0x3c, 0.26), 0.0, 9.0, 0.6),
            coat(Cracks, (0xb0, 0x90, 0x48, 0.5), 0.4, 6.4, 0.35),
            coat(Dots, (0xf0, 0xd0, 0x50, 0.9), 0.9, 5.0, 0.35),
        ] },
        _ => BARE_COATS,
    }
}

/// How large the marks are drawn: a square is thirty-two across.
pub(crate) const MARK: f32 = 2.3;
/// How far apart the uneven spots of a wash are.
const BLOT: f32 = 150.0;

/// A ground in water colours: a wash that is not even, its texture, and
/// an edge where the colour dried darker.
fn wash<P: Painter + ?Sized>(painter: &mut P, region: &PathOps, material: &Material) {
    let Some((x0, y0, x1, y1)) = ground::bounds(region) else { return };
    let (style, tones) = (material.style, WASHES[material.style as usize]);
    fill_region(painter, region, tones.base);
    painter.push_clip(region, FillRule::EvenOdd);
    // The base again under the marks: an SVG draws what is clipped apart
    // from the rest, and faint washes lose their tones on nothing.
    fill_region(painter, region, tones.base);
    let span = |a: f32, b: f32, mesh: f32| (a / mesh).floor() as i32..(b / mesh).ceil() as i32;
    // The same net for all the grounds of a plan: no seed of its own.
    let net = Net { seed: 7, k: MARK, origin: Vec2::default() };
    for (n, coat) in coats(style).iter().enumerate() {
        let mut weave = Weave::new(net, coat, n as i32);
        let mesh = weave.step() * MARK;
        for j in span(y0, y1, mesh) {
            for i in span(x0, x1, mesh) {
                weave.cell((i, j), &|_| true);
            }
        }
        weave.marks.draw(painter, coat, MARK);
    }
    // Rows, pebbles and furrows, that no hex map shows.
    if matches!(style, 0 | 5..=11) {
        let mut texture = Texture::new(material);
        texture.lay(region, style);
        texture.flush(painter, &tones);
    }
    for j in span(y0, y1, BLOT) {
        for i in span(x0, x1, BLOT) {
            let at = Vec2::new((i as f32 + 0.5) * BLOT, (j as f32 + 0.5) * BLOT);
            blots(painter, at, BLOT * 0.8, &mut Dice::new(7, &[4, i, j]));
        }
    }
    let edge = super::liquid::uncut(region);
    for (wide, alpha) in [(9.0, 0.10), (3.0, 0.20)] {
        let paint = Paint::solid(tones.shadow.with_alpha(alpha));
        painter.stroke_path(&edge, &paint, &ground::round(wide));
    }
    painter.pop_clip();
}

pub fn paint<P: Painter + ?Sized>(painter: &mut P, region_path: &PathOps, material: &Material) {
    // A wide wash: printed in ink it stays paper, under its texture.
    let ink = painter.set_broad(true);
    if !ink && material.style < STYLES {
        painter.set_broad(false);
        wash(painter, region_path, material);
        if material.sub_pattern == TRAIL {
            trail(painter, region_path, material, &WASHES[material.style as usize]);
        } else if high_or_low(material) {
            let tone = WASHES[material.style as usize].shadow;
            let tone = Color::rgb(tone.r / 4 * 3, tone.g / 4 * 3, tone.b / 4 * 3);
            relief::paint(painter, region_path, material.sub_pattern, tone, false, material.seed);
        }
        return;
    }
    let tones = palette(material.style);
    fill_region(painter, region_path, tones.base);
    painter.set_broad(false);
    if material.sub_pattern == TRAIL {
        trail(painter, region_path, material, &tones);
        return;
    }
    if high_or_low(material) {
        relief::paint(
            painter, region_path, material.sub_pattern, tones.shadow, true, material.seed);
        return;
    }
    if material.style == 1 || material.style >= STYLES {
        return;
    }
    painter.push_clip(region_path, FillRule::EvenOdd);
    let mut texture = Texture::new(material);
    texture.lay(region_path, material.style);
    texture.flush(painter, &tones);
    painter.pop_clip();
}

/// Whether the ground rises or sinks at the edge of a region.
fn high_or_low(material: &Material) -> bool {
    matches!(material.sub_pattern, relief::KNOLL | relief::CRAG | relief::HOLLOW | relief::CRATER)
}

const TILE: f32 = 32.0;

/// A trodden path: grit and pebbles on it, and its edges drawn in short
/// strokes with gaps between, as a hand draws a path.
fn trail<P: Painter + ?Sized>(
    painter: &mut P, region: &PathOps, material: &Material, tones: &EarthPalette,
) {
    let mut texture = Texture::new(&Material { sub_pattern: 0, ..*material });
    texture.outlined = true;
    painter.push_clip(region, FillRule::EvenOdd);
    texture.lay(region, TRODDEN);
    let edges = texture.broken(region);
    texture.flush(painter, tones);
    painter.pop_clip();
    let stroke = Stroke {
        width: TRAIL_EDGE,
        line_cap: LineCap::Round,
        line_join: LineJoin::Round,
    };
    painter.stroke_path(&edges, &Paint::solid(tones.shadow), &stroke);
}

/// Sides of a trail longer than this, along an axis, were cut by the
/// edge of the map; a drawn edge never runs so straight.
const CUT: f32 = 4.0;

/// The texture of a trail, among the grounds' (``tile`` draws it).
const TRODDEN: u8 = 200;

/// Marks gathered tone by tone, so that a field is a few draws.
struct Texture {
    upright: bool,
    seed: u64,
    /// Lines by tone (shadow, highlight, shadow over the dots), each
    /// with its width.
    lines: [(f32, PathOps); 3],
    dots: [PathOps; 2],     // shadow, highlight
    outlined: bool,
}

impl Texture {
    fn new(material: &Material) -> Self {
        Self {
            upright: material.sub_pattern == 1,
            seed: material.seed,
            lines: [
                (1.0, PathOps::new()), (1.0, PathOps::new()),
                (0.7, PathOps::new()),
            ],
            dots: [PathOps::new(), PathOps::new()],
            outlined: false,
        }
    }

    /// A number in 0..1 that depends on the tile and nothing else.
    fn roll(&self, tx: i32, ty: i32, salt: u32) -> f32 {
        let mut h = self.seed
            ^ (tx as u32 as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15)
            ^ (ty as u32 as u64).wrapping_mul(0xBF58_476D_1CE4_E5B9)
            ^ u64::from(salt).wrapping_mul(0x94D0_49BB_1331_11EB);
        h = (h ^ (h >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        h = (h ^ (h >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        ((h ^ (h >> 31)) >> 40) as f32 / (1u64 << 24) as f32
    }

    /// A point of the tile: along its rows, and across them.
    fn at(&self, tx: i32, ty: i32, along: f32, across: f32) -> Vec2 {
        let (dx, dy) = if self.upright { (across, along) } else { (along, across) };
        Vec2::new(tx as f32 * TILE + dx, ty as f32 * TILE + dy)
    }

    fn line(&mut self, kind: usize, tx: i32, ty: i32, points: &[(f32, f32)]) {
        for (i, (u, v)) in points.iter().enumerate() {
            let p = self.at(tx, ty, *u, *v);
            let path = &mut self.lines[kind].1;
            if i == 0 { path.move_to(p) } else { path.line_to(p) };
        }
    }

    fn blob(&mut self, tone: usize, tx: i32, ty: i32, at: (f32, f32), r: (f32, f32)) {
        const SIDES: usize = 8;
        for i in 0..SIDES {
            let a = std::f32::consts::TAU * i as f32 / SIDES as f32;
            let p = self.at(tx, ty, at.0 + r.0 * a.cos(), at.1 + r.1 * a.sin());
            let path = &mut self.dots[tone];
            if i == 0 { path.move_to(p) } else { path.line_to(p) };
        }
        self.dots[tone].close();
    }

    /// The outline of ``region`` in dashes: the gaps and the dashes
    /// vary along it, by the seed.
    fn broken(&self, region: &PathOps) -> PathOps {
        let mut rings: Vec<Vec<Vec2>> = Vec::new();
        let mut ring: Vec<Vec2> = Vec::new();
        for op in &region.ops {
            match *op {
                PathOp::MoveTo(p) => {
                    if ring.len() > 1 {
                        rings.push(std::mem::take(&mut ring));
                    }
                    ring.clear();
                    ring.push(p);
                }
                PathOp::LineTo(p) | PathOp::QuadTo(_, p) | PathOp::CubicTo(_, _, p) => {
                    ring.push(p);
                }
                PathOp::Close => {
                    if let Some(&first) = ring.first() {
                        ring.push(first);
                    }
                    if ring.len() > 1 {
                        rings.push(std::mem::take(&mut ring));
                    }
                    ring.clear();
                }
            }
        }
        if ring.len() > 1 {
            rings.push(ring);
        }
        let mut out = PathOps::new();
        for (r, ring) in rings.iter().enumerate() {
            let mut k = 0i32;
            let length = |t: &Self, k: i32, drawing: bool| if drawing {
                5.0 + 10.0 * t.roll(k, r as i32, 7)
            } else {
                1.5 + 3.5 * t.roll(k, r as i32, 8)
            };
            let mut drawing = true;
            let mut left = length(self, k, drawing);
            out.move_to(ring[0]);
            for pair in ring.windows(2) {
                let (a, b) = (pair[0], pair[1]);
                let seg = ((b.x - a.x).powi(2) + (b.y - a.y).powi(2)).sqrt();
                // A long side along an axis is where the edge of the map
                // cut the trail: the trail goes on, and has no edge there.
                if seg > CUT && (a.x == b.x || a.y == b.y) {
                    out.move_to(b);
                    continue;
                }
                let mut done = 0.0;
                while seg - done > left {
                    done += left;
                    let t = done / seg;
                    let p = Vec2::new(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t);
                    if drawing { out.line_to(p) } else { out.move_to(p) };
                    drawing = !drawing;
                    k += 1;
                    left = length(self, k, drawing);
                }
                left -= seg - done;
                if drawing {
                    out.line_to(b);
                }
            }
        }
        out
    }

    /// Three blades from a foot.
    fn tuft(&mut self, tx: i32, ty: i32, at: (f32, f32), h: f32) {
        // Blades stand up whatever way the rows go.
        let upright = std::mem::replace(&mut self.upright, false);
        for dx in [-2.4, 0.0, 2.4] {
            self.line(0, tx, ty, &[at, (at.0 + dx, at.1 - h + dx.abs() * 0.5)]);
        }
        self.upright = upright;
    }

    fn lay(&mut self, region: &PathOps, style: u8) {
        let (mut x0, mut y0) = (f32::MAX, f32::MAX);
        let (mut x1, mut y1) = (f32::MIN, f32::MIN);
        for op in &region.ops {
            let p = match *op {
                PathOp::MoveTo(p) | PathOp::LineTo(p) => p,
                PathOp::QuadTo(_, p) | PathOp::CubicTo(_, _, p) => p,
                PathOp::Close => continue,
            };
            x0 = x0.min(p.x);
            y0 = y0.min(p.y);
            x1 = x1.max(p.x);
            y1 = y1.max(p.y);
        }
        if x0 > x1 {
            return;
        }
        self.lines[0].0 = match style { 7 => 1.5, 10 => 1.3, 8 => 0.8, _ => 0.9 };
        self.outlined = matches!(style, 9 | 10);
        for ty in (y0 / TILE).floor() as i32..(y1 / TILE).ceil() as i32 {
            for tx in (x0 / TILE).floor() as i32..(x1 / TILE).ceil() as i32 {
                self.tile(tx, ty, style);
            }
        }
    }

    fn tile(&mut self, tx: i32, ty: i32, style: u8) {
        let r = |t: &Self, salt: u32| t.roll(tx, ty, salt);
        let spot = |t: &Self, salt: u32| {
            (3.0 + 26.0 * t.roll(tx, ty, salt), 3.0 + 26.0 * t.roll(tx, ty, salt + 50))
        };
        match style {
            // Furrows, running on from tile to tile.
            7 => for v in [4.0, 12.0, 20.0, 28.0] {
                let world = if self.upright { ty } else { tx } as f32 * TILE;
                let wave = |u: f32| v + 0.9 * ((world + u) * 0.11 + v).sin();
                let points: Vec<(f32, f32)> =
                    (0..=4).map(|i| i as f32 * 8.0).map(|u| (u, wave(u))).collect();
                self.line(0, tx, ty, &points);
                let lit: Vec<(f32, f32)> =
                    points.iter().map(|(u, v)| (*u, v + 2.6)).collect();
                self.line(1, tx, ty, &lit);
            },
            // Ears leaning with the wind.
            8 => for (i, v) in [5.0, 13.0, 21.0, 29.0].into_iter().enumerate() {
                for j in 0..4u32 {
                    let k = i as u32 * 8 + j;
                    let u = 3.0 + 8.0 * j as f32 + 2.0 * r(self, k);
                    let lean = 1.5 + 2.0 * r(self, k + 100);
                    self.line(0, tx, ty, &[(u, v + 2.5), (u + lean, v - 2.5)]);
                    self.blob(1, tx, ty, (u + lean, v - 3.0), (1.0, 1.5));
                }
            },
            // Two rows of heads to the tile.
            9 => for (i, v) in [8.0, 24.0].into_iter().enumerate() {
                self.line(1, tx, ty, &[(0.0, v + 8.0), (32.0, v + 8.0)]);
                for j in 0..3u32 {
                    let size = 3.1 + 1.0 * r(self, i as u32 * 4 + j);
                    self.blob(1, tx, ty, (5.3 + 10.67 * j as f32, v), (size, size));
                    self.blob(0, tx, ty, (5.3 + 10.67 * j as f32, v), (1.0, 1.0));
                }
            },
            // A row of vines tied along their wire.
            10 => {
                self.line(0, tx, ty, &[(0.0, 16.0), (32.0, 16.0)]);
                for j in 0..3u32 {
                    let size = 4.2 + 1.4 * r(self, j);
                    let v = 16.0 + 1.6 * (r(self, j + 9) - 0.5);
                    self.blob(1, tx, ty, (5.3 + 10.67 * j as f32, v), (size, size));
                }
            }
            11 => for (i, v) in [4.0, 12.0, 20.0, 28.0].into_iter().enumerate() {
                for j in 0..4u32 {
                    let u = 2.0 + 8.0 * j as f32 + 2.0 * r(self, i as u32 * 8 + j);
                    self.line(0, tx, ty, &[(u, v), (u + 3.2, v)]);
                }
            },
            12 => {
                for j in 0..2 {
                    let at = spot(self, j);
                    self.tuft(tx, ty, at, 4.5);
                }
                for j in 10..13 {
                    if r(self, j + 20) < 0.4 {
                        let at = spot(self, j);
                        self.blob(1, tx, ty, at, (1.3, 1.3));
                    }
                }
            }
            13 => {
                if r(self, 1) < 0.35 {
                    let (u, v) = spot(self, 2);
                    let (a, b) = (7.0 + 5.0 * r(self, 3), 3.0 + 2.0 * r(self, 4));
                    self.blob(1, tx, ty, (u, v), (a, b));
                    self.line(2, tx, ty, &[(u - a * 0.5, v), (u + a * 0.3, v)]);
                }
                for j in 5..7 {
                    if r(self, j + 20) < 0.7 {
                        let at = spot(self, j);
                        self.tuft(tx, ty, at, 6.5);
                    }
                }
            }
            14 => {
                for j in 0..4 {
                    let at = spot(self, j);
                    let size = 1.4 + 1.2 * r(self, j + 20);
                    self.blob(1, tx, ty, at, (size, size));
                }
                let at = spot(self, 8);
                self.tuft(tx, ty, at, 4.0);
            }
            15 => for j in 0..5 {
                let (u, v) = spot(self, j);
                let a = std::f32::consts::TAU * r(self, j + 20);
                let kind = usize::from(j % 2 == 0);
                self.line(kind, tx, ty, &[(u, v), (u + 3.2 * a.cos(), v + 3.2 * a.sin())]);
            },
            16 => {
                for j in 0..3 {
                    let at = spot(self, j);
                    self.blob(1, tx, ty, at, (1.0, 1.0));
                }
                if r(self, 9) < 0.3 {
                    let (u, v) = spot(self, 4);
                    self.line(0, tx, ty, &[
                        (u, v), (u + 5.0, v + 3.0), (u + 7.0, v + 9.0), (u + 13.0, v + 10.0),
                    ]);
                }
            }
            17 => for j in 0..3 {
                let at = spot(self, j);
                self.tuft(tx, ty, at, 4.0);
            },
            2 => {
                for j in 0..3 {
                    let at = spot(self, j);
                    self.blob(0, tx, ty, at, (0.7, 0.7));
                }
                if r(self, 9) < 0.35 {
                    let (u, v) = spot(self, 4);
                    self.line(0, tx, ty, &[
                        (u, v), (u + 5.0, v - 2.0), (u + 11.0, v - 2.0), (u + 16.0, v),
                    ]);
                }
            }
            3 => if r(self, 9) < 0.5 {
                let at = spot(self, 1);
                self.blob(1, tx, ty, at, (4.0 + 3.0 * r(self, 2), 2.2));
            },
            4 => if r(self, 9) < 0.3 {
                let (u, v) = spot(self, 1);
                self.line(0, tx, ty, &[
                    (u, v), (u + 5.0, v - 2.5), (u + 12.0, v - 3.0), (u + 18.0, v - 0.5),
                ]);
            },
            // Grit, and now and then a pebble.
            TRODDEN => {
                for j in 0..7 {
                    let at = spot(self, j);
                    let size = 0.5 + 0.4 * r(self, j + 20);
                    self.blob(0, tx, ty, at, (size, size));
                }
                if r(self, 9) < 0.45 {
                    let at = spot(self, 10);
                    let size = 1.4 + 1.0 * r(self, 11);
                    self.blob(1, tx, ty, at, (size, size * 0.75));
                }
            }
            5 | 6 => for j in 0..6 {
                let at = spot(self, j);
                let size = 1.1 + 1.3 * r(self, j + 20);
                self.blob(usize::from(j % 2 == 0), tx, ty, at, (size, size * 0.8));
            },
            _ => {
                for j in 0..3 {
                    let at = spot(self, j);
                    self.blob((j % 2) as usize, tx, ty, at, (0.9, 0.9));
                }
            }
        }
    }

    fn flush<P: Painter + ?Sized>(self, painter: &mut P, tones: &EarthPalette) {
        let stroke = |width: f32| Stroke {
            width,
            line_cap: LineCap::Round,
            line_join: LineJoin::Round,
        };
        let [(w0, shade), (w1, light), (w2, over)] = self.lines;
        let [dark, bright] = self.dots;
        for (path, color, width) in [(shade, tones.shadow, w0), (light, tones.highlight, w1)] {
            if !path.ops.is_empty() {
                painter.stroke_path(&path, &Paint::solid(color), &stroke(width));
            }
        }
        if !bright.ops.is_empty() {
            painter.fill_path(&bright, &Paint::solid(tones.highlight), FillRule::Winding);
            if self.outlined {
                painter.stroke_path(&bright, &Paint::solid(tones.shadow), &stroke(0.7));
            }
        }
        if !dark.ops.is_empty() {
            painter.fill_path(&dark, &Paint::solid(tones.shadow), FillRule::Winding);
        }
        if !over.ops.is_empty() {
            painter.stroke_path(&over, &Paint::solid(tones.shadow), &stroke(w2));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::material::Family;
    use crate::painter::test_util::{MockPainter, PainterCall};

    fn one_tile_path() -> PathOps {
        let mut p = PathOps::new();
        p.move_to(Vec2::new(0.0, 0.0))
            .line_to(Vec2::new(32.0, 0.0))
            .line_to(Vec2::new(32.0, 32.0))
            .line_to(Vec2::new(0.0, 32.0))
            .close();
        p
    }

    #[test]
    fn each_style_has_a_distinct_base_colour() {
        let mut seen = Vec::new();
        for style in 0..STYLES {
            let p = palette(style);
            let key = (p.base.r, p.base.g, p.base.b);
            assert!(!seen.contains(&key), "style {style} reuses base {key:?}");
            seen.push(key);
        }
    }

    #[test]
    fn each_style_has_distinct_highlight_and_shadow_from_base() {
        for style in 0..STYLES {
            let p = palette(style);
            assert_ne!(p.base, p.highlight, "style {style}: highlight==base");
            assert_ne!(p.base, p.shadow, "style {style}: shadow==base");
        }
    }

    #[test]
    fn every_ground_is_a_wash_under_its_texture() {
        let mut seen = Vec::new();
        for style in 0..STYLES {
            let mut p = MockPainter::default();
            paint(&mut p, &one_tile_path(), &Material::new(Family::Earth, style, 0, 0, 0));
            let PainterCall::FillPath(_, paint, _) = &p.calls[0] else {
                panic!("style {style}: {:?}", p.calls[0]);
            };
            assert_eq!(paint.color, WASHES[style as usize].base, "style {style}");
            assert!(!seen.contains(&format!("{:?}", paint.color)), "{style}");
            seen.push(format!("{:?}", paint.color));
            assert!(p.calls.len() > 3, "style {style} is not flat");
            assert_eq!(p.clip_depth, 0);
        }
    }

    #[test]
    fn ink_prints_the_grounds_on_paper() {
        use crate::painter::ink::InkPainter;
        for style in 0..STYLES {
            let mut p = MockPainter::default();
            let m = Material::new(Family::Earth, style, 0, 0, 0);
            paint(&mut InkPainter::new(&mut p), &one_tile_path(), &m);
            assert_eq!(p.calls.len() == 1, style == 1, "only grass is flat");
        }
    }

    /// A trail as it comes: no side runs along an axis.
    fn band() -> PathOps {
        let mut p = PathOps::new();
        p.move_to(Vec2::new(0.0, 1.0))
            .line_to(Vec2::new(64.0, 4.0))
            .line_to(Vec2::new(128.0, 0.0))
            .line_to(Vec2::new(126.0, 32.0))
            .line_to(Vec2::new(64.0, 28.0))
            .line_to(Vec2::new(3.0, 31.0))
            .close();
        p
    }

    fn edges(calls: &[PainterCall]) -> Vec<PathOps> {
        calls.iter().filter_map(|c| match c {
            PainterCall::StrokePath(path, paint, stroke)
                if paint.color == WASHES[0].shadow && stroke.width == TRAIL_EDGE =>
            {
                Some(path.clone())
            }
            _ => None,
        }).collect()
    }

    #[test]
    fn a_trail_has_broken_edges_and_a_trodden_texture() {
        let mut p = MockPainter::default();
        paint(&mut p, &band(), &Material::new(Family::Earth, 0, TRAIL, 0, 5));
        let edges = edges(&p.calls);
        assert_eq!(edges.len(), 1, "the edges in one stroke");
        let dashes = edges[0].ops.iter()
            .filter(|op| matches!(op, PathOp::MoveTo(_))).count();
        assert!(dashes >= 12, "broken into dashes: {dashes}");
        let dots = p.calls.iter().filter(|c| matches!(
            c, PainterCall::FillPath(_, paint, _) if paint.color != WASHES[0].base
        )).count();
        assert!(dots >= 1, "trodden earth");
        assert_eq!(p.clip_depth, 0);
    }

    #[test]
    fn a_trail_goes_by_its_seed() {
        let mut a = MockPainter::default();
        let mut b = MockPainter::default();
        paint(&mut a, &band(), &Material::new(Family::Earth, 0, TRAIL, 0, 5));
        paint(&mut b, &band(), &Material::new(Family::Earth, 0, TRAIL, 0, 6));
        assert_ne!(edges(&a.calls), edges(&b.calls));
    }

    #[test]
    fn a_patch_of_dirt_has_no_edges() {
        let mut p = MockPainter::default();
        paint(&mut p, &band(), &Material::new(Family::Earth, 0, 0, 0, 5));
        assert!(edges(&p.calls).is_empty());
    }

    #[test]
    fn a_trail_cut_by_the_edge_of_the_map_has_no_edge_there() {
        // A long side along an axis is where the map cut it.
        let mut p = MockPainter::default();
        paint(&mut p, &one_tile_path(), &Material::new(Family::Earth, 0, TRAIL, 0, 5));
        let edges = edges(&p.calls);
        assert!(edges[0].ops.iter().all(|op| !matches!(
            op, PathOp::LineTo(_)
        )), "a square is all straight sides: nothing to draw");
    }
}
