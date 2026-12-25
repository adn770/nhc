# Hex maps

How the overland map and the hex flowers are drawn. There are no
pictures: the Rust renderer draws them, in ink over soft washes of
colour, in the style of the printed regions
(`nhc/authoring/region.py`).

## From the world to the picture

1. `nhc/rendering/hex_sheet.py` writes a **sheet**: a short text with
   the hexes (biome, feature, small feature) and the ways across them.
   `crates/nhc-render/src/hexmap/sheet.rs` tells the format.
2. `state_hex` and `state_flower` carry it as `sheet`.
3. The browser draws it with `render_hexmap_to_canvas` (WASM), one
   layer (`land` or `fog`) to a canvas; Python with
   `nhc_render.hexmap_to_png`. It is the same code for both.

The canvases are `base` (land), `fog`, `entity` (the player) and
`debug`. The land and the fog are drawn again only when the sheet is
another: a search that uncovers something changes it. Fog is cut away
hex by hex: mist in water colours (`texture::fog`) under banks of clouds,
by the seed of the sheet and nothing of its land. Without the WASM bundle the client draws plain coloured
hexes with a letter.

## How the land is drawn

- **Washes** (`land.rs`, `LANDS`): a colour to each biome, spread to
  the sides of the hex. A side wanders, and is the same line for both
  its hexes, so that lands meet with no gap.
- **Ground** (`texture.rs`, `TEXTURES`, drawn by `painter/ground.rs`,
  which the site maps use too): fine marks over the wash, tone upon tone: grass, sand ripples, dried mud, contours, still water. They
  go by the whole map, so they run on from hex to hex of one land, and
  they come and go. Each kind is one path to a land, however large the
  map is.
- **Coasts** follow those sides, joined and smoothed. A way crosses a
  side at its middle point, so a river meets the sea at the shore.
  Lines run beside a coast in the water, paler towards the land.
  The pen lifts now and then, so no coast or bank is one even line.
- **Waves** (`painter/water.rs`) are worked out, not picked from a list:
  curling breakers, crests, scales, short strokes, swell and whirls,
  each a little different. They keep off the land. The rivers and pools
  of the site maps have the same.
- **Ways** are joined from hex to hex into one curve. The overland map
  keeps one bend to the hex; the flower keeps them all.
- **Rivers** (`rivers.rs`) are shapes with two banks. They rise thin,
  wind between the points they go through, and widen with the water
  the sheet gives them (`4>5` on a `way river`: `river_water` in
  `hex_sheet.py` counts the hexes above, tributaries included), so
  that a flower shows the same river as the overland map. They open
  out at the sea, thin away in dry lands and otherwise end in a pool.
  They go round what stands in a hex, but by the foot of the mark of a
  sub-hex. Rivers that share a stretch have the same course there.
- **Mouths** (`mouths.rs`): at the sea the banks open out until they run
  into the coast. Each is one line with no gap, from some way up the
  river to some way along the shore, whose blue turns to ink; the water
  pales as it goes out. A large river of low land parts about the
  islands of a delta.
- **Roads** beside a river keep to its left bank, and cross it only
  where they must.
- **Signs** (trees, peaks, reeds) are scattered by a seeded dice, kept
  clear of ways and places, and drawn from north to south. Each has
  several **looks** (`looks.rs`): a peak may be a horn, a needle or a
  worn ridge. Half of those in a hex share one look, so that every
  range and every wood has an air of its own. A look is a few paths, as
  in the marks; to add one is to add a row.
- About a **barrow field** there are barrows instead of the signs of
  the land.
- **Marks** (`marks.rs`, `MARKS`) are the places: small paths in the
  letters of SVG, each part with a tone.
- **Bridges** stand wherever a road crosses a river. No sign stands
  before them, and the dashes of the road begin where it leaves them.
- **Fields** lie about the places in `TILLERS` (villages, farms,
  mills), in the lands where something grows, off the ways.
- A mark looks to the left or to the right, by the seed of its hex.

The flower is drawn by the same code, with more and smaller signs.

## Adding a biome or a feature

Add its entry to `LANDS` (and `TEXTURES`) or `MARKS`, with the id it has in
`nhc/hexcrawl/model.py`. `tests/unit/hexcrawl/test_hex_sheet.py` fails
while one is missing. See the result with:

```bash
python -m tests.samples.generate_hexmap --seed 42 --flower 5,3
```
