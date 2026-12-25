use super::*;
use tiny_skia::Pixmap;

const HEAD: &str = "hexmap world\nsize 40\nview 300 300 150 150\nseed 3\n";

fn sheet(more: &str) -> Sheet {
    Sheet::parse(&format!("{HEAD}{more}")).unwrap()
}

fn picture(more: &str) -> Pixmap {
    let png = hexmap_to_png(&format!("{HEAD}{more}"), 1.0, "land").unwrap();
    Pixmap::decode_png(&png).unwrap()
}

/// How many pixels two pictures do not share, within `r` of a point.
fn apart(a: &Pixmap, b: &Pixmap, x: i32, y: i32, r: i32) -> usize {
    let mut n = 0;
    for py in y - r..y + r {
        for px in x - r..x + r {
            if a.pixel(px as u32, py as u32) != b.pixel(px as u32, py as u32) {
                n += 1;
            }
        }
    }
    n
}

#[test]
fn neighbours_share_the_side_between_them() {
    let s = sheet("");
    let map = Map::new(&s);
    for (side, (q, r)) in SIDES.iter().enumerate() {
        let mut other = map.side((2 + q, -1 + r), (side + 3) % 6);
        other.reverse();
        assert_eq!(map.side((2, -1), side), other, "side {side}");
    }
}

#[test]
fn the_sides_of_a_hex_make_a_ring() {
    let s = sheet("");
    let map = Map::new(&s);
    for side in 0..6 {
        let line = map.side((1, 1), side);
        let next = map.side((1, 1), (side + 1) % 6);
        assert_eq!(line.last(), next.first(), "side {side}");
        let c = map.centre((1, 1));
        assert!(line.iter().all(|p| (24.0..50.0).contains(&far(*p, c))));
    }
}

#[test]
fn a_river_runs_on_from_hex_to_hex() {
    let s = sheet(
        "hex 0 0 forest\nhex 0 1 forest\nhex 0 2 forest\n\
         way river 0 0 - 3\nway river 0 2 0 -\nway river 0 1 0 3\n",
    );
    let rivers = Map::new(&s).ways(true);
    assert_eq!(rivers.len(), 1);
    assert!(Map::new(&s).ways(false).is_empty());
}

#[test]
fn a_river_ends_at_the_shore() {
    let s = sheet(
        "hex 0 0 forest\nhex 0 1 water\n\
         way river 0 0 - 3\nway river 0 1 0 -\n",
    );
    let map = Map::new(&s);
    let rivers = map.ways(true);
    assert_eq!(rivers.len(), 1);
    let mouth = map.crossing((0, 0), 3);
    let ends = [rivers[0][0], *rivers[0].last().unwrap()];
    assert!(ends.iter().any(|e| far(*e, mouth) < 0.1), "{ends:?} {mouth:?}");
}

#[test]
fn a_road_goes_to_the_place_it_ends_at() {
    let s = sheet(
        "hex 0 0 greenlands village\nhex 1 0 greenlands\n\
         way road 0 0 - 2 0,1 1,0\n",
    );
    let map = Map::new(&s);
    let road = &map.ways(false)[0];
    let c = map.centre((0, 0));
    assert!(far(road[0], c).min(far(*road.last().unwrap(), c)) < 0.1);
}

#[test]
fn the_way_through_a_flower_reaches_its_rim() {
    let mut s = Sheet::parse(
        "hexmap flower\nsize 40\nview 500 500 250 250\n\
         way river 0 0 0 3 0,-2 0,-1 0,0 0,1 0,2\n",
    )
    .unwrap();
    s.seed = 9;
    let river = &Map::new(&s).ways(true)[0];
    let (top, bottom) = (river[0].y.min(river.last().unwrap().y),
                         river[0].y.max(river.last().unwrap().y));
    assert!((top - (250.0 - 100.0 * ROOT3)).abs() < 12.0, "{top}");
    assert!((bottom - (250.0 + 100.0 * ROOT3)).abs() < 12.0, "{bottom}");
}

#[test]
fn a_ring_of_lines_is_joined_once() {
    let p = |x: f32, y: f32| Vec2::new(x, y);
    let ring = joined(vec![
        vec![p(0., 0.), p(1., 0.)],
        vec![p(1., 1.), p(1., 0.)],
        vec![p(1., 1.), p(0., 0.)],
        vec![p(5., 5.), p(6., 6.)],
        vec![p(7., 7.)],
    ]);
    assert_eq!(ring.len(), 2);
    assert_eq!(ring.iter().map(Vec::len).max(), Some(4));
}

#[test]
fn dashes_leave_gaps() {
    use crate::painter::PathOp::*;
    let line = [Vec2::new(0., 0.), Vec2::new(4., 0.), Vec2::new(10., 0.)];
    let path = dashes(&line, 3.0, 2.0);
    assert_eq!(
        path.ops,
        vec![
            MoveTo(Vec2::new(0., 0.)), LineTo(Vec2::new(3., 0.)),
            MoveTo(Vec2::new(5., 0.)), LineTo(Vec2::new(8., 0.)),
        ]
    );
}

#[test]
fn every_land_has_its_look() {
    let seen: Vec<Pixmap> = land::LANDS
        .iter()
        .map(|l| picture(&format!("hex 0 0 {}", l.id)))
        .collect();
    for (i, a) in seen.iter().enumerate() {
        for b in &seen[..i] {
            assert!(apart(a, b, 150, 150, 25) > 1200, "{}", land::LANDS[i].id);
        }
    }
}

#[test]
fn every_place_has_its_mark() {
    let bare = picture("hex 0 0 greenlands");
    let mut seen: Vec<(&str, Pixmap)> = Vec::new();
    for (name, _) in marks::MARKS {
        let shown = picture(&format!("hex 0 0 greenlands none {name}"));
        assert!(apart(&bare, &shown, 150, 150, 14) > 200, "{name}");
        for (other, b) in &seen {
            assert!(apart(b, &shown, 150, 150, 14) > 40, "{name} and {other}");
        }
        seen.push((name, shown));
    }
}

#[test]
fn a_barrow_lies_under_the_snow_or_the_ash_of_its_land() {
    let leaf = |id| marks::Tone::Leaf.on(by_id(id));
    assert_eq!(leaf("hills"), marks::Tone::Leaf.color());
    for id in ["icelands", "deadlands"] {
        assert_eq!(leaf(id), Some(by_id(id).tint));
    }
}

#[test]
fn a_feature_hides_a_small_one() {
    let a = picture("hex 0 0 hills tower well");
    assert_eq!(a.data(), picture("hex 0 0 hills tower none").data());
}

#[test]
fn signs_stand_clear_of_a_place() {
    // Under a mark in the wood there is only the wash.
    let s = sheet("hex 0 0 forest tower");
    let map = Map::new(&s);
    let (name, k) = map.mark((0, 0)).unwrap();
    assert_eq!(name, "tower");
    let bare = sheet("hex 0 0 forest");
    assert!(Map::new(&bare).mark((0, 0)).is_none());
    assert!(15.0 * k < s.size, "a mark leaves room for its land");
}

#[test]
fn a_seed_always_draws_the_same() {
    let text = "hex 0 0 forest cave\nhex 1 0 mountain\nhex 0 1 water\n";
    assert_eq!(picture(text).data(), picture(text).data());
    let other = format!("{HEAD}{text}").replace("seed 3", "seed 4");
    let other =
        Pixmap::decode_png(&hexmap_to_png(&other, 1.0, "land").unwrap()).unwrap();
    assert!(apart(&picture(text), &other, 150, 150, 40) > 500);
}

#[test]
fn a_place_nobody_knows_draws_the_bare_land() {
    let a = picture("hex 0 0 atlantis spaceport gizmo");
    assert!(apart(&a, &picture(""), 150, 150, 20) > 1000);
}

#[test]
fn the_fog_tells_nothing_of_the_land() {
    let fog = |more: &str| {
        hexmap_to_png(&format!("{HEAD}{more}"), 1.0, "fog").unwrap()
    };
    assert_eq!(
        fog("hex 0 0 forest cave\nhex 1 0 water\nway river 0 0 - 2"),
        fog("hex 0 0 hills\nhex 1 0 swamp none well"),
    );
}

#[test]
fn a_picture_is_as_large_as_its_scale_says() {
    let png = hexmap_to_png(&format!("{HEAD}hex 0 0 hills"), 2.0, "fog").unwrap();
    let p = Pixmap::decode_png(&png).unwrap();
    assert_eq!((p.width(), p.height()), (600, 600));
    assert!(hexmap_to_png(HEAD, 0.0, "land").is_err());
    assert!(hexmap_to_png(HEAD, 1.0, "sky").is_err());
}

#[test]
fn a_hex_shows_all_the_kinds_its_land_has() {
    use crate::painter::test_util::{MockPainter, PainterCall};
    let s = Sheet::parse(
        "hexmap flower\nsize 92\nview 400 400 200 200\nseed 3\n\
         hex 0 0 greenlands",
    )
    .unwrap();
    let mut p = MockPainter::default();
    Map::new(&s).signs(&mut p, &[], &[]);
    let trees = p
        .calls
        .iter()
        .filter(|c| matches!(c, PainterCall::FillPath(..)))
        .count();
    assert!((1..8).contains(&trees), "{trees}");
}

#[test]
fn a_road_crosses_a_river_by_a_bridge() {
    let s = sheet(
        "hex 0 0 greenlands\nway river 0 0 0 3\nway road 0 0 5 2\n",
    );
    let map = Map::new(&s);
    let over = map.bridges(&map.ways(true), &map.ways(false));
    assert_eq!(over.len(), 1);
    assert!(far(over[0].0, map.centre((0, 0))) < 25.0);
    assert!((over[0].1.x.hypot(over[0].1.y) - 1.0).abs() < 1e-3);
    let apart = map.bridges(&map.ways(true), &[]);
    assert!(apart.is_empty());
}

#[test]
fn the_dashes_of_a_road_stop_before_a_bridge() {
    let s = sheet(
        "hex 0 0 greenlands\nway river 0 0 0 3\nway road 0 0 5 2\n",
    );
    let map = Map::new(&s);
    let roads = map.ways(false);
    let over = map.bridges(&map.ways(true), &roads);
    let parts = map.off_bridges(&roads[0], &over);
    assert_eq!(parts.len(), 2);
    for p in &parts {
        // Each begins at the bridge.
        assert!(far(p[0], over[0].0) < far(*p.last().unwrap(), over[0].0));
        assert!(p.iter().all(|q| far(*q, over[0].0) > 6.0 * map.ways_scale()));
    }
    assert_eq!(map.off_bridges(&roads[0], &[]).len(), 1);
}

#[test]
fn fields_lie_about_where_people_live() {
    let fields = |what: &str| {
        let s = sheet(&format!("hex 0 0 {what}"));
        let map = Map::new(&s);
        let found = map.fields((0, 0), &[]);
        for f in &found {
            assert!(far(f.at, map.centre((0, 0))) < s.size * 0.9);
        }
        found.len()
    };
    assert!(fields("greenlands village") >= 2);
    assert!(fields("greenlands none farm") >= 1);
    assert_eq!(fields("greenlands cave"), 0);
    assert_eq!(fields("greenlands"), 0);
    assert_eq!(fields("icelands village"), 0);
}

#[test]
fn a_mark_may_look_either_way() {
    let ways: Vec<bool> = (0..20)
        .map(|seed| {
            let mut s = sheet("hex 0 0 hills none gallows");
            s.seed = seed;
            Map::new(&s).mirrored((0, 0))
        })
        .collect();
    assert!(ways.contains(&true) && ways.contains(&false));
}

fn rivers(more: &str) -> Vec<rivers::River> {
    let s = sheet(more);
    Map::new(&s).rivers()
}

const LONG: &str = "hex 0 -1 hills\nhex 0 0 hills\nhex 0 1 hills\n\
                    way river 0 -1 - 3 0>1\nway river 0 0 0 3 1>2\n";

#[test]
fn a_river_widens_from_its_spring_on() {
    let r = &rivers(&format!("{LONG}way river 0 1 0 - 2>9"))[0];
    assert_eq!(r.line.len(), r.wide.len());
    assert!(r.line[0].y < r.line.last().unwrap().y, "it runs down");
    let (first, middle) = (r.wide[0], r.wide[r.wide.len() / 2]);
    assert!(first < middle * 0.5, "{first} {middle}");
    assert!(middle < r.wide[r.wide.len() * 9 / 10]);
}

#[test]
fn a_river_winds() {
    let r = &rivers(&format!("{LONG}way river 0 1 0 - 2>3"))[0];
    let turn = |w: &[Vec2]| {
        (w[1].x - w[0].x) * (w[2].y - w[1].y) - (w[1].y - w[0].y) * (w[2].x - w[1].x)
    };
    let turns: Vec<f32> =
        r.line.windows(3).map(turn).filter(|t| t.abs() > 1e-3).collect();
    let bends = turns.windows(2).filter(|t| t[0] * t[1] < 0.0).count();
    assert!(bends >= 3, "{bends}");
}

#[test]
fn a_river_ends_as_its_land_has_it() {
    use rivers::End;
    let end = |hexes: &str| {
        rivers(&format!("{hexes}\nway river 0 0 - 3 0>1\nway river 0 1 0 - 1>2"))[0].end
    };
    assert_eq!(end("hex 0 0 hills\nhex 0 1 water"), End::Sea);
    assert_eq!(end("hex 0 0 hills\nhex 0 1 sandlands"), End::Dry);
    assert_eq!(end("hex 0 0 hills\nhex 0 1 forest"), End::Pool);
    assert_eq!(end("hex 0 0 hills\nhex 0 1 forest lake"), End::Open);
}

#[test]
fn a_river_opens_out_at_the_sea_and_thins_in_the_sand() {
    let of = |land: &str| {
        rivers(&format!(
            "hex 0 0 hills\nhex 0 1 {land}\n\
             way river 0 0 - 3 3>4\nway river 0 1 0 - 4>5"
        ))
        .remove(0)
    };
    let sea = of("water");
    assert!(*sea.wide.last().unwrap() > sea.wide[sea.wide.len() / 2] * 1.5);
    let sand = of("sandlands");
    assert!(*sand.wide.last().unwrap() < sand.wide[sand.wide.len() / 2] * 0.3);
}

#[test]
fn a_tributary_runs_into_its_river() {
    let found = rivers(&format!(
        "{LONG}way river 0 1 0 - 2>3\nhex 1 0 hills\n\
         way river 1 0 - 4 0>1\nway river 0 1 1 - 1>2\n\
         way river 0 0 1 - 1>2"
    ));
    let trunk = found.iter().max_by_key(|r| r.line.len()).unwrap();
    let brook = found
        .iter()
        .find(|r| r.end == rivers::End::Open && r.line.len() < trunk.line.len())
        .unwrap();
    let mouth = *brook.line.last().unwrap();
    let near = trunk.line.iter().map(|p| far(*p, mouth)).fold(99.0, f32::min);
    assert!(near < 1.0, "{near}");
}

#[test]
fn a_road_keeps_to_one_bank() {
    for seed in 0..20 {
        let mut s = sheet(
            "hex 0 0 hills\nhex 0 1 hills\n\
             way river 0 0 0 3 1>2\nway river 0 1 0 3 2>3\n\
             way road 0 0 0 3\nway road 0 1 0 3\n",
        );
        s.seed = seed;
        let map = Map::new(&s);
        let (river, road) = (map.ways(true), map.ways(false));
        assert!(map.bridges(&river, &road).is_empty(), "seed {seed}");
        let near = river[0]
            .iter()
            .flat_map(|a| road[0].iter().map(|b| far(*a, *b)))
            .fold(99.0, f32::min);
        assert!(near > 4.0, "seed {seed}: {near}");
    }
}

#[test]
fn a_river_goes_round_a_town() {
    for seed in 0..20 {
        let mut s = sheet("hex 0 0 greenlands city\nway river 0 0 0 3 3>4\n");
        s.seed = seed;
        let map = Map::new(&s);
        let c = map.centre((0, 0));
        let near = map.ways(true)[0].iter().map(|p| far(*p, c)).fold(99.0, f32::min);
        assert!(near > s.size * 0.33, "seed {seed}: {near}");
    }
}

#[test]
fn a_river_stops_at_the_water_in_a_flower() {
    let s = Sheet::parse(
        "hexmap flower\nsize 40\nview 500 500 250 250\nseed 3\n\
         hex 0 -2 hills\nhex 0 -1 hills\nhex 0 0 hills\nhex 0 1 water\nhex 0 2 water\n\
         way river 0 0 0 3 0,-2 0,-1 0,0 0,1 0,2 3>4\n",
    )
    .unwrap();
    let r = Map::new(&s).rivers().remove(0);
    assert_eq!(r.end, rivers::End::Sea);
    let last = r.line.last().unwrap().y;
    assert!((250.0..300.0).contains(&last), "{last}");
}

fn flower_rivers(ways: &str) -> Vec<rivers::River> {
    let hexes: String = (-2..=2)
        .flat_map(|q| (-2..=2).map(move |r| (q, r)))
        .filter(|(q, r): &(i32, i32)| (q + r).abs() <= 2)
        .map(|(q, r)| format!("hex {q} {r} hills\n"))
        .collect();
    let s = Sheet::parse(&format!(
        "hexmap flower\nsize 40\nview 500 500 250 250\nseed 3\n{hexes}{ways}"
    ))
    .unwrap();
    Map::new(&s).rivers()
}

#[test]
fn rivers_that_share_a_stretch_are_one_there() {
    let found = flower_rivers(
        "way river 0 0 0 3 0,-2 0,-1 0,0 0,1 0,2 3>4\n\
         way river 0 0 - 4 1,-2 0,-1 0,0 0,1 -1,2 1>2\n",
    );
    let (a, b) = (&found[0].line, &found[1].line);
    // In the middle of what they share.
    let middle = Vec2::new(250.0, 250.0);
    for p in a.iter().filter(|p| far(**p, middle) < 30.0) {
        let near = b.iter().map(|o| far(*o, *p)).fold(99.0, f32::min);
        assert!(near < 1.5, "{p:?}: {near}");
    }
}

#[test]
fn a_river_has_no_sharp_corner() {
    // In by the north-east, once round a hex, and back.
    let r = &flower_rivers("way river 0 0 1 2 2,-2 1,-2 1,-1 2,-1 2,0 3>4\n")[0];
    for w in r.line.windows(5) {
        let (a, b) = ((w[1].x - w[0].x, w[1].y - w[0].y), (w[4].x - w[3].x, w[4].y - w[3].y));
        let cos = (a.0 * b.0 + a.1 * b.1) / (a.0.hypot(a.1) * b.0.hypot(b.1));
        assert!(cos > -0.75, "{w:?}: {cos}");
    }
}

#[test]
fn a_river_in_a_flower_reaches_the_coast_as_drawn() {
    for seed in 0..30 {
        let mut s = Sheet::parse(
            "hexmap flower\nsize 40\nview 500 500 250 250\n\
             hex 0 -1 water\nhex 0 0 hills\nhex 0 1 water\n\
             way river 0 0 0 3 0,-2 0,-1 0,0 0,1 0,2 3>4\n",
        )
        .unwrap();
        s.seed = seed;
        let map = Map::new(&s);
        let r = map.rivers().remove(0);
        assert!(r.from_sea && r.end == rivers::End::Sea);
        for (end, side) in [(r.line[0], 0), (*r.line.last().unwrap(), 3)] {
            let coast = smooth(&map.side((0, 0), side), 1.0);
            let near = coast.iter().map(|p| far(*p, end)).fold(99.0, f32::min);
            assert!(near < 3.0, "seed {seed}: {near}");
        }
    }
}

#[test]
fn the_lines_along_a_coast_stay_off_the_paper() {
    // The coast between the two ends at the rim, at either end.
    let shown = picture("hex 0 0 water\nhex 0 1 hills\n");
    let s = sheet("hex 0 0 water\nhex 0 1 hills\n");
    let map = Map::new(&s);
    let coast = map.side((0, 0), 3);
    for (end, out) in [(coast[0], 9.0), (*coast.last().unwrap(), -9.0)] {
        let at = shown.pixel((end.x + out) as u32, end.y as u32).unwrap();
        assert!(at.red() >= at.blue(), "{at:?}");
    }
}

#[test]
fn the_same_land_is_not_drawn_the_same_in_every_hex() {
    use crate::painter::test_util::{MockPainter, PainterCall};
    for sign in [Sign::Mountain, Sign::Hill, Sign::Tree, Sign::DeadTree, Sign::Scrub] {
        let looks: std::collections::BTreeSet<String> = (0..40)
            .map(|n| {
                let mut p = MockPainter::default();
                let mut dice = Dice::new(n, &[]);
                Pen { to: &mut p, x: 0.0, y: 0.0, k: 1.0 }.sign(
                    sign, INK, (n % 7) as f32 / 7.0, &mut dice);
                let kinds: String = p
                    .calls
                    .iter()
                    .map(|c| if matches!(c, PainterCall::FillPath(..)) { 'f' } else { 's' })
                    .collect();
                kinds
            })
            .collect();
        assert!(looks.len() >= 2, "{sign:?}: {looks:?}");
    }
}

#[test]
fn barrows_stand_all_about_a_field_of_them() {
    let s = sheet("hex 0 0 forest none barrow_field\nhex 1 0 forest none barrow");
    let map = Map::new(&s);
    assert!(map.signs_of((0, 0)).iter().any(|(s, n)| *s == Sign::Mound && *n > 3));
    assert!(map.signs_of((1, 0)).iter().all(|(s, _)| *s != Sign::Mound));
}

#[test]
fn the_banks_of_a_river_stop_where_another_runs_in() {
    let s = sheet(&format!(
        "{LONG}way river 0 1 0 - 2>3\nhex 1 0 hills\n\
         way river 1 0 - 4 0>1\nway river 0 1 1 - 1>2\n\
         way river 0 0 1 - 1>2"
    ));
    let map = Map::new(&s);
    let rivers = map.rivers();
    let banks = map.bank_lines(&rivers);
    assert!(!banks.is_empty());
    for p in banks.iter().flatten() {
        for r in &rivers {
            let deep = r.line.iter().zip(&r.wide).any(|(q, w)| far(*q, *p) < w * 0.4);
            assert!(!deep, "a bank in the water at {p:?}");
        }
    }
}

/// The mouths of a sheet, and the coasts they leave.
fn mouths_of(more: &str, seed: u64) -> (Vec<mouths::Mouth>, Vec<Line>) {
    let mut s = sheet(more);
    s.seed = seed;
    let map = Map::new(&s);
    let (mut rivers, mut coasts) = (map.rivers(), map.coasts());
    (map.mouths(&mut rivers, &mut coasts), coasts)
}

fn to_the_sea(land: &str, water: u32) -> String {
    format!("hex 0 0 {land}\nhex 0 1 water\nway river 0 0 0 3 {water}>{water}")
}

#[test]
fn a_mouth_opens_from_the_river_to_the_coast() {
    for seed in 0..40 {
        let (found, coasts) = mouths_of(&to_the_sea("hills", 4), seed);
        assert_eq!(found.len(), 1, "seed {seed}");
        let m = &found[0];
        let (above, below) =
            (far(m.banks[0][0], m.banks[1][0]), far(m.corners[0], m.corners[1]));
        assert!(below > above * 1.3, "seed {seed}: {above} {below}");
        for (bank, corner) in m.banks.iter().zip(&m.corners) {
            assert!(far(*bank.last().unwrap(), *corner) < 1e-3);
        }
        // Between them no line crosses the water.
        let kept: Vec<Vec2> = coasts.iter().flatten().copied().collect();
        let inner = &m.coast[1..m.coast.len() - 1];
        assert!(!inner.is_empty() && inner.iter().all(|p| !kept.contains(p)));
    }
}

#[test]
fn a_bank_is_one_line_from_the_river_to_the_shore() {
    // A long coast, with room for the line to go on.
    let mut hexes = String::from("way river 0 0 0 3 4>4\n");
    for (q, r) in (-2..=2).flat_map(|q| (-2..=2).map(move |r| (q, r))) {
        let land = if q + 2 * r > 0 { "water" } else { "hills" };
        hexes += &format!("hex {q} {r} {land}\n");
    }
    for seed in 0..40 {
        let mut s = sheet(&hexes);
        s.seed = seed;
        let map = Map::new(&s);
        let (mut rivers, mut coasts) = (map.rivers(), map.coasts());
        let mut found = map.mouths(&mut rivers, &mut coasts);
        let mut banks = map.bank_lines(&rivers);
        map.lead(&mut banks, &mut found);
        let long = |l: &Line| l.windows(2).map(|p| far(p[0], p[1])).sum::<f32>();
        let goes_on = |lines: &[Line], from: Vec2| {
            lines.iter().any(|l| {
                far(l[0], from).min(far(l[l.len() - 1], from)) < 0.05
            })
        };
        for (n, bank) in found[0].banks.iter().enumerate() {
            let (lead, shore) = (&found[0].leads[n], &found[0].shores[n]);
            assert!(long(lead) > 0.3 * s.size, "seed {seed} {n}: {}", long(lead));
            assert!(long(shore) > 0.15 * s.size, "seed {seed} {n}: {}", long(shore));
            assert!(far(lead[0], bank[0]) < 0.05, "seed {seed}");
            assert!(far(shore[0], bank[bank.len() - 1]) < 0.05, "seed {seed}");
            // And the broken lines take over where they end.
            assert!(goes_on(&banks, lead[lead.len() - 1]), "seed {seed}");
            assert!(goes_on(&coasts, shore[shore.len() - 1]), "seed {seed}");
        }
    }
}

#[test]
fn only_a_large_river_of_low_land_has_a_delta() {
    let islands = |land: &str, water: u32| -> usize {
        (0..20)
            .map(|seed| mouths_of(&to_the_sea(land, water), seed).0[0].islands.len())
            .sum()
    };
    assert!(islands("marsh", 9) > 10);
    assert_eq!(islands("marsh", 1), 0);
    assert_eq!(islands("mountain", 9), 0);
}

#[test]
fn there_is_water_all_round_the_islands_of_a_delta() {
    for seed in 0..40 {
        for m in mouths_of(&to_the_sea("sandlands", 9), seed).0 {
            for p in m.islands.iter().flatten() {
                assert!(m.banks.iter().flatten().all(|b| far(*b, *p) > 0.5), "{seed}");
            }
        }
    }
}

#[test]
fn a_river_of_an_island_leaves_the_rest_of_its_coast() {
    let mut hexes = String::from("hex 0 0 hills\n");
    for (q, r) in SIDES {
        hexes += &format!("hex {q} {r} water\n");
    }
    let whole = mouths_of(&hexes, 3).1;
    assert_eq!(whole.len(), 1);
    let (found, left) = mouths_of(&format!("{hexes}way river 0 0 - 3 0>2"), 3);
    assert_eq!((found.len(), left.len()), (1, 1));
    let long = |l: &Line| l.windows(2).map(|p| far(p[0], p[1])).sum::<f32>();
    assert!(long(&left[0]) > long(&whole[0]) * 0.75);
}
