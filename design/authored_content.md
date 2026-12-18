# Authored content

Status: **proposal**, 2026-12-18. Nothing here is built yet.

How a person describes a place (a dungeon, a cave, a building, a walled site, a region) so that NHC
can draw it for a book and run it as a game, using the same tools the random generators use.

The first customer is the *Baronia de Castellvell*, the setting of the author's tabletop book, and
in it the Atalaia de Montfalcó: a wizard's tower over a dungeon of three levels.

## 1. Goals

- **One description, two uses.** A place file compiles to the `Level` / `Building` / `Site` objects
  the game already runs. The book's map is a drawing of those same objects.
- **Every tool the generators have, by name.** Room shapes, dressing, terrain, partitions, shells,
  streets, gardens. An author asks for "a crypt here"; the dungeon generator makes the same call.
- **Everything the painter can draw.** 47 fixtures, 12 wall treatments, 11 door and gate styles, 18
  floor decorations, 7 families of material, roofs.
- **Roll, keep, edit.** Random output can be written out as a place file and changed by hand.
- **Small files stay small.** A plan and nothing else is a valid place. Detail is added where
  wanted.
- **Room to grow.** New things are rows in a registry, not new syntax.

Non-goals for now: a graphical editor, scripted puzzles and quest logic (§9 leaves the door open).

## 2. What the analysis found

### 2.1 Already there

| Piece | Where |
|---|---|
| Nine room shapes, and any set of tiles as a cave | `dungeon/model.py`, `generators/cellular.py` |
| Dressing for one room: crypt, library, shrine, treasury... | `dungeon/room_types.py` `_paint_room` |
| Straight and winding corridors between two points | `generators/_corridors.py`, `cellular.py` |
| Interior partitions as data (`LayoutPlan`), applied to a floor | `dungeon/interior/` |
| Buildings with floors, linked stairs and a descent to a dungeon | `dungeon/building.py` |
| Sites: buildings, surface, enclosure, gates | `sites/_site.py` |
| A hand-built page of materials, walls, doors, roofs and fixtures | `tests/samples/_samples/_catalog/` |
| A planned home: `content/<pack>/hexes.yaml` and `dungeons/` | `design/overland_hexcrawl.md` |

A level built by calling the generators' helpers one by one, with no generator, works today.

### 2.2 In the way

| # | Gap | Effect |
|---|---|---|
| G1 | `PlainStroke` and `Masonry` ignore `op.cuts()` | Doors and openings of rooms and buildings are never drawn in PNG/SVG; the browser paints its own |
| G2 | No `CutStyle` has its own look | Iron, stone, secret, archway all look alike where drawn |
| G3 | Open two-point outlines are dropped | Partitions inside buildings are not drawn |
| G4 | Wood floors use an empty region reference, which is dropped | Wood floors come out white |
| G5 | 36 of 47 fixtures have no trigger in a level | No altar, chest, bed, statue, tomb, campfire |
| G6 | Floors, walls and decorations are chosen for a whole level | No flagstone chapel beside a dirt cellar |
| G7 | `load_level` sets no shape, door side or surface, and turns unknown marks into void | Authored levels look and play worse than random ones |
| G8 | Level-wide passes (`populate_level`, `apply_terrain`, dead ends) know nothing of authors | They overwrite what was placed by hand |
| G9 | Dressing picks its own positions and overwrites the centre of the room | A shrine can erase the stairs |
| G10 | The web game cannot reach an authored level | Only the paused terminal can |
| G11 | Below an authored floor the next is always random, and stairs cannot be told apart | No authored dungeon of several levels |
| G12 | Room text is never shown to the player | Descriptions are lost |
| G13 | No ink style, no text, no numbers | Not usable in a book as it is |
| G14 | `FIELD` ground is not painted | Campsite and graveyard come out blank |

G1 to G4 and G14 are defects for the game too, and worth fixing whatever becomes of the rest.

## 3. Principles

1. **Compile, don't interpret.** `place file -> checked model -> Level / Building / Site`. The game
   and the renderer never see the file.
2. **The plan is the geometry.** What can be seen in the plan is not repeated elsewhere.
3. **Say what it is, not how it looks.** "altar", "iron door", "flagstone". Looks belong to the
   style.
4. **Authored beats rolled.** A tool may add to what the author wrote, never move or replace it.
5. **Every roll has its own seed**, derived from the file's seed and the path of the element
   (`levels.2.rooms.9.dress`). Adding a room does not reshuffle the others.
6. **Errors point at the plan.** Unknown marks, rooms without a number, stairs that lead nowhere:
   the message gives file, line and column. Nothing becomes void in silence.
7. **No YAML surprises.** Scalars are read as text and typed by the checker. Plain YAML would turn
   the hex `0501` into 321 (octal) and `no` into false.
8. **The old door model stands.** A door occupies the passage square next to the room, and
   `door_side` says on which edge it hangs. It is always *drawn* on that edge, on the wall.

## 4. The place file

### 4.1 The smallest one

```yaml
place: celler
plan: |
   .....     .....
   .<1..+###+..2..
   .....     .....
```

Two rooms, a passage, a door on each wall, stairs. Names, floors and shapes take their defaults.

### 4.2 A level in full

```yaml
place: atalaia-de-montfalco
name: {ca: Atalaia de Montfalcó, en: Montfalcó Watchtower}
seed: 7

levels:
  guarnicio:
    name: {ca: La guarnició}
    under: cellers                  # order of depth; stairs link by name
    style: {theme: crypt, floor: flagstone, wear: [cracks, stains]}
    plan: |
       .......         .....
       ...7...         .=8=.
       .......         .....
          +              +
          #    .......   #
          ####+...6...+###
               ..<....
               .......
                  +
                  #
                  +
              .........
              .i..A..i.
              ....9....
              .........
    rooms:
      6: {name: {ca: Sala de formació}, things: [weapon-rack at north wall x3]}
      7:
        name: {ca: Dormitori}
        things: [bed along west wall x3, bed along east wall x3]
        creatures: [{is: skeleton, count: 6, state: asleep, wakes: light}]
        treasure: [{silver: 120}, {item: ivory-dice, value: 30, hidden: true}]
      8: {name: {ca: Calabós}, creatures: [ghoul]}
      9:
        name: {ca: Capella de Ferm}
        floor: {is: opus-romano, wear: none}
        light: lit
        read: {ca: Una creu vermella a la paret i una llàntia que no s'ha apagat mai.}
        secret: {ca: Els no-morts no hi entren.}
    marks:
      A: {thing: altar, facing: south, size: 2}
      i: brazier
      "=": bars
    doors:
      9-6: {is: iron, state: closed}
    links:
      "<": cellers.down
```

(The plan above is an illustration of the syntax, not the real map.)

### 4.3 Marks of the plan

One character to the square, as today. These are fixed; anything else is declared in `marks`.

| Mark | Meaning | | Mark | Meaning |
|---|---|---|---|---|
| `.` | floor | | `+` | door |
| `#` | passage | | `s` | secret door |
| `~` | water | | `/` | open door or archway |
| `^` | trap | | `<` `>` | stairs up, stairs down |
| `1`-`99` | the room's number, on floor | | `%` | rubble |

Numbers of two digits take two squares, so letters stay free for things.

`grid: edges` selects a second kind of plan for buildings, where walls between two adjoining rooms
have to be seen. Characters at even positions are edges, those at odd positions are squares. It
fills `Level.interior_edges`, which the game already understands:

```text
+-+-+-+-+
|. . D .|
+ + +-+-+
|. .|. .|
+-+-+-+-+
```

### 4.4 Rooms

A room is a patch of floor that holds one number. Its shape is recognised: if the patch is exactly
the tiles of an octagon, circle, cross, pill, L or temple in its bounding box, it becomes that
shape, with its smooth wall. Otherwise it is a polygon with straight walls, or a cave where the
level or room says `walls: cave`. `shape:` overrides the guess.

| Key | Says |
|---|---|
| `name`, `read`, `secret` | Title; what the player is shown on entering; what only the DM sees |
| `floor`, `wear`, `walls` | Material; decorations (grid, cracks, moss, blood, leaves...); treatment |
| `things` | Fixtures and furniture, placed by word or by mark |
| `creatures`, `treasure`, `traps` | What is there when played |
| `dress` | Calls a generator's tool (§5) |
| `light`, `tags` | For the game and the generators |

Placement in words keeps the plan legible: `altar at north wall`, `pillar in rows 2x3`, `crate x4
in corner sw`, `table at centre`. A mark in the plan is exact.

### 4.5 Doors

A door in the plan hangs on the wall of the room beside it. With a room on both sides it belongs to
the lower number, unless `side:` says otherwise. `doors:` details them by the rooms they join:

```yaml
doors:
  default: wood
  5-6: {is: iron, state: barred, from: 5}
  10-11: {is: secret, look: {ca: darrere del tapís}}
```

The drawing for the DM shows a secret door; the one for players shows a wall.

### 4.6 Buildings and sites

```yaml
place: atalaia-de-montfalco
building:
  shape: circle
  size: 11
  walls: stone
  roof: {style: dome, tiles: slate}
  floors:
    planta-baixa: {floor: flagstone, interior: kitchen, links: {">": cellers.up}}
    biblioteca: {floor: oak, things: [bookshelf along wall x8, table at centre]}
    dormitori: {floor: oak, interior: bedroom}
    terrat: {roofless: true, marks: {T: telescope}}
  descent: cellers
```

```yaml
place: castellvell
site:
  start: {from: keep, seed: 5}          # optional: begin from a generator
  enclosure: {is: fortification, corners: round, gates: [south, east]}
  buildings:
    castell: {at: [12, 4], size: [14, 10], roof: slate, number: 1}
    la-perla: {at: [30, 18], size: [5, 4], shape: l, roof: tiles, number: 2}
  streets: {is: cobblestone, link: doors}
  green: {trees: sparse, garden: formal}
```

Each building may name a place file of its own, so a shop can be explored when someone bothers to
write it, and is just a roof until then.

### 4.7 Regions

```yaml
region: baronia-de-castellvell
hex: {miles: 6}
hexes:
  "0503": {biome: hills, place: brucxop, name: Brucxop, number: 3}
  "0507": {biome: greenlands, place: castellvell, hub: true}
rivers: [0501 0502 0503 0504 0505]
roads: [0503 0504 0506 0507]
rumours:
  - {text: {ca: Els llops de Brucxop obren portes}, truth: true, reveals: brucxop}
```

This is the `hexes.yaml` that `overland_hexcrawl.md` already foresees. It comes last (§8).

## 5. The generators as a toolbox

Every tool is registered once, with a name, the scope it works on and its parameters. The random
generators keep calling the same functions.

| Scope | Examples | Built on |
|---|---|---|
| Level | `make: {from: bsp, rooms: 8}`, `terrain: water 20%` | generators, `apply_terrain` |
| Room | `dress: crypt`, `dress: {as: library, shelves: 6}` | `_paint_room` |
| Passage | `tracks`, `ore`, `winding: true` | `transforms.py`, `cellular.py` |
| Building floor | `interior: temple`, `interior: {rooms: 4}` | `interior/registry.py` |
| Site | `start: keep`, `streets`, `garden: formal` | `sites/` |

For this the tools need three changes, none of which alters what the generators produce:

- **Public names** and explicit arguments where a position or a door type is now rolled inside.
- **A set of reserved squares**, so that a tool works around what the author placed (G8, G9).
- **A seed of their own**, as in principle 5.

**Roll, keep, edit.** `freeze` writes any generated level or site as a place file. The round trip
`freeze -> compile` must give back an equal level, which also makes a strong test of the format.

## 6. The registry of things

One table, `nhc/authoring/things.py`, is the only place that knows what "altar" is:

| Field | Altar |
|---|---|
| id and names | `altar`; ca *altar*, es *altar* |
| drawn as | `FixtureKind.Altar`, variant 0 (`stained: true` gives 1) |
| footprint, facing | 2x1, against a wall, can be turned |
| in play | blocks movement; `look` gives its text |
| entity | none yet |

Adding a thing is adding a row, plus a painter if it needs a new drawing. Things the painter lacks,
such as bars, a weapon rack or a telescope, are listed as *wanted* and drawn as a labelled square
until then. Altar, statue, pillar, barrel and brazier are painted in side view, and a book plan
wants them from above, so those get a second painter for the ink style.

## 7. Drawing for a book

- **Ink style.** A painter that wraps the real one and maps colour to ink: walls and lines black,
  floors white. `Painter` is a trait and PNG and SVG share one dispatcher, so one wrapper serves
  both. Water, grass and earth are flat fills and need hatched or dotted textures of their own.
- **Audience.** `--for dm` shows secret doors, traps, room numbers and things marked hidden. `--for
  players` shows none of them.
- **Labels.** Numbers, names, scale bar and north arrow go in a last layer over the drawing, as SVG
  text, with their positions also written as JSON so that a book can set them in its own type.
- **Catalogue.** The sample catalogue becomes the author's visual index: each thing, floor, wall
  and door beside the word that asks for it.

## 8. Playing it

| Need | Change |
|---|---|
| Reach it | `DungeonRef.template = "place:<id>"`, resolved by `enter_site` and `enter_dungeon` |
| Several levels | Compiled floors fill the floor cache first; prefetch is off for authored dungeons |
| Stairs | Links by name replace "the first stairs found" |
| Text | `read` is shown on first entering a room, `look` on examining a thing |
| Languages | Text stays `{ca, en, es}` in memory; a plain string serves all three |
| Creatures | `is:` takes an NHC id or a BeB slug, through a table; `like:` gives a stand-in if missing |
| Packs | Loaded from any folder, so a private book can be played without entering this repository |

## 9. Later

Keys and locks, levers, conditions (`wakes: light`), dialogue, shops and quests. Their keys are
reserved and the checker accepts them with a "not played yet" note, so that authors can write them
now.

## 10. Commands

```text
python -m nhc.authoring check  FILE          problems, with line and column
python -m nhc.authoring draw   FILE [--level L] [--style ink] [--for dm|players] [-o OUT]
python -m nhc.authoring freeze KIND --seed N -o FILE
python -m nhc.authoring things [WORD]        what can be asked for
python -m nhc.authoring play   FILE          opens it in the web game
```

## 11. Order of work

Each step is useful alone and starts from a failing test.

| Step | Content | Done when |
|---|---|---|
| 1. Walls that open | G1 to G4, G14 | Doors, partitions, wood floors and fields are drawn, in the game too |
| 2. Place files | Model, checker, plan to `Level`, `check` and `draw` | The three Montfalcó levels are drawn from one file |
| 3. Things and surfaces | G5, G6, the registry, placement in words | The chapel has its altar, braziers and its own floor |
| 4. Ink and labels | G13, `--for` | The book uses NHC's maps directly |
| 5. Toolbox | G8, G9, `dress`, `make`, `freeze` | A generated level survives the round trip |
| 6. Buildings and sites | §4.6 | Cintux's tower and Castellvell are drawn |
| 7. Play | G7, G10 to G12 | Walk from the tower down to the cave in the web game |
| 8. Regions | §4.7 | The hex map of the barony, drawn and travelled |

Step 1 changes the look of every existing map with a door, so the reference images in
`tests/fixtures/floor_ir/` have to be reviewed and regenerated, and the browser's own door layer
must not paint them twice.

## 12. Open questions

1. **Where does the text live?** The book keeps its prose in LaTeX, where each text has one source.
   Either the place file holds only plan, keys and game data, and the text shown in play is
   exported from the book; or it holds the text too and the book is fed from it.
2. **Letters for rooms** (`1a`), should an adventure need them.
3. **Level of detail of creatures** in the file against the bestiary's own statistics.
