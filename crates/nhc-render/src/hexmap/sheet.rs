//! The sheet: what a hex map shows, one thing to the line.
//!
//! ```text
//! hexmap world
//! size 36
//! view 900 700 72 72
//! seed 42
//! hex 0 0 forest cave none
//! way river 0 0 3 - 0,2 0,1 4>5
//! ```
//!
//! `view` is the width and height of the picture and where the centre
//! of hex 0,0 is on it. A `hex` has its axial place, its biome, its
//! feature and its small feature. A `way` crosses the hex at its place
//! from one side to another (0 = north, clockwise; `-` = it starts or
//! ends inside), through the sub-hexes that follow. `4>5` is the water
//! of a river where it comes in and where it goes out, counted in hexes. On the sheet of a
//! `flower` the hexes are the sub-hexes, and the ways cross all of it.
//!
//! `nhc/rendering/hex_sheet.py` writes them.

use std::collections::BTreeMap;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    World,
    Flower,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Hex {
    pub land: String,
    pub feature: String,
    pub minor: String,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Way {
    pub river: bool,
    pub at: (i32, i32),
    pub entry: Option<usize>,
    pub exit: Option<usize>,
    pub through: Vec<(i32, i32)>,
    pub water: (f32, f32),
}

#[derive(Clone, Debug, PartialEq)]
pub struct Sheet {
    pub kind: Kind,
    pub size: f32,
    pub width: f32,
    pub height: f32,
    pub origin: (f32, f32),
    pub seed: u64,
    pub hexes: BTreeMap<(i32, i32), Hex>,
    pub ways: Vec<Way>,
}

fn number<T: std::str::FromStr>(word: Option<&&str>) -> Result<T, String> {
    let word = word.ok_or("a number is missing")?;
    word.parse().map_err(|_| format!("{word:?} is not a number"))
}

fn side(word: Option<&&str>) -> Result<Option<usize>, String> {
    if word == Some(&"-") {
        return Ok(None);
    }
    match number::<usize>(word)? {
        n if n < 6 => Ok(Some(n)),
        n => Err(format!("a hex has no side {n}")),
    }
}

fn place(word: &str) -> Result<(i32, i32), String> {
    let (q, r) = word
        .split_once(',')
        .ok_or_else(|| format!("{word:?} is not a place"))?;
    Ok((number(Some(&q))?, number(Some(&r))?))
}

impl Sheet {
    pub fn parse(text: &str) -> Result<Sheet, String> {
        let mut sheet = Sheet {
            kind: Kind::World,
            size: 0.0,
            width: 0.0,
            height: 0.0,
            origin: (0.0, 0.0),
            seed: 0,
            hexes: BTreeMap::new(),
            ways: Vec::new(),
        };
        for (n, line) in text.lines().enumerate() {
            let words: Vec<&str> = line.split_whitespace().collect();
            if words.is_empty() {
                continue;
            }
            sheet
                .line(&words)
                .map_err(|e| format!("hex sheet, line {}: {e}", n + 1))?;
        }
        let whole = [sheet.size, sheet.width, sheet.height]
            .iter()
            .all(|v| v.is_finite() && *v > 0.0);
        if !whole {
            return Err("hex sheet: it needs a size and a view".into());
        }
        Ok(sheet)
    }

    fn line(&mut self, words: &[&str]) -> Result<(), String> {
        match words[0] {
            "hexmap" => {
                self.kind = match words.get(1) {
                    Some(&"world") => Kind::World,
                    Some(&"flower") => Kind::Flower,
                    other => return Err(format!("no map is {other:?}")),
                }
            }
            "size" => self.size = number(words.get(1))?,
            "seed" => self.seed = number(words.get(1))?,
            "view" => {
                self.width = number(words.get(1))?;
                self.height = number(words.get(2))?;
                self.origin = (number(words.get(3))?, number(words.get(4))?);
            }
            "hex" => {
                let at = (number(words.get(1))?, number(words.get(2))?);
                let word = |n: usize| words.get(n).unwrap_or(&"none").to_string();
                let land = word(3);
                self.hexes.insert(
                    at,
                    Hex { land, feature: word(4), minor: word(5) },
                );
            }
            "way" => {
                let river = match words.get(1) {
                    Some(&"river") => true,
                    Some(&"road") => false,
                    other => return Err(format!("no way is {other:?}")),
                };
                let (water, through): (Vec<&str>, Vec<&str>) = words
                    .iter()
                    .skip(6)
                    .partition(|w| w.contains('>'));
                let water = match water.first().and_then(|w| w.split_once('>')) {
                    Some((a, b)) => (number(Some(&a))?, number(Some(&b))?),
                    None => (3.0, 3.0),
                };
                self.ways.push(Way {
                    river,
                    at: (number(words.get(2))?, number(words.get(3))?),
                    entry: side(words.get(4))?,
                    exit: side(words.get(5))?,
                    water,
                    through: through
                        .iter()
                        .map(|w| place(w))
                        .collect::<Result<_, _>>()?,
                });
            }
            other => return Err(format!("{other:?} is not known")),
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_sheet_is_read() {
        let s = Sheet::parse(
            "hexmap flower\nsize 92\nview 600 500 300 250\nseed 7\n\
             hex 0 -1 forest cave none\nhex 0 0 marsh none well\n\
             way river 0 0 3 - 0,2 0,1 4>5\n",
        )
        .unwrap();
        assert_eq!(s.kind, Kind::Flower);
        assert_eq!(s.origin, (300.0, 250.0));
        assert_eq!(s.hexes[&(0, -1)].feature, "cave");
        assert_eq!(s.hexes[&(0, 0)].minor, "well");
        assert_eq!(s.ways[0].entry, Some(3));
        assert_eq!(s.ways[0].exit, None);
        assert_eq!(s.ways[0].through, vec![(0, 2), (0, 1)]);
        assert_eq!(s.ways[0].water, (4.0, 5.0));
    }

    #[test]
    fn what_is_wrong_is_told_with_its_line() {
        for (text, line) in [
            ("size 36\nhex a 0 forest", "line 2"),
            ("hexmap moon", "line 1"),
            ("size 36\n\nway river 0 0 6 -", "line 3"),
            ("way path 0 0 1 2", "line 1"),
            ("way road 0 0 1 2 x", "line 1"),
            ("way river 0 0 1 2 4>x", "line 1"),
            ("whatever", "line 1"),
        ] {
            let e = Sheet::parse(text).unwrap_err();
            assert!(e.contains(line), "{text:?}: {e}");
        }
    }

    #[test]
    fn a_sheet_needs_a_size_and_a_view() {
        assert!(Sheet::parse("size 36").is_err());
        assert!(Sheet::parse("size NaN\nview 9 9 0 0").is_err());
        assert!(Sheet::parse("size 36\nview 9 9 0 0").is_ok());
    }
}
