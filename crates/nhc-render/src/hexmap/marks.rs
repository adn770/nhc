//! The marks of the places: small pictures in ink and a little colour,
//! about a point, some twenty-four units wide.

use crate::painter::{Color, PathOps, Vec2};

use super::land::Land;
use Tone::*;

/// What a part of a mark is filled with.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Tone {
    Line,
    Dark,
    Paper,
    Roof,
    Stone,
    Straw,
    Wood,
    Leaf,
    Water,
    Glow,
}

impl Tone {
    pub fn color(self) -> Option<Color> {
        Some(match self {
            Line => return None,
            Dark => Color::rgb(0x3a, 0x30, 0x2a),
            Paper => Color::rgb(0xfb, 0xf5, 0xe6),
            Roof => Color::rgb(0xc9, 0x7b, 0x5c),
            Stone => Color::rgb(0xcf, 0xca, 0xc0),
            Straw => Color::rgb(0xe3, 0xc6, 0x7c),
            Wood => Color::rgb(0xb0, 0x8a, 0x5e),
            Leaf => Color::rgb(0x8f, 0xb0, 0x6c),
            Water => Color::rgb(0x8f, 0xbd, 0xd2),
            Glow => Color::rgb(0xc3, 0xa2, 0xdb),
        })
    }

    /// Its colour in a land: what is green elsewhere lies under the snow
    /// of icelands and the ash of deadlands.
    pub fn on(self, land: &Land) -> Option<Color> {
        match (self, land.id) {
            (Leaf, "icelands" | "deadlands") => Some(land.tint),
            _ => self.color(),
        }
    }
}

type Mark = &'static [(Tone, &'static str)];

const FARM: Mark = &[
    (Straw, "M2,7l3,-7h8l-3,7z"),
    (Line, "M4.7,7l3,-7M7.4,7l3,-7"),
    (Paper, "M-9,7v-7h9v7z"),
    (Roof, "M-11,0l6.5,-7l6.5,7z"),
    (Dark, "M-6,7v-4h3v4z"),
];

/// The marks of the features and the small features, by their ids in
/// `nhc/hexcrawl/model.py`.
pub const MARKS: &[(&str, Mark)] = &[
    ("village", &[
        (Paper, "M-3.5,-1v-4h7v4z"),
        (Roof, "M-5,-5l5,-5l5,5z"),
        (Paper, "M-9,7v-5h7v5z"),
        (Roof, "M-10.5,2l5,-5.5l5,5.5z"),
        (Paper, "M2,7v-4h7v4z"),
        (Roof, "M.5,3l5,-5l5,5z"),
        (Dark, "M-6.5,7v-3h2v3zM4.5,7v-2.6h2v2.6z"),
    ]),
    ("city", &[
        (Paper, "M-6.5,-2v-6h5v6z"),
        (Roof, "M-7.5,-8l3.5,-4l3.5,4z"),
        (Stone, "M0,-2v-10h5v10z"),
        (Roof, "M-1,-12l3.5,-5l3.5,5z"),
        (Stone, "M-13,8v-13h1.5v2h1.5v-2h1.5v2h1.5v-2h1.5v5\
                 h11v-5h1.5v2h1.5v-2h1.5v2h1.5v-2h1.5v13z"),
        (Dark, "M-2.5,8v-4q2.5,-4 5,0v4z"),
    ]),
    ("community", &[
        (Straw, "M-3,0q1,-10 4,-10q3,0 4,10z"),
        (Straw, "M-11,7q1,-11 5,-11q4,0 5,11z"),
        (Straw, "M1,7q1,-9 4.5,-9q3.5,0 4.5,9z"),
        (Dark, "M-7.5,7v-4h3v4zM4.3,7v-3.4h2.4v3.4z"),
    ]),
    ("tower", &[
        (Stone, "M-4,8l1,-14h6l1,14z"),
        (Stone, "M-5,-6v-5h2.2v1.8h1.7v-1.8h2.2v1.8h1.7v-1.8h2.2v5z"),
        (Dark, "M-1,-1v-3h2v3zM-1.5,8v-4h3v4z"),
    ]),
    ("keep", &[
        (Stone, "M-5,0v-12h2v2h2v-2h2v2h2v-2h2v12z"),
        (Line, "M0,-12v-5l5,1.7l-5,1.7"),
        (Stone, "M-12,8v-11h2v2h2v-2h2v2h12v-2h2v2h2v-2h2v11z"),
        (Dark, "M-2.5,8v-4q2.5,-4 5,0v4z"),
    ]),
    ("mansion", &[
        (Paper, "M-11,7v-7h22v7z"),
        (Roof, "M-12.5,0l3.5,-6h18l3.5,6z"),
        (Paper, "M-3.5,7v-9l3.5,-4l3.5,4v9z"),
        (Dark, "M-9,4.5v-2.5h2.4v2.5zM6.6,4.5v-2.5h2.4v2.5z\
                M-1.3,7v-4h2.6v4z"),
    ]),
    ("farm", FARM),
    ("cottage", &[
        (Stone, "M3,-2v-6h2.4v6z"),
        (Paper, "M-6,7v-6h12v6z"),
        (Straw, "M-8.5,1q3,-8 8.5,-8q5.5,0 8.5,8z"),
        (Dark, "M-1.5,7v-4h3v4z"),
    ]),
    ("temple", &[
        (Paper, "M-8.5,6v-10h17v10z"),
        (Line, "M-5,6v-10M-1.7,6v-10M1.7,6v-10M5,6v-10"),
        (Roof, "M-10.5,-4l10.5,-7l10.5,7z"),
        (Stone, "M-10.5,6h21v2.2h-21z"),
    ]),
    ("cave", &[
        (Stone, "M-12,8q1,-9 5,-11q5,-7 10,-2q7,2 9,13z"),
        (Line, "M-7,2l-1.5,3M7,0l1.5,3.5"),
        (Dark, "M-4.5,8q0,-9 4.5,-9q4.5,0 4.5,9z"),
    ]),
    ("ruin", &[
        (Stone, "M-10,7v-11l1.5,2l1,-1.5l1.5,3v7.5z"),
        (Stone, "M-3,7v-5l2,-1l1,-3l2,1v8z"),
        (Stone, "M5,7v-15h3.5l.5,4l1.5,1v10z"),
        (Line, "M-5.5,7.5h2M3,7.5h1.5M-12,7.5h1M6,-3h2M6.5,1h2.5"),
    ]),
    ("hole", &[
        (Wood, "M-11,1q0,-6.5 11,-6.5q11,0 11,6.5q0,6.5 -11,6.5\
                q-11,0 -11,-6.5z"),
        (Dark, "M-8,1.5q0,-4.5 8,-4.5q8,0 8,4.5q0,4.5 -8,4.5\
                q-8,0 -8,-4.5z"),
    ]),
    ("graveyard", &[
        (Stone, "M-10,7v-7q2.7,-5 5.4,0v7z"),
        (Stone, "M4.5,7v-6q2.7,-5 5.4,0v6z"),
        (Stone, "M-1.2,3v-7h-2.5v-2.4h2.5v-3h2.4v3h2.5v2.4h-2.5v7z"),
        (Line, "M-11.5,7.5h23M-8.5,2h2.5M6,3h2.5"),
    ]),
    ("crystals", &[
        (Water, "M-9,7l-2,-6l3,-5l3.5,5l0,6z"),
        (Glow, "M4,7l1,-8l3.5,-4l2.5,5l-2.5,7z"),
        (Glow, "M-4,7l-1.5,-12l4,-7l5,6l-1,13z"),
        (Line, "M-1.5,-12l.5,19M8.5,-5l-1.5,12M-8,-4l1,11"),
    ]),
    ("stones", &[
        (Stone, "M-10,7l.5,-10h3.5l.5,10z"),
        (Stone, "M-1.5,7l.5,-10h3.5l.5,10z"),
        (Stone, "M-11.5,-3v-3.5h16v3.5z"),
        (Stone, "M7,7l.5,-8l3,-1l1,9z"),
    ]),
    ("wonder", &[
        (Line, "M0,-13v-3M-5,-11l-2,-2.5M5,-11l2,-2.5"),
        (Straw, "M-12,7l12,-17l12,17z"),
        (Wood, "M0,-10l12,17h-7z"),
        (Line, "M-9.2,3h12.6M-6.4,-1h8.2M-3.5,-5h5"),
    ]),
    ("portal", &[
        (Stone, "M-8,8v-9q0,-9 8,-9q8,0 8,9v9z"),
        (Glow, "M-5,8v-9q0,-5.5 5,-5.5q5,0 5,5.5v9z"),
        (Line, "M0,1q-1.5,-1.5 0,-2.5q3,-.5 2.5,2.5q-1.5,3.5 -4.5,1.5\
                q-2.5,-4 1,-6"),
    ]),
    ("lake", &[
        (Water, "M-12,1q2,-8 11,-7t13,7q-3,7 -12,7t-12,-7z"),
        (Line, "M-6,0q2,-2 4,0t4,0M-1,4q2,-2 4,0t4,0"),
    ]),
    ("river", &[
        (Water, "M-12,1q2,-8 11,-7t13,7q-3,7 -12,7t-12,-7z"),
        (Stone, "M-10,5v-3q10,-11 20,0v3h-3q-7,-7 -14,0z"),
    ]),
    ("well", &[
        (Line, "M-4.5,1v-7M4.5,1v-7M0,-6v5"),
        (Stone, "M-6,7v-6h12v6z"),
        (Line, "M-6,4h12M-2,4v3M2,1v3"),
        (Roof, "M-7.5,-5.5l7.5,-5l7.5,5z"),
    ]),
    ("shrine", &[
        (Stone, "M-5,7v-9h10v9z"),
        (Roof, "M-7.5,-2l7.5,-6.5l7.5,6.5z"),
        (Dark, "M-2.3,7v-5q2.3,-4 4.6,0v5z"),
        (Straw, "M0,6q-1.7,-1.5 0,-4q1.7,2.5 0,4z"),
    ]),
    ("signpost", &[
        (Wood, "M-1,8v-17h2v17z"),
        (Paper, "M-1.5,-7.5h8l2.5,2.3l-2.5,2.3h-8z"),
        (Paper, "M1.5,-1.5h-7.5l-2.5,2.2l2.5,2.2h7.5z"),
    ]),
    ("campsite", &[
        (Paper, "M-12,7l7,-13l7,13z"),
        (Dark, "M-7.5,7l2.5,-7l2.5,7z"),
        (Straw, "M7.5,5q-4.5,-3 0,-9q4.5,6 0,9z"),
        (Line, "M4,7l7,-2.5M4,4.5l7,2.5"),
    ]),
    ("orchard", &[
        (Line, "M-5,0v-3M5,0v-3M-9,8v-3M0,8v-3M9,8v-3"),
        (Leaf, "M-8.5,-6q0,-4 3.5,-4q3.5,0 3.5,4q0,3.5 -3.5,3.5\
                q-3.5,0 -3.5,-3.5z"),
        (Leaf, "M1.5,-6q0,-4 3.5,-4q3.5,0 3.5,4q0,3.5 -3.5,3.5\
                q-3.5,0 -3.5,-3.5z"),
        (Leaf, "M-12.5,2q0,-4 3.5,-4q3.5,0 3.5,4q0,3.5 -3.5,3.5\
                q-3.5,0 -3.5,-3.5z"),
        (Leaf, "M-3.5,2q0,-4 3.5,-4q3.5,0 3.5,4q0,3.5 -3.5,3.5\
                q-3.5,0 -3.5,-3.5z"),
        (Leaf, "M5.5,2q0,-4 3.5,-4q3.5,0 3.5,4q0,3.5 -3.5,3.5\
                q-3.5,0 -3.5,-3.5z"),
    ]),
    ("cairn", &[
        (Stone, "M-8.5,7q-.5,-5 4,-5h9q4.5,0 4,5z"),
        (Stone, "M-5.5,2q0,-4.5 5.5,-4.5q5.5,0 5.5,4.5z"),
        (Stone, "M-3,-2.5q0,-4 3,-4q3,0 3,4z"),
    ]),
    ("animal_den", &[
        (Wood, "M-11,7q3,-13 11,-13q8,0 11,13z"),
        (Line, "M-7,0l-2,-3M0,-6v-3M7,0l2,-3"),
        (Dark, "M-4.5,7q0,-7 4.5,-7q4.5,0 4.5,7z"),
    ]),
    ("hollow_log", &[
        (Line, "M2,-2l3,-5M4,-5.5h3"),
        (Wood, "M-7,-2h14q4,0 4,4.5q0,4.5 -4,4.5h-14z"),
        (Dark, "M-7,-2q3.5,0 3.5,4.5q0,4.5 -3.5,4.5\
                q-3.5,0 -3.5,-4.5q0,-4.5 3.5,-4.5z"),
        (Line, "M0,1h6M1,4h7"),
    ]),
    ("mushroom_ring", &[
        (Paper, "M-1,-3v-4h2v4zM-9,3v-4h2v4zM7,3v-4h2v4z\
                 M-5,8v-4h2v4zM3,8v-4h2v4z"),
        (Roof, "M-3.5,-6.5q3.5,-6 7,0z"),
        (Roof, "M-11.5,-.5q3.5,-6 7,0z"),
        (Roof, "M4.5,-.5q3.5,-6 7,0z"),
        (Roof, "M-7.5,4.5q3.5,-6 7,0z"),
        (Roof, "M.5,4.5q3.5,-6 7,0z"),
    ]),
    ("herb_patch", &[
        (Line, "M-6,7q0,-6 -2,-9M0,7v-12M6,7q0,-6 2,-9"),
        (Leaf, "M-6,3q-5,0 -6,-4q5,0 6,4zM0,1q-4,0 -5,-4q4,0 5,4z\
                M0,1q4,0 5,-4q-4,0 -5,4zM6,3q5,0 6,-4q-5,0 -6,4z"),
        (Glow, "M-8,-2q-3,-2 0,-5q3,3 0,5zM0,-5q-3,-2 0,-5q3,3 0,5z\
                M8,-2q-3,-2 0,-5q3,3 0,5z"),
    ]),
    ("bone_pile", &[
        (Line, "M-11,2l22,6M-11,8l22,-6M-12,1l1,2M11,6.5l1,2\
                M-12,7l1.5,2M10.5,1.5l1.5,1.5"),
        (Paper, "M-5.5,-1q0,-7.5 5.5,-7.5q5.5,0 5.5,7.5l-2,2v2.5\
                 h-7v-2.5z"),
        (Dark, "M-3.5,-1.5v-2.5h2.5v2.5zM1,-1.5v-2.5h2.5v2.5z\
                M-.6,1l.6,-1.5l.6,1.5z"),
    ]),
    ("standing_stone", &[
        (Stone, "M-4,8l.5,-15l4,-3l3.5,4l1,14z"),
        (Line, "M0,-5v7M0,-3l2,1.5M0,0l-2,1.5M-7,8h14"),
    ]),
    ("lair", &[
        (Stone, "M-12,8l2,-9l4,-1l3,-6l4,3l5,-1l3,8l3,6z"),
        (Dark, "M-6.5,8q0,-9 6.5,-9q6.5,0 6.5,9z"),
        (Paper, "M-5,2.5l1.5,3l1.2,-4.5zM5,2.5l-1.5,3l-1.2,-4.5z"),
    ]),
    ("nest", &[
        (Paper, "M-5.5,1q0,-6 3,-6q3,0 3,6zM0,1q0,-7 3,-7q3,0 3,7z"),
        (Wood, "M-10,-.5q10,4 20,0q-2,8 -10,8q-8,0 -10,-8z"),
        (Line, "M-7,3l6,2M0,5l7,-3M-11,0l3,1M11,-1l-3,1.5"),
    ]),
    ("burrow", &[
        (Wood, "M-11,5q1,-9 6,-9q5,0 6,9z"),
        (Dark, "M-8,5q0,-5.5 3,-5.5q3,0 3,5.5z"),
        (Wood, "M1,8q1,-8 5.5,-8q4.5,0 5.5,8z"),
        (Dark, "M4,8q0,-4.5 2.5,-4.5q2.5,0 2.5,4.5z"),
    ]),
    // ── Where people work, wait or lie in ambush ──
    ("watchpost", &[
        (Line, "M-5,8l2,-14M5,8l-2,-14M-4.5,4l8,-5M4.5,4l-8,-5"),
        (Wood, "M-5.5,-6h11v-4h-11z"),
        (Roof, "M-7,-11l7,-5.5l7,5.5z"),
        (Line, "M-3.5,-10v-1M3.5,-10v-1M-12,8v-5l1.2,-1.5l1.2,1.5v5\
                M9.6,8v-5l1.2,-1.5l1.2,1.5v5"),
    ]),
    ("windmill", &[
        (Paper, "M-4.5,8l1.5,-12h6l1.5,12z"),
        (Roof, "M-4,-4q4,-7 8,0z"),
        (Dark, "M-1.4,8v-4h2.8v4z"),
        (Straw, "M0,-5l-9,-6l-1.5,2.4l9,5.6zM0,-5l6,-9l2.4,1.5l-5.6,9z\
                 M0,-5l9,6l1.5,-2.4l-9,-5.6zM0,-5l-6,9l-2.4,-1.5l5.6,-9z"),
    ]),
    ("vineyard", &[
        (Line, "M-12,-3h24M-12,3h24M-12,8.5h24"),
        (Leaf, "M-11,-3q3,-5 6,0zM-3,-3q3,-5 6,0zM5,-3q3,-5 6,0z\
                M-11,3q3,-5 6,0zM-3,3q3,-5 6,0zM5,3q3,-5 6,0z\
                M-11,8.5q3,-5 6,0zM-3,8.5q3,-5 6,0zM5,8.5q3,-5 6,0z"),
        (Glow, "M-8.5,-3h1.6v2.4h-1.6zM7.5,3h1.6v2.4h-1.6zM-.8,3h1.6v2.4h-1.6z"),
    ]),
    ("apiary", &[
        (Line, "M-11,7.5v-2h9v2M2,7.5v-2h9v2"),
        (Straw, "M-10.5,5.5q-1,-10 4,-10q5,0 4,10z"),
        (Straw, "M2.5,5.5q-1,-10 4,-10q5,0 4,10z"),
        (Line, "M-10.6,2.3h8M-10,-1h7M2.4,2.3h8M3,-1h7"),
        (Dark, "M-7.5,5.5v-2h2v2zM5.5,5.5v-2h2v2z\
                M-1,-9h1.6v1.2h-1.6zM4,-11h1.6v1.2h-1.6zM-7,-10h1.6v1.2h-1.6z"),
    ]),
    ("sheepfold", &[
        (Paper, "M-6,2q-2,-6 3,-6q3,-2 6,0q5,0 3,6q-6,3 -12,0z"),
        (Dark, "M5,-3l4,-1.5l1.5,3l-3.5,2z"),
        (Line, "M-3.5,3v3M3,3v3M-12,8v-6M12,8v-6M-6,8v-2.5M0,8v-2M6,8v-2.5\
                M-13,6.5h26M-13,3.8h5M8,3.8h5"),
    ]),
    ("woodcutters", &[
        (Wood, "M-11,8v-5h13v5zM-8,3v-4.5h8v4.5z"),
        (Line, "M-11,5.5h13M-4.5,8v-5M-4,3v-4.5"),
        (Wood, "M5,8l2.5,-20h1.8l-1.6,20z"),
        (Stone, "M4.5,-12l6,0q3,2.5 2.5,6q-3,-2.5 -8.8,-2z"),
    ]),
    ("charcoal_kiln", &[
        (Wood, "M-11,8q1,-13 11,-13q10,0 11,13z"),
        (Line, "M-7,4l3,-1.5M-3,0l3,-1M3,4.5l3.5,1M-2,5.5l3,-1M5,0l2,1.5"),
        (Dark, "M-2,-3.5h4v1.8h-4z"),
        (Line, "M-1,-7q-3,-2.5 0,-5t0,-4.5M3,-7q-3,-2 0,-4t0,-3"),
    ]),
    ("quarry", &[
        (Stone, "M-13,8v-16h7v5h6v5h6v6z"),
        (Line, "M-13,-3h7M-13,2h13M-9.5,-8v5M-4,-3v5M-8,2v6M-2,2v6"),
        (Wood, "M4,-1l8,-9l1.2,1.2l-8,9z"),
        (Dark, "M7,-12.5q5,0 7,6q-3.5,-3 -8,-4z"),
        (Stone, "M8,8v-3.5h5v3.5z"),
    ]),
    ("gallows", &[
        (Wood, "M-8,8v-22h2.4v22z"),
        (Wood, "M-8,-14h16v2.4h-16z"),
        (Line, "M-5.6,-6l5.5,-5.6M5,-11.6v5.5M-12,8.2h20"),
        (Line, "M5,-6q-3,2 -2,4.5q2,2 4,0q1,-2.5 -2,-4.5z"),
    ]),
    ("broken_wagon", &[
        (Paper, "M-9,-1q0,-9 8,-10q8,-1 9,6z"),
        (Line, "M-4,-2.5q0,-6 2,-8.4M2.5,-3.8q0,-5 1,-7"),
        (Wood, "M-11,1l21,-6v4.5l-20,6z"),
        (Stone, "M-10,5q0,-3.6 3.6,-3.6q3.6,0 3.6,3.6q0,3.6 -3.6,3.6\
                 q-3.6,0 -3.6,-3.6z"),
        (Line, "M-6.4,1.4v7.2M-10,5h7.2M4,8.4h8l-3.5,-2.4M8,1l4.5,3"),
    ]),
    ("outlaw_camp", &[
        (Roof, "M-9,6l7,-14l7,14z"),
        (Dark, "M-4.5,6l2.5,-7l2.5,7z"),
        (Line, "M-2,-8v-7"),
        (Dark, "M-2,-15.5h9l-2.5,2.5l2.5,2.5h-9z"),
        (Wood, "M-13,8.5v-6l1.4,-2l1.4,2v6zM7,8.5v-6l1.4,-2l1.4,2v6z\
                M10.4,8.5v-6l1.4,-2l1.4,2v6z"),
    ]),
    // ── What others left behind ──
    ("barrow", &[
        (Leaf, "M-13,8q2,-14 13,-14q11,0 13,14z"),
        (Stone, "M-5,8v-8h2.6v8zM2.4,8v-8h2.6v8z"),
        (Dark, "M-2.4,8v-6h4.8v6z"),
        (Stone, "M-6.5,2.2v-3h13v3z"),
    ]),
    ("barrow_field", &[
        (Leaf, "M-6,-1q6,-10 12,0z"),
        (Stone, "M-1,-5.6l.4,-5.4l1.4,-.6l.6,6z"),
        (Leaf, "M-14,8q7,-13 14,0z"),
        (Stone, "M-8,1.4l.4,-5.6l1.4,-.6l.6,6.2z"),
        (Dark, "M-8.6,8v-3.2h3.2v3.2z"),
        (Leaf, "M1,8q6.4,-12 12.8,0z"),
        (Stone, "M6.4,2.2l.4,-5.4l1.4,-.6l.6,6z"),
    ]),
    ("battlefield", &[
        (Stone, "M-10,-11l1.8,-.8l12.5,15l-1.5,1.3z"),
        (Stone, "M10,-11l-1.8,-.8l-12.5,15l1.5,1.3z"),
        (Line, "M-1,6.5l6.5,-5.5M1,6.5l-6.5,-5.5"),
        (Wood, "M3.5,4l1.5,-1.2l4,4.6l-1.5,1.2zM-3.5,4l-1.5,-1.2l-4,4.6l1.5,1.2z"),
    ]),
    ("fallen_colossus", &[
        (Stone, "M-10,8q-3,-9 1,-14q5,-6 12,-3q8,3 8,10l-2,7z"),
        (Line, "M-9,-6q7,3 11,-3M-1,-1l-2,5l3,.5"),
        (Dark, "M-7,-1h4v1.8h-4zM1.5,-.5h4v1.8h-4z"),
        (Line, "M-5,6.4h7M-13,8.4h26"),
    ]),
    ("labyrinth", &[
        (Leaf, "M-12,8v-20h24v20h-9v-3h6v-14h-18v14h9v3z"),
        (Leaf, "M-6,2v-8h12v8h-3v-5h-6v5z"),
    ]),
    ("hill_figure", &[
        (Leaf, "M-14,8q4,-16 14,-16q10,0 14,16z"),
        (Paper, "M-8,1q4,-3 9,-2l4,-3l3,1.5l-1,1.5l-2,-.3l-2,3l2.5,4h-1.6\
                 l-3,-3.4h-3l-3,3.6h-1.6l2,-4.4l-3,1.5z"),
    ]),
    ("stone_garden", &[
        (Stone, "M-8.5,3v-6l-3,-4l1.5,-1l3,3h2l3,-4l1.5,1l-3,5v6z"),
        (Stone, "M-8,-8.5q2,-5 4,0q-2,4 -4,0z"),
        (Stone, "M-9.5,8v-5h7v5z"),
        (Stone, "M4,3v-4l-1,-3h7l-1,3v4z"),
        (Stone, "M4.5,-6.5q2,-5 4,0q-2,4 -4,0z"),
        (Stone, "M3,8v-5h7v5z"),
    ]),
    ("witch_circle", &[
        (Line, "M-5,8l-1.5,1M5,8l1.5,1M-11,8q-1.5,-2 0,-4q1.5,2 0,4z\
                M11,8q-1.5,-2 0,-4q1.5,2 0,4z"),
        (Dark, "M-7.5,-1h15q1,9 -7.5,9q-8.5,0 -7.5,-9z"),
        (Glow, "M-8.5,-3h17v2.6h-17z"),
        (Glow, "M-4,-6q-2,-2 0,-4q2,2 0,4zM1,-9q-2.4,-2.4 0,-5q2.4,2.6 0,5z\
                M5,-5q-1.6,-1.6 0,-3.4q1.6,1.8 0,3.4z"),
    ]),
    // ── Freaks of nature ──
    ("hot_spring", &[
        (Water, "M-12,4q1,-5 12,-5t12,5q-1,4.5 -12,4.5t-12,-4.5z"),
        (Line, "M-5.5,-3q-3,-2.6 0,-5.2t0,-5.2M0,-4q-3,-2.8 0,-5.6t0,-5.6\
                M5.5,-3q-3,-2.6 0,-5.2t0,-5.2M-6,4.5q2,-1.6 4,0t4,0"),
    ]),
    ("great_tree", &[
        (Wood, "M-6,8.5q4,-3 3.5,-11h5q-.5,8 3.5,11q-6,-2.5 -12,0z"),
        (Leaf, "M-10,0q-4,-3 -1,-6.5q-1,-5 4.5,-5.5q2.5,-5 7,-3.5q5.5,-1.5 7,4\
                q5.5,1 3.5,6q2,4 -3,5.5q-4,2.5 -8,.5q-5,2 -10,-.5z"),
        (Line, "M-6,-5q2,-2 4,0M2,-9q2,-2 4,0M3,-3q2,-2 4,0"),
    ]),
    ("fallen_star", &[
        (Wood, "M-13,4q0,-5 13,-5t13,5q0,5 -13,5t-13,-5z"),
        (Dark, "M-9,4q0,-3 9,-3t9,3q0,3 -9,3t-9,-3z"),
        (Straw, "M0,5.5l-2,-3.6l-4,-.6l3,-2.8l-.8,-4l3.8,1.9l3.8,-1.9\
                 l-.8,4l3,2.8l-4,.6z"),
        (Line, "M4,-7l5.5,-8M7.5,-6l4.5,-6M1,-8l3,-6"),
    ]),
    ("giant_bones", &[
        (Paper, "M-13,6q-1,-8 5,-8q5,0 5,5l-2,1v3h-6z"),
        (Dark, "M-10.5,2.5h2.6v2.4h-2.6z"),
        (Line, "M-3,3q6,-4 16,2"),
        (Paper, "M-1,8q-1,-15 4,-17q-2,8 -1.4,17z\
                 M4.5,8q-1,-15 4,-17q-2,8 -1.4,17z\
                 M10,8q-1,-11 3,-13q-1,6 -1,13z"),
    ]),
    ("oasis", &[
        (Water, "M-12,5q1,-3.6 11,-3.6t12,3.6q-1,3.6 -12,3.6t-11,-3.6z"),
        (Wood, "M4.5,3q.5,-7 -2,-12l1.6,-.6q3.4,6 2.8,12.6z"),
        (Leaf, "M3,-9q-5,-5 -9,0q5,-1.5 9,0zM3,-9q-2,-7 -8,-6q5,1.5 8,6z\
                M3,-9q1,-7 8,-6q-5,2 -8,6zM3,-9q6,-4 9,2q-4.5,-3 -9,-2z"),
    ]),
    ("tar_pit", &[
        (Dark, "M-13,3q2,-7 11,-6t15,4q0,7 -12,7t-14,-5z"),
        (Paper, "M-3,2l-1,-8l2,-3l1.5,3l.5,8zM2.5,3l1.5,-7l2,-1l0,8z"),
        (Stone, "M-9.5,3.5q1.6,-3 3.2,0q-1.6,2 -3.2,0z\
                 M7,4.5q1.6,-3 3.2,0q-1.6,2 -3.2,0z"),
    ]),
    ("frozen_pool", &[
        (Paper, "M-13,1q3,-8 12,-7t13,6q-1,8 -13,7.5t-12,-6.5z"),
        (Line, "M-3,0l-4,-3l-3,1M4,-1l3,-3M4,3l4,2M-3,3.5l-3,2.5"),
        (Dark, "M-3.5,1.5q0,-2.4 3.7,-2.4t3.7,2.4q0,2.4 -3.7,2.4t-3.7,-2.4z"),
        (Line, "M0,1.5v-7l8,-8"),
    ]),
    ("web_thicket", &[
        (Line, "M0,-3l0,-13M0,-3l11,-8M0,-3l13,4M0,-3l6,11M0,-3l-6,11\
                M0,-3l-13,4M0,-3l-11,-8M0,-8l4,1.5l1.5,4.5l-3,3.5h-5l-3,-3.5\
                l1.5,-4.5zM0,-12.5l7.5,3l2,7l-5,6.5h-9l-5,-6.5l2,-7z"),
        (Dark, "M-2.6,-3q2.6,-5 5.2,0q-2.6,5 -5.2,0z"),
    ]),
    // ── On a river ──
    ("watermill", &[
        (Paper, "M-12,8v-10h12v10z"),
        (Roof, "M-13.5,-2l7.5,-7l7.5,7z"),
        (Dark, "M-8,8v-4.5h3v4.5z"),
        (Wood, "M0,1.5q0,-6.5 6.5,-6.5q6.5,0 6.5,6.5q0,6.5 -6.5,6.5\
                q-6.5,0 -6.5,-6.5z"),
        (Water, "M3.4,1.5q0,-3 3.1,-3q3.1,0 3.1,3q0,3 -3.1,3q-3.1,0 -3.1,-3z"),
        (Line, "M6.5,-5v13M0,1.5h13M2,-3l9,9M11,-3l-9,9"),
    ]),
    ("beaver_dam", &[
        (Water, "M-13,8.5v-7q4,-3 9,0t9,0l8,-1v8z"),
        (Wood, "M-9,5q2,-12 9,-12q7,0 9,12z"),
        (Line, "M-7,2l11,-6M-4,-3l10,6M-6,4.5l6,-10M7,4l-7,-9M-10,-1l4,2\
                M10,-2l-4,2"),
    ]),
    ("ferry", &[
        (Line, "M-13,-6q13,5 26,0M-5,-4v8M5,-4v8"),
        (Wood, "M-9,3h18l-2.5,4h-13z"),
        (Water, "M-13,9v-2.4q3.2,-2 6.5,0t6.5,0t6.5,0t6.5,0v2.4z"),
        (Wood, "M-13.5,2v-11h1.8v11zM11.7,2v-11h1.8v11z"),
    ]),
    ("waterfall", &[
        (Stone, "M-13,8v-17l4,-3l5,1v19zM13,8v-15l-3,-4l-6,0v19z"),
        (Water, "M-4,-11h8v17h-8z"),
        (Line, "M-1.6,-9v12M1.6,-7v12M-9,-5l2,4M9,-4l-2,5"),
        (Paper, "M-7,8.5q-1,-4 2.5,-3.5q1.5,-3 4.5,-1q3,-2 4.5,1\
                 q3.5,-.5 2.5,3.5z"),
    ]),
];

pub fn mark(name: &str) -> Option<Mark> {
    MARKS.iter().find(|(id, _)| *id == name).map(|(_, m)| *m)
}

/// The numbers and the letters of a path.
fn tokens(d: &str) -> Vec<Result<f32, char>> {
    let mut out = Vec::new();
    let mut word = String::new();
    let mut flush = |word: &mut String, out: &mut Vec<Result<f32, char>>| {
        if !word.is_empty() {
            out.push(Ok(word.parse().unwrap_or(0.0)));
            word.clear();
        }
    };
    for c in d.chars() {
        match c {
            '0'..='9' => word.push(c),
            '-' | '.' => {
                if c == '-' || word.contains('.') {
                    flush(&mut word, &mut out);
                }
                word.push(c);
            }
            _ => {
                flush(&mut word, &mut out);
                if c.is_ascii_alphabetic() {
                    out.push(Err(c));
                }
            }
        }
    }
    flush(&mut word, &mut out);
    out
}

/// A path in the letters of SVG (`M L H V Q T Z`, large or small),
/// moved to `(x, y)` and made `k` times as large. With `flip` its left is
/// its right.
pub fn path(d: &str, x: f32, y: f32, k: f32, flip: bool) -> PathOps {
    let wide = if flip { -k } else { k };
    path_to(d, |a, b| Vec2::new(x + a * wide, y + b * k))
}

/// The same, each point laid where `lay` says.
pub fn path_to(d: &str, lay: impl Fn(f32, f32) -> Vec2) -> PathOps {
    let words = tokens(d);
    let mut out = PathOps::new();
    let (mut at, mut start, mut bend) = ((0.0, 0.0), (0.0, 0.0), (0.0, 0.0));
    let mut letter = 'M';
    let mut i = 0;
    let to = |p: (f32, f32)| lay(p.0, p.1);
    while i < words.len() {
        if let Err(c) = words[i] {
            letter = c;
            i += 1;
            if c.eq_ignore_ascii_case(&'z') {
                out.close();
                at = start;
                bend = at;
                continue;
            }
        }
        let mut next = || {
            let n = words.get(i).and_then(|w| w.as_ref().ok()).copied();
            i += 1;
            n.unwrap_or(0.0)
        };
        let from = if letter.is_ascii_lowercase() { at } else { (0.0, 0.0) };
        match letter.to_ascii_uppercase() {
            'M' => {
                at = (from.0 + next(), from.1 + next());
                start = at;
                out.move_to(to(at));
                letter = if letter == 'm' { 'l' } else { 'L' };
                bend = at;
            }
            'H' => {
                at.0 = from.0 + next();
                out.line_to(to(at));
                bend = at;
            }
            'V' => {
                at.1 = from.1 + next();
                out.line_to(to(at));
                bend = at;
            }
            'Q' => {
                bend = (from.0 + next(), from.1 + next());
                at = (from.0 + next(), from.1 + next());
                out.quad_to(to(bend), to(at));
            }
            'T' => {
                bend = (2.0 * at.0 - bend.0, 2.0 * at.1 - bend.1);
                at = (from.0 + next(), from.1 + next());
                out.quad_to(to(bend), to(at));
            }
            _ => {
                at = (from.0 + next(), from.1 + next());
                out.line_to(to(at));
                bend = at;
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::painter::PathOp;

    #[test]
    fn a_path_is_read_moved_and_scaled() {
        let p = path("M1,2l3-1H0v.5.5z", 10.0, 20.0, 2.0, false);
        assert_eq!(
            p.ops,
            vec![
                PathOp::MoveTo(Vec2::new(12.0, 24.0)),
                PathOp::LineTo(Vec2::new(18.0, 22.0)),
                PathOp::LineTo(Vec2::new(10.0, 22.0)),
                PathOp::LineTo(Vec2::new(10.0, 23.0)),
                PathOp::LineTo(Vec2::new(10.0, 24.0)),
                PathOp::Close,
            ]
        );
    }

    #[test]
    fn a_smooth_curve_goes_on_from_the_last_bend() {
        let p = path("M0,0q2,-2 4,0t4,0", 0.0, 0.0, 1.0, false);
        assert_eq!(
            p.ops[2],
            PathOp::QuadTo(Vec2::new(6.0, 2.0), Vec2::new(8.0, 0.0))
        );
    }

    #[test]
    fn every_mark_is_well_formed_and_keeps_to_its_size() {
        for (name, parts) in MARKS {
            for (_, d) in *parts {
                assert!(
                    d.chars().all(|c| "MmLlHhVvQqTtZz0123456789.,- "
                        .contains(c)),
                    "{name}: {d}"
                );
                let p = path(d, 0.0, 0.0, 1.0, false);
                assert!(matches!(p.ops[0], PathOp::MoveTo(_)), "{name}");
                for op in &p.ops {
                    let at = match op {
                        PathOp::MoveTo(p) | PathOp::LineTo(p) => p,
                        PathOp::QuadTo(_, p) => p,
                        _ => continue,
                    };
                    assert!(at.x.abs() <= 14.0, "{name}: {at:?}");
                    assert!(at.y <= 9.5 && at.y >= -17.5, "{name}: {at:?}");
                }
            }
        }
    }

    #[test]
    fn no_mark_is_there_twice() {
        for (i, (name, _)) in MARKS.iter().enumerate() {
            assert!(MARKS[..i].iter().all(|(n, _)| n != name), "{name}");
        }
    }
}
