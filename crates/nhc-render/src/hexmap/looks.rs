//! The ways in which the signs of the lands are drawn: no two hills are
//! the same hill. Each is a few paths about its foot, in the letters of
//! `marks::path`, in the units of the signs (a tree is some ten high).
//!
//! The light falls from the west: shade goes on the right.

use super::land::Sign;
use Part::*;

/// A path of a look, and what is done with it.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Part {
    /// Filled with the tint of the land, within a line of ink.
    Body(&'static str),
    /// Pale as snow or as stone, within a line of ink.
    Pale(&'static str),
    /// Pale, with no line.
    Snow(&'static str),
    /// The side that the sun does not reach.
    Shade(&'static str),
    /// Filled with ink.
    Dark(&'static str),
    Ink(&'static str),
    /// A thin faint line.
    Fine(&'static str),
}

pub type Look = &'static [Part];

const TREES: &[Look] = &[
    // A round crown in lobes.
    &[Ink("M0,0v-4"),
      Body("M-4,-3.2q-2.8,-2.2 .3,-4.6q.4,-2.8 3.7,-2.6q3.2,-.4 3.8,2.6q3,2.2 .2,4.6z")],
    &[Ink("M0,0v-4"),
      Body("M0,-3q-4.6,0 -4.6,-4q0,-4 4.6,-4q4.6,0 4.6,4q0,4 -4.6,4z"),
      Fine("M-2.2,-8q1,-1.6 3,-1.4M.6,-5q1.8,0 2.2,-1.6")],
    // An old oak, wider than it is high.
    &[Ink("M0,0v-3l-2.4,-2.6M0,-2.8l2.4,-2.6"),
      Body("M-6.2,-4.4q-2.2,-2.2 .5,-3.8q.6,-2.8 3.7,-2q2,-2 4.4,-.2q3,-.4 3.4,2.2q2.6,1.4 .6,3.8q-3,1 -6,.2q-3.4,.8 -6.6,-.2z"),
      Fine("M-3,-7.6q1.2,-1.2 2.6,-.6M1.6,-6.6q1.6,-1 2.8,0")],
    // A poplar.
    &[Ink("M0,0v-3"),
      Body("M0,-2q-3,-.8 -2.6,-5q.6,-5 2.6,-7q2,2 2.6,7q.4,4.2 -2.6,5z"),
      Fine("M.2,-4v-5")],
    // Two together.
    &[Ink("M2.8,-1v-3"),
      Body("M2.8,-3.4q-3.4,0 -3.4,-3.4q0,-3.4 3.4,-3.4q3.4,0 3.4,3.4q0,3.4 -3.4,3.4z"),
      Ink("M-2.4,0v-3"),
      Body("M-2.4,-2.4q-3.2,0 -3.2,-3q0,-3 3.2,-3q3.2,0 3.2,3q0,3 -3.2,3z")],
    // A young one.
    &[Ink("M0,0v-3"),
      Body("M0,-2.4q-2.6,0 -2.6,-2.4q0,-3 2.6,-3.4q2.6,.4 2.6,3.4q0,2.4 -2.6,2.4z")],
];

const FIRS: &[Look] = &[
    &[Ink("M0,0v-2.4"),
      Body("M-4,-2.2l2.4,-3.6h-1.2l2.8,-5.2l2.8,5.2h-1.2l2.4,3.6z")],
    &[Ink("M0,0v-2"),
      Body("M-4.6,-2l2.6,-3h-1.4l2.2,-3.4h-1.1l2.3,-4.2l2.3,4.2h-1.1l2.2,3.4h-1.4l2.6,3z"),
      Shade("M0,-12.6l2.3,4.2h-1.1l2.2,3.4h-1.4l2.6,3h-4.6z")],
    &[Ink("M0,0v-2"), Body("M-2.5,-1.8l2.5,-10.4l2.5,10.4z"),
      Fine("M-.8,-6l1.8,-.8M-1.2,-3.8l2.6,-1")],
    // All in ink, its branches hanging.
    &[Ink("M0,0v-11.6M0,-9.8l-1.6,1.5M0,-9.8l1.6,1.5M0,-7.2l-2.8,2M0,-7.2l2.8,2\
           M0,-4.4l-3.6,2.2M0,-4.4l3.6,2.2")],
    // A pine of the heights, in tufts.
    &[Ink("M0,0q-1,-5 .6,-10M-.4,-4.4l-3,-1.6M-.2,-6l3.4,-1.4"),
      Body("M-6.2,-5.4l1.4,-2l2.8,.2l1.2,1.8z"), Body("M1.2,-7l1.2,-2.2l2.6,.2l1.2,2z"),
      Body("M-2.6,-9.6l1.6,-3l3,-.2l1.8,3.2z")],
];

const DEAD_TREES: &[Look] = &[
    &[Ink("M0,0l.5,-9.5M.2,-4.5l-3.4,-4M.2,-3.4l3.2,-3.6")],
    &[Ink("M0,0v-4l-3.4,-5l.4,-2M0,-4l3,-5.6l-1,-2M-2,-6.9l-2.8,-.7M1.8,-7.4l3,-.8")],
    // Snapped by the wind.
    &[Body("M-1.3,0l.5,-8.2l.7,1.6l.6,-2.6l.8,9.2z"),
      Ink("M.8,-3.6l3.6,-2.4M3,-5l.6,-2.6M-.8,-5l-2.6,-1.4")],
    &[Ink("M0,0q.6,-5 3.6,-8.4l-.4,-2.6M1,-3.8q3.4,-.6 4.6,1M2,-6.2q-2.8,-1.2 -4,-3.8")],
    &[Ink("M0,0q-1.6,-3 0,-5.4q1.6,-2.2 -.4,-5.2M-.4,-4.4l-3.4,-1.8l-.8,-2.2\
           M.6,-6.4l3.4,-.8l1,-2.2M.2,-8.4l-2.4,-1.8")],
    // A stump, and what fell off it.
    &[Body("M-5,0q.8,-1 1,-3.4l1.2,.6l1,-1l.2,3.8z"),
      Ink("M0,.4l8,-2M3,-.4l1,-2.6M5.4,-1l2,1.4")],
];

const PEAKS: &[Look] = &[
    &[Body("M-10,0l7,-12l3,-5l4.5,8.5l5.5,8.5"),
      Shade("M0,-17l4.5,8.5l5.5,8.5h-7.5l-1.3,-6.8z"),
      Fine("M1.2,-15l-2.6,6.4M3.2,-11.6l-2.2,5M5.6,-7.6l-2,4M7.6,-4l-1.4,3")],
    // Two horns.
    &[Body("M-12,0l6,-12l3.4,5l5,-11.5l9.6,18.5"),
      Shade("M2.4,-18.5l9.6,18.5h-7.6l-2.6,-8zM-6,-12l3.4,5l-1.2,3z"),
      Fine("M3.8,-15.4l-2,5M6,-11.2l-2,4.6M8.4,-6.8l-1.8,4M-5,-10.4l-1.6,3.6")],
    // Snow on its top.
    &[Body("M-11.5,0l8.5,-13l2.4,-4l2.6,3l9.5,14"),
      Shade("M-.6,-17l2.6,3l9.5,14h-8l-2.6,-8z"),
      Snow("M-5.2,-9.6l2.2,-3.4l2.4,-4l2.6,3l2.8,4.2l-2.4,-.8l-1.8,2.4l-1.8,-2.6l-1.8,2z"),
      Ink("M-5.2,-9.6l2.2,.8l1.8,-2l1.8,2.6l1.8,-2.4l2.4,.8")],
    // Old and worn.
    &[Body("M-12,0q3,-9 8.4,-11.4q4.6,-2.4 8,2.4q4.4,5 7.6,9"),
      Shade("M1.4,-11.8q2,.8 3,2.8q4.4,5 7.6,9h-7q-1,-7 -3.6,-11.8z"),
      Fine("M-6.6,-7.6l-1.6,4M-3.4,-9.6l-1,4M4.6,-7.4l.4,4M7.4,-4l.4,2.6")],
    // A needle among crags.
    &[Body("M-8,0l2.2,-8.6l1.6,1.8l3.4,-14l2.6,9l1.6,-2.4l4.6,14.2"),
      Shade("M-.8,-20.8l2.6,9l1.6,-2.4l4.6,14.2h-5.4l-2.6,-9z"),
      Fine("M-5,-5l-.6,3M-1.4,-13l-1.2,5M3.4,-10.4l-.4,4M5.4,-5.6l-.4,3")],
    // A long ridge.
    &[Body("M-14,0l5,-8l2.6,1.6l4.4,-6.4l3.4,3l2.6,-2.4l10,12.2"),
      Shade("M-2,-12.8l3.4,3l2.6,-2.4l10,12.2h-9l-3.4,-6z"),
      Fine("M-7.6,-5.4l-2,3.4M-1.4,-10l-1.8,4M5.4,-9l-1,3.6M8.4,-5.4l-1,3")],
];

const ICE_PEAKS: &[Look] = &[
    &[Body("M-7.5,0l5.2,-8.6l2.3,-3.6l3.2,6.2l4.3,6"),
      Shade("M0,-12.2l3.2,6.2l4.3,6h-5.6l-1.2,-5z"),
      Fine("M1,-10l-1.8,4M3,-6.6l-1.4,3.4")],
    // Shards standing out of the ice.
    &[Body("M-6.5,0l1.6,-6.6l2.2,2.4l2.6,-9l2.4,5.6l1.6,-2l2.6,9.6z"),
      Shade("M-.1,-13.2l2.4,5.6l1.6,-2l2.6,9.6h-4.6z"),
      Fine("M-4.6,-3.6l-.4,2.4M-.4,-8.6l-.6,6")],
    &[Body("M-9.5,0l4,-6.4l2.2,1.6l3.6,-6l9,10.8"),
      Shade("M.3,-10.8l9,10.8h-6.6l-1.6,-4.6z"),
      Fine("M1.4,-8.2l-1.4,3.4M4,-5l-1,2.8M-5,-4.6l-1.2,2.4")],
    // Two shards that lean on each other.
    &[Body("M-6.4,0l5.4,-11.6l1.6,2l-.6,9.6z"), Body("M-1,0l4.6,-7.4l3.6,7.4z"),
      Shade("M-1,-11.6l1.6,2l-.6,9.6h-2.4zM3.6,-7.4l3.6,7.4h-3.4z"), Fine("M-2.4,-7.4l-2,4.6")],
];

const HILLS: &[Look] = &[
    &[Body("M-9,0q9,-13.5 18,0"), Fine("M3.2,-5.6l2.2,3.2M5.4,-3.8l1.4,2.2")],
    // One behind the other.
    &[Body("M-2,-.6q7,-11.4 14,0"), Body("M-11.5,0q7.6,-12.6 15,0"),
      Fine("M7.6,-4.6l1.6,2.4M-1.6,-4.6l1.8,2.8")],
    // Long and low, steeper to the west.
    &[Body("M-12.5,0q4,-8.6 10,-7.6q8,1 14.5,7.6"),
      Fine("M1.6,-5.4l2.4,2.6M4.6,-4l2,2M-9,-2.6l1.4,-2")],
    // High, with lines down its side.
    &[Body("M-8,0q2.6,-10.4 8,-10.4q5.4,0 8,10.4"),
      Shade("M1.4,-10.2q4.4,1 6.6,10.2h-4.6q.4,-6 -2,-10.2z"),
      Fine("M3,-8l1.4,4M5,-5.4l1,3.4")],
    // A tree on its top.
    &[Body("M-9.5,0q9.5,-12 19,0"), Ink("M-.4,-5.8v-3"),
      Body("M-3,-7.8q-1.8,-1.6 .2,-2.8q.2,-1.8 2.4,-1.6q2.2,-.2 2.4,1.6q2,1.2 .2,2.8z"),
      Fine("M4,-4l2,2.6")],
    // In ledges.
    &[Body("M-10,0q4,-7.4 9,-7.4q6,.4 11,7.4"),
      Fine("M-7.6,-2q3,-1.6 6,-1q3.4,.6 6,-.4M-4,-5q2.4,-1 4.4,-.4q2,.4 3.4,0M3.6,-1.4q2,.4 4,-.2")],
];

const DUNES: &[Look] = &[
    &[Body("M-10,0q8,-3 12,-5.5q1,3.5 8,5.5"), Shade("M2,-5.5q1,3.5 8,5.5h-8q-2,-2.6 0,-5.5z")],
    // A crescent, its horns down the wind.
    &[Body("M-10.5,0q4.5,-7.4 11.5,-7.4q6.4,.4 9.5,7.4q-4,-3.4 -8.4,-3.4q-6,.2 -12.6,3.4z"),
      Shade("M1,-7.4q6.4,.4 9.5,7.4q-4,-3.4 -8.4,-3.4q1.2,-2 -1.1,-4z")],
    // A long ridge that rises and falls.
    &[Body("M-14,0q5,-5.4 10,-3.6q5,-4.4 9.6,-1.6q3.4,3.4 8.4,5.2"),
      Fine("M-3.6,-3.2q1.6,1.8 .8,3M6,-4.8q1.6,2.4 .6,4.2")],
    &[Body("M-1,-1.8q6,-2.4 9,-4.4q1,2.8 6,4.4"), Body("M-12,0q7,-2.6 10.6,-5q1,3 7.4,5")],
    // High, with the edge winding down it.
    &[Body("M-10,0q6,-3.4 10,-9q4,5.6 10,9"),
      Shade("M0,-9q4,5.6 10,9h-9q2.6,-1.6 .4,-3.8q-2.4,-2.2 -1.4,-5.2z"),
      Fine("M0,-9q-1,3 1.4,5.2q2.2,2.2 -.4,3.8")],
];

const DRIFTS: &[Look] = &[
    &[Snow("M-9,0q7,-8 18,0z"), Fine("M-9,0q7,-8 18,0")],
    &[Snow("M-1,-.8q5,-5.6 11,0z"), Fine("M-1,-.8q5,-5.6 11,0"),
      Snow("M-10,0q5.6,-7 13,0z"), Fine("M-10,0q5.6,-7 13,0")],
    // Heaped up by the wind, with a lip.
    &[Snow("M-9,0q6,-1.4 10,-5.4q3.4,.4 2.4,2.6q2.6,1 5.6,2.8z"),
      Fine("M-9,0q6,-1.4 10,-5.4q3.4,.4 2.4,2.6q2.6,1 5.6,2.8")],
    &[Fine("M-10,0q5,-3 9,-1.4q4,1.6 9,-.8M-5,-3q4,-2 9,-.4")],
];

const SCRUB: &[Look] = &[
    // Thorns.
    &[Ink("M0,0l-3.8,-3.2M0,0l-2,-5M0,0l.3,-6M0,0l2.5,-4.8M0,0l4,-2.8M-1.3,-3.2l-1.6,-.6\
           M1.5,-2.9l.2,-2")],
    // A bush in leaf.
    &[Body("M-4.2,0q-1.8,-1.4 -.2,-3q0,-2.2 2.4,-2q1.2,-1.8 3.2,-.4q2.4,-.2 2.6,2q1.8,1.6 .4,3.4z"),
      Fine("M-2.2,-2.2l.8,1M.4,-3.4l.8,1.2M2.4,-1.8l.6,.8")],
    // A tree like an open sunshade.
    &[Ink("M0,0q.5,-3 -.4,-6M.1,-3l2.8,-3"),
      Body("M-6.6,-5.8q1.6,-3.2 6.6,-3.4q5.2,.2 6.8,3.2q-3.4,1 -6.8,.4q-3.4,.8 -6.6,-.2z")],
    // Stones.
    &[Pale("M-5,0l1,-3.2l2.8,-1l2.2,4.2z"), Pale("M.4,0l1.4,-2.4l2.4,.4l1,2z"),
      Fine("M-1.2,-4.2l-.6,2.4")],
    // Dry grass.
    &[Ink("M-.6,0q-.4,-3 -3.6,-4.4M-.2,0q0,-3.4 -1.4,-6M.2,0q.2,-3.6 1.6,-6M.6,0q.6,-2.8 3.8,-4")],
];

const CACTI: &[Look] = &[
    &[Body("M-1.2,0v-8q1.2,-1.8 2.4,0v8z"),
      Ink("M-1.2,-3h-2.2v-2.8M1.2,-4.2h2.2v-2.8"), Fine("M0,-1v-6")],
    // Round, and in ribs.
    &[Body("M-2.4,0q-1.6,-2 -.4,-4q1.2,-1.6 2.8,-1.6q1.6,0 2.8,1.6q1.2,2 -.4,4z"),
      Fine("M-.8,-.4q-.8,-2.4 .2,-4.6M1,-.4q.8,-2.4 -.2,-4.6")],
    // A prickly pear.
    &[Body("M0,0q-1.8,-1.2 -1.4,-3q1.4,-1.6 2.8,0q.4,1.8 -1.4,3z"),
      Body("M-1,-3.4q-2.6,-.2 -2.8,-2.2q.6,-1.8 2.4,-1.4q1.4,1.4 .4,3.6z"),
      Body("M1.2,-3.4q-.6,-2.4 .8,-3.6q2,-.4 2.4,1.4q-.6,2.2 -3.2,2.2z")],
];

const MESAS: &[Look] = &[
    &[Body("M-12,0l3.4,-3.6l1,-5.8h12.6l1.4,5.4l4.6,4"),
      Shade("M5,-9.4l1.4,5.4l4.6,4h-7l-1.4,-9.4z"),
      Fine("M-7.8,-7h9.6M-4.8,-9.2l-.6,4.4M-1.6,-9.2v5M1.4,-6.4l.2,3")],
    // What is left of one, and its last neighbour.
    &[Body("M-6.6,0l2.4,-3.4l.4,-9h4.8l.8,9l2.6,3.4"),
      Shade("M1,-12.4l.8,9l2.6,3.4h-4.2l-.6,-12.4z"),
      Body("M5.4,0l1.4,-2.2l.2,-4.6h2.6l.4,4.6l1.8,2.2"),
      Fine("M-3.6,-9.6h3.4M-3.8,-6.4h3.6")],
    &[Body("M-14,0l3,-3l.4,-3.4h7.6l1,-3h8.6l1.4,6.4l4,3"),
      Shade("M6.6,-9.4l1.4,6.4l4,3h-7l-1,-9.4z"),
      Fine("M-10,-4.4h7M-2,-6.6h5.4M-7,-6.2v3M.6,-9v5")],
];

const REEDS: &[Look] = &[
    &[Ink("M-5,0h10M-2,0l-2,-5.6M0,0l.3,-7.2M2,0l2,-5.6")],
    // With their heads on.
    &[Ink("M-4,0h8M-2,0q0,-4 -1.2,-6M.2,0v-8M2,0q.2,-3.4 1.6,-5.4"),
      Dark("M-3.8,-6l.3,-2.4h.9l.3,2.4zM-.4,-7.8l.2,-2.8h.8l.2,2.8zM3,-5.2l.3,-2.4h.9l.2,2.4z")],
    &[Ink("M-2.4,0q-.4,-3.6 -3.4,-5M-1,0q0,-4 -1,-7M.4,0q.4,-4 2,-6.6M1.6,0q1,-3 4,-3.8M-5,.8h4M1,1h4.6")],
];

const TUFTS: &[Look] = &[
    &[Fine("M-2,0l-1,-3M0,0v-3.8M2,0l1,-3")],
    &[Fine("M-1,0q-.4,-2 -2,-2.8M-.4,0l-.2,-3.6M.4,0q.2,-2.4 1.6,-3.4")],
    &[Fine("M-2.6,0l-.6,-2.4M-1.4,0l.2,-3.2M1.4,-.8l-.2,-2.8M2.6,-.8l.8,-2.2")],
];

/// Barrows: whole, open, grown over and fallen in.
const MOUNDS: &[Look] = &[
    &[Body("M-6.6,0q6.6,-10 13.2,0z"), Shade("M1.6,-4.9q2.8,1 5,4.9h-3.6q0,-3 -1.4,-4.9z"),
      Pale("M-1,-4.6l.3,-4.6l1.2,-.6l.6,5.2z")],
    &[Body("M-6.6,0q6.6,-10 13.2,0z"), Dark("M-1.5,0v-2.6h3v2.6z"),
      Pale("M-2.4,-2.4v-1.2h4.8v1.2z"), Pale("M-.8,-4.8l.2,-4l1.2,-.4l.4,4.4z")],
    &[Body("M-6.6,0q6.6,-9 13.2,0z"),
      Fine("M-3.4,-1.6l-.4,-1.4M-2.6,-1.6l.3,-1.5M1.8,-2.2l-.3,-1.4M2.6,-2l.4,-1.4M-.4,-3.6v-1.4")],
    &[Body("M-6.8,0q1.6,-4 4.4,-4.6l1.2,2h2l1.2,-2q3.2,.6 4.8,4.6z"),
      Dark("M-1.2,-2.6h2l-.6,1.2h-.8z"), Pale("M3,.6l3.6,-.8l.4,1l-3.6,.8z")],
];

/// The looks of a sign; none for what is drawn by the dice alone.
pub fn of(sign: Sign) -> &'static [Look] {
    match sign {
        Sign::Tree => TREES,
        Sign::Fir => FIRS,
        Sign::DeadTree => DEAD_TREES,
        Sign::Mountain => PEAKS,
        Sign::IcePeak => ICE_PEAKS,
        Sign::Hill => HILLS,
        Sign::Dune => DUNES,
        Sign::Drift => DRIFTS,
        Sign::Scrub => SCRUB,
        Sign::Cactus => CACTI,
        Sign::Mesa => MESAS,
        Sign::Reeds => REEDS,
        Sign::Tuft => TUFTS,
        Sign::Mound => MOUNDS,
        Sign::Pool | Sign::Ripple | Sign::Wave | Sign::Dots | Sign::Crack => &[],
    }
}

#[cfg(test)]
mod tests {
    use super::super::marks::path;
    use super::*;
    use crate::painter::PathOp;

    const DRAWN: &[Sign] = &[
        Sign::Tree, Sign::Fir, Sign::DeadTree, Sign::Mountain, Sign::IcePeak,
        Sign::Hill, Sign::Dune, Sign::Drift, Sign::Scrub, Sign::Cactus, Sign::Mesa,
        Sign::Reeds, Sign::Tuft, Sign::Mound,
    ];

    #[test]
    fn every_sign_has_several_looks() {
        for sign in DRAWN {
            let looks = of(*sign);
            assert!(looks.len() >= 3, "{sign:?}");
            for (i, a) in looks.iter().enumerate() {
                assert!(looks[..i].iter().all(|b| a != b), "{sign:?} {i}");
            }
        }
    }

    #[test]
    fn a_look_stands_on_its_foot_and_keeps_to_its_size() {
        for sign in DRAWN {
            for (n, look) in of(*sign).iter().enumerate() {
                let mut foot = f32::MIN;
                for part in *look {
                    let (Body(d) | Pale(d) | Snow(d) | Shade(d) | Dark(d) | Ink(d) | Fine(d)) =
                        *part;
                    let known = "MmLlHhVvQqZz0123456789.,- ";
                    assert!(d.chars().all(|c| known.contains(c)), "{sign:?} {n}: {d}");
                    let p = path(d, 0.0, 0.0, 1.0, false);
                    assert!(matches!(p.ops[0], PathOp::MoveTo(_)));
                    for op in &p.ops {
                        let (PathOp::MoveTo(at) | PathOp::LineTo(at) | PathOp::QuadTo(_, at)) =
                            op
                        else {
                            continue;
                        };
                        assert!(at.x.abs() <= 14.5, "{sign:?} {n}: {at:?}");
                        assert!((-21.0..=2.0).contains(&at.y), "{sign:?} {n}: {at:?}");
                        foot = foot.max(at.y);
                    }
                }
                assert!(foot >= -0.9, "{sign:?} {n} floats at {foot}");
            }
        }
    }
}
