//! The marks of the places: small pictures in ink and a little colour,
//! about a point, some twenty-four units wide.

use crate::painter::{Color, PathOps, Vec2};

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
/// moved to `(x, y)` and made `k` times as large.
pub fn path(d: &str, x: f32, y: f32, k: f32) -> PathOps {
    let words = tokens(d);
    let mut out = PathOps::new();
    let (mut at, mut start, mut bend) = ((0.0, 0.0), (0.0, 0.0), (0.0, 0.0));
    let mut letter = 'M';
    let mut i = 0;
    let to = |p: (f32, f32)| Vec2::new(x + p.0 * k, y + p.1 * k);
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
        let p = path("M1,2l3-1H0v.5.5z", 10.0, 20.0, 2.0);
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
        let p = path("M0,0q2,-2 4,0t4,0", 0.0, 0.0, 1.0);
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
                let p = path(d, 0.0, 0.0, 1.0);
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
