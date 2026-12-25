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
