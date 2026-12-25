# Authored content

Status: **built** up to regions (§11 says what is and what is not), 2026-12-19. A worked example is
`content/examples/watchtower.yaml`.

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

### 2.2 What was in the way

| # | Gap | Now |
|---|---|---|
| G1 | Walls ignored their cuts: no door or opening in PNG or SVG | `doors=True` draws them; off in the game, whose browser paints its own |
| G2 | No door style had its own look | Ten styles and the secret door, in `openings.rs` |
| G3 | Partitions inside buildings were dropped | Drawn |
| G4 | Wood floors were dropped | Drawn |
| G5 | 36 of 47 fixtures could not be asked for | `Level.decor` and the registry of things |
| G6 | One floor, wall and wear for a whole level | `Room.floor`, `Room.walls`, `Room.wear` |
| G7 | The old level loader says little and checks less | `nhc.authoring`; the loader stays for its old files |
| G8, G9 | Generator passes overwrite what is placed by hand | `dress_room` and `furnish_room` work around it |
| G10 | The web game could not reach an authored level | `./server --place FILE` |
| G11 | Random floors below an authored one, stairs told apart by order | Floors wait in the cache; `Level.stair_targets` |
| G12 | Room text was never shown | On first entering |
| G13 | No ink, text or numbers | `ink=True`; labels in the SVG or as JSON |
| G14 | Small sites came out blank | Their ground, centrepiece and scenery are drawn |

Found and mended on the way: water in caves and ponds in grass were never painted; adobe and wooden
buildings had no outer wall, and building doors no opening; gold in treasuries, crypts and lairs was
never counted.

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
    theme: crypt
    floor: flagstone
    wear: [cracks, stains]
    litter: bones                   # none, stones (the default) or bones
    plan: |
       .......         .....
       ...7...         .b8b.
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
      6: {name: {ca: Sala de formació}, things: [weapon rack along north wall x3]}
      7:
        name: {ca: Dormitori}
        things: [bed along west wall x3, bed along east wall x3]
        creatures: [{is: skeleton, count: 6, state: asleep, wakes: light}]
        treasure: [{silver: 120}, {item: fake_jewels, value: 30, hidden: yes}]
      8: {name: {ca: Calabós}, creatures: [ghoul]}
      9:
        name: {ca: Capella de Ferm}
        floor: opus-romano
        wear: none
        light: lit
        read: {ca: Una creu vermella a la paret i una llàntia que no s'ha apagat mai.}
        secret: {ca: Els no-morts no hi entren.}
    marks:
      A: {thing: altar, facing: south, size: 2}
      i: brazier
      b: bars
    doors:
      9-6: {is: iron, state: closed}
```

(The plan above is an illustration of the syntax, not the real map.)

Where two levels are joined by several flights, `links: {"<": cellers.down}` says which stairs meet
which; without it they meet in reading order.

### 4.3 Marks of the plan

One character to the square, as today. These are fixed; anything else is declared in `marks`.

| Mark | Meaning | | Mark | Meaning |
|---|---|---|---|---|
| `.` | floor | | `+` | door |
| `#` | passage | | `s` | secret door |
| `~` | water | | `/` | open door or archway |
| `^` | trap | | `<` `>` | stairs up, stairs down |
| `1`-`99` | the room's number, on floor | | `%` | rubble |
| `@` | where a cave opens to the outside | | | |

Numbers of two digits take two squares, so letters stay free for things.

A plan may begin with an indented row, which plain YAML would reject; the reader sees to it.

A mark usually stands for a thing on each of its squares. With `join: yes`, squares that touch are
one thing drawn at that size; they have to make a rectangle.

A mark may also be **ground** instead of a thing: `lava` and `chasm`, or any of these, by their names in
the three languages. Crops grow in rows along their field, or the way `facing` says. Wild ground gets a
flowing edge. They all serve as `outdoors.ground` and as the floor of a room too.

| | |
|---|---|
| Cultivated | `ploughed`, `wheat`, `stubble`, `vegetables`, `vineyard` |
| Wild | `grass`, `dry-grass`, `meadow`, `heath`, `forest-floor`, `marsh`, `sand`, `snow`, `old-snow`, `ash`, `chalk` |
| Trodden | `dirt`, `mud`, `gravel`, `cobbled-dirt` |

```yaml
place: mas
outdoors: {ground: grass, road: dirt}
plan: |
  bbbbb.=====
  bbbbb.==1==.vvv
  bbbbb.=====.vvv
  ......#.....vvv
marks: {b: blat, v: {thing: vinya, facing: north}}
```


```yaml
place: pont
plan: |
  ...CC...
  .1.CC.T.
  .<.CC.T.
  ...CC.T.
marks: {C: chasm, T: {thing: table, join: yes}}
rooms: {1: {things: [bridge at 4:2 long 2]}}
```

**Stairs** go into the nearest wall, or on from the end of a passage, and are widest at their high
end. `stairs` says when they are something else, with a size or a side if need be:

```yaml
place: avenc
stairs: {"<": shaft, ">": spiral going south size 1.6}
plan: |
  .<....
  ..1.>.
```

| Style | Up | Down |
|---|---|---|
| `straight` (the default) | steps | steps |
| `spiral` | steps about a newel | the same stair, from its top |
| `ladder` | ladder | ladder |
| `trapdoor` | the ladder to it | trapdoor |
| `shaft` | a dashed hole overhead, with a rope | hole |

### 4.4 Rooms

A room is a patch of floor that holds one number. Its shape is recognised: if the patch is exactly
the tiles of an octagon, circle, cross, pill, L or temple in its bounding box, it becomes that
shape, with its smooth wall. Otherwise it is a polygon with straight walls, or a cave where the
level or room says `walls: cave`: worked rooms and caves can share a level. `shape:` overrides the guess.

| Key | Says |
|---|---|
| `name`, `read`, `secret` | Title; what the player is shown on entering; what only the DM sees |
| `floor`, `wear`, `walls` | Material; decorations (grid, cracks, moss, blood, leaves...); treatment |
| `things` | Fixtures and furniture, placed by word or by mark |
| `creatures`, `treasure` | Who is there and what they keep, when played |
| `dress` | Calls a generator's tool (§5) |
| `light`, `tags` | For the game and the generators |

Placement in words keeps the plan legible; a mark in the plan is exact:

```text
THING [xN] [at SIDE wall | along SIDE wall | along walls | at centre | in corner NW
           | in corners | in rows AxB | at X:Y] [facing SIDE] [size N] [long N] [deep N]
```

`X:Y` counts squares from the room's north-west. `size` makes a thing bigger all round; `long` and
`deep` give its sides in whole squares, up to 8, for things that can have them: `table at centre long 3`,
`rug long 2 deep 4`. What lies flat (a rug, a dais, a bridge) goes under the rest and leaves its squares
free. Things are named in English, Catalan or Spanish;
`python -m nhc.authoring things` lists them all, with the floors, walls, wear, doors and dressings, and
`things --sheet index.svg` draws them, each beside its name.

### 4.5 Doors

A door in the plan hangs on the wall of the room beside it. With a room on both sides it belongs to
the lower number, unless `side:` says otherwise. `doors:` details them by the rooms they join:

```yaml
doors:
  default: wood
  5-6: {is: iron, state: locked}
  10-11: {state: secret, look: {ca: darrere del tapís}}
```

The drawing for the DM shows a secret door. The one for players shows a wall, and nothing of what lies
behind it: a passage to nowhere would tell as much as the door.

### 4.6 Floors of a building

A level may be given by its outline instead of a plan. A tower is then just more levels above its
dungeon, listed from the top down, and `start` says where a game begins:

```yaml
place: atalaia-de-montfalco
start: planta-baixa
levels:
  biblioteca:
    footprint: circle 11
    stairs: {">": spiral at west wall size 1.6}
    rooms: {1: {name: La biblioteca, floor: oak, things: [bookshelf along north wall]}}
  planta-baixa:
    footprint: circle 11
    entrance: south
    stairs: {"<": at west wall, ">": at east wall}
  cellers: {plan: "..<.1.."}
```

With `interior: tavern`, or any archetype of `interior/registry.py`, the generator's own partitioner
divides the floor, and its rooms are numbered in reading order; `check` lists them.

The interior can also be drawn, a character to a square: the number of its room, with `a` for 10, `b`
for 11 and so on. Rooms are rectangles with a thin wall between them, and `ways` says where the doors
are: in the middle of the wall that two rooms share, or beside the square that it names. `1-2 secret` hides one.

```yaml
footprint: rect 9x5
walls: brick
interior: |
  111111222
  111111222
  111111333
  111111333
  111111333
ways: [1-2, 1-3 at 6:4, 1-south, 3-east, 2-north window]
```

### 4.7 Decks

Ships and stranger places have walls that squares cannot draw. A deck is told by curves: a hull, and
rooms of any shape inside it, all measured in squares and fractions from the corner of the plan, `0:0`.
`content/examples/derelict.yaml` is a whole one.

```yaml
place: nau
deck:
  hull: [ellipse 60x36 at 32:20, cut torn polygon 52:0 80:0 80:40 48:40]
  bulk: machinery               # any floor, for what no room takes
  skin: 0.5                     # squares between the hull and the rooms
stairs: {"<": lift on 32:20 size 2}
rooms:
  1: {shape: circle 9 at 32:20, floor: radial-plate, things: [reactor at centre size 3]}
  2: {shape: ring 20 9 at 32:20 from 200 to 340, floor: hex-plate}
  a: {shape: tube 2 curved through 36:20 42:22 46:26}
  3: {shape: rough circle 9 at 52:26, outside: yes}
ways: [1-2 iris, 1-a sliding, a-3 open wide 2 at 48:26, 2-out secret]
runs: [pipe 0.5 curved through 10:12 16:9 24:8]
```

**Shapes** are `circle`, `ellipse`, `rect`, `hexagon`, `octagon`, `star`, `ring`, `wedge`, `polygon`,
`blob`, `tube`, `gear`, `flower`, `crescent` and `spiral`; `nhc/dungeon/shapes.py` lists their
measures. A list adds up, and
`cut` takes away; `keep` leaves what two shapes share. There are also `triangle`, `cross`, `arch`,
`lens`, `heart` and `drop`. `hollow W` leaves only a rim. `x6 about X:Y` repeats a shape all round a
point, and `x4 by DX:DY` in a row. `torn` is
ragged as broken metal and `rough` uneven as rock; `turn`, `round`, `curved`, `mirrored` and `flipped`
do what they say. Angles are those of a compass: 0 is north and 90 is east.

**Runs** are lines on the floor of any level, not only of a deck: `pipe`, `cable`, `duct`, `stripe`,
`track`, `chain`, `root` (it tapers), `fissure`, `groove`, `braid`, `runes`,
`kerb` and `clipped-hedge`, each with its width in
squares if it is not the usual one. They go `through` points or `along` the edge of any shape, as in
`runes 0.6 along circle 9 at 10:10`, and are mirrored and repeated as shapes are.

**Inlays** are pieces of another floor, cut to the walls of the rooms, on any level but the outdoors:

```yaml
inlays:
  - mosaic star 8 7 4 at 10:10
  - {floor: brick, shape: [rect 9x7 at 10:10, cut rect 8x6 at 10:10]}
```

**Rooms** are laid in the order of the file, and each keeps off the ones before it, so that neighbours
share a wall. Their names are numbers, which are written on the map, or words, for halls without one.
The number goes where it covers nothing, or at `number: X:Y`. Rooms `outside` are in the rock,
and have the floor of a cave (`floor: cave`) with its broken grid, cracks and loose stones, as a
cave level has; only there does anything lie about on a deck.

**Ways** join two rooms, or one and what is `out`. They say the door (`iris`, `sliding`, `blast`,
`force-field`, any other style, `secret`, or `open`),
or a `window` to what is `out`, and how `wide` it is, and near which point it goes;
left alone it is a sliding one, in the middle of the wall they share. The game gets a door on the nearest
edge between their squares.

**Runs** follow a line: `pipe`, `cable`, `duct`, `stripe` and `track`, with a width if need be.

**Things** can be placed `on X:Y` of the plan, `turned` any number of degrees, and `in ring D` about the
middle of the room or another point: `cryo-pod x9 in ring 42 about 32:27 from 20 to 70 facing in`.

**Houses.** With `walls: stone`, `brick`, `wood` or any other, the hull is that of a house: it stands in
the open unless it is `buried`, its rooms reach its walls, and they have wooden partitions between them.
So a chapel has its apse, and a tower its round rooms:

```yaml
deck: {hull: [rect 12x7 at 8:6, wedge 7 at 14:6 from 0 to 180], walls: stone}
```

**Teleporters** have a letter each two of them share, which is written beside them. Who steps on one
comes out of the other, on the same level or on another:

```yaml
things: [{thing: teleporter on 10:7, tag: A}]
```

### 4.8 Outdoors

The same text plan, with the sky over it: `=` is roof, `#` road, `~` water, and all else open ground.
A patch of roof is a building, of any outline, and the number on it is the building's; a number on
open ground labels a spot, and one in a pond is part of the pond.

The plan is drawn by squares, the place is not. A road of earth (`dirt`, `mud`, `gravel`...) is a
trail: one path winding through its squares, corners and staircases smoothed, a square wide or as
wide as the road, with broken edges and grit on it, running up to the houses it reaches. A paved
road keeps to its squares, as a street. Ponds and rivers have wandering shores drawn in a line, with
ripples; wild ground flows into the ground about it and into other wild ground. A road, water or
wild ground at the rim of the plan goes on to the edge of the map. The edges wander by the seed.

```yaml
place: poble
outdoors:
  ground: grass
  road: cobblestone
  enclosure: {is: fortification, corners: round, gates: [south]}
plan: |
  ======   =====
  ==1===   ==2==   T
  ======#  ===
        ####==   ~~~
        #   ==  ~~~~
marks: {T: tree}
things: [tree x6, bush x8]
buildings:
  1: {name: Hostal, walls: brick, roof: slate gable}
  2: Ferreria
```

A wall goes around the whole plan, or around some corners of it, given as squares of the plan; then a gate
opens wherever a road goes through it. There can be several walls, as a castle's inside a town's:

```yaml
place: vila
outdoors:
  enclosure:
    - {is: fortification, around: [3:3, 12:3, 12:9, 3:9]}
    - {is: palisade, around: [5:4, 9:4, 10:6, 5:7]}
plan: |
  ..............
  .....==.......
  ......##......
```

Gates of a wall around it all open where a road leaves the plan on their side. Scattered trees keep off roofs, roads and
numbers. A thing at an exact square (`bridge at 7:4 long 4`) goes where it is told, on water or road as
well, but not on a roof; the square is counted on the whole plan. Outdoor plans are maps for now: the game starts indoors.

### 4.9 Regions

The land about the places, by hexes, in a file of its own (`nhc/authoring/region.py`):

```yaml
region: vall
name: {ca: La Vall, en: The Vale}
hex: {miles: 6}
plan: |
  m m h
  f g h
  w w w
places:
  vila: {at: 0202, name: Vila, number: 1, is: town}
  fonda: {at: 0202 south, name: Fonda, number: 2, is: inn, label: west}
  temple: {at: 0201 east, name: Temple, number: 3, is: temple, known: no}
rivers: [0201 0202 west 0203]
roads: [0202 0202 south]
```

- **Scale:** `hex: {miles: 6}`, or `{feet: 50}` for a smaller ground, such as a field of barrows.
- **Plan:** one letter to the hex: `g` greenlands, `f` forest, `h` hills, `m` mountain, `s` swamp,
  `r` marsh, `w` water, `d` drylands, `x` deadlands, `a` sandlands, `i` icelands, the biomes of the game, and `v` vineyard.
  Hexes are flat-topped, and every second column stands half a hex lower. `first: 0` numbers the columns from 0,
  to add one at the left of a finished map and move nothing else.
- **Where:** `0203` is the second column, third row. A side after it (`north`, `south`, `east`, `west`)
  moves a point that way, so two places can share a hex, and a river run beside a road.
- **Places:** `is` picks the mark (`MARKS`), and `label` the side its name is on. `known: no` keeps a
  place off the players' map, where its ground is drawn like any other.

`check` and `draw` take regions as they take places, with `--for players`, `--json` and `--no-labels`.
Drawings are always in ink. **Not played yet:** a region should become the `hexes.yaml` that
`overland_hexcrawl.md` foresees, with the place file behind each place, and its rumours.

## 5. The generators as a toolbox

Every tool is registered once, with a name, the scope it works on and its parameters. The random
generators keep calling the same functions.

| Scope | Ask for it | Built on |
|---|---|---|
| Room | `dress: crypt` | `room_types.dress_room`, `furnish.furnish_room` |
| Deck | `deck:` and its shapes | — |
| Building floor | `interior: tavern`, or drawn | `interior/registry.py` and its partitioners |
| Level | `freeze`, then edit | the whole pipeline |

`room_types.ROOM_PAINTERS` publishes the painters of the special rooms, and `furnish.FURNISHINGS` the
furniture of those and of more homely ones (`kitchen`, `barracks`, `tavern`...). Both serve both sides:
random floors are furnished with the phrases an author would write, from an rng of their own, so that
seeds keep their rooms and creatures.

**Roll, keep, edit.** `freeze` writes a generated level as a place file. It compiles back to the same
squares, which `tests/unit/authoring/test_freeze.py` checks on several seeds.

Still to open in the same way: winding passages, tracks and ore, terrain by percentage, and whole
sites ("a keep, then change the gate").

## 6. The registry of things

One table, `nhc/rendering/things.py`, is the only place that knows what "altar" is:

| Field | Altar |
|---|---|
| id and names | `altar`; ca *altar*, es *altar* |
| drawn as | `FixtureKind.Altar`, variant 0 (`stained: true` gives 1) |
| turns, faces, back | can be turned; looks south; how deep it stands from the wall |
| in play | `solid`: it blocks; `use`: what a bump into it does (§8) |

A new thing is two rows: its shapes in `prop_shapes.rs`, at the end of the table, and its names in
`things.py`. The schema does not change: such props share one fixture kind and are told apart by their
place in the table. `nhc/rendering/ir/floor_ir.fbs` grows only for what needs code of its own. Things
painted in side view in the game have a second painter from above, chosen with the `PLAN` flag.

## 7. Drawing for a book

- **Ink style.** A painter that wraps the real one and maps colour to ink: walls and lines black,
  floors white. `Painter` is a trait and PNG and SVG share one dispatcher, so one wrapper serves
  both. Water, grass and earth are flat fills and need hatched or dotted textures of their own.
- **Grid.** `--grid COLOUR` lays thin see-through lines over what a party can walk on, rooms, passages and
  caves in their true curves, in place of the painter's broken ones. A ship's hull, the rock, the hatching and
  deep water have none; neither have outdoor plans.
- **Audience.** `--for dm` shows secret doors, traps, room numbers and things marked hidden. `--for
  players` shows none of them.
- **Labels.** Numbers, names, scale bar and north arrow go in a last layer over the drawing, as SVG
  text, with their positions also written as JSON so that a book can set them in its own type.

## 8. Playing it

`./server --place FILE`, or `nhc.py --level FILE` in the terminal.

- The levels become the dungeon, from the top down; below the last, floors are generated as usual. They
  go to the floor cache before the game starts, so stairs, prefetching and autosaves treat them as
  floors already visited (`Game._load_place`).
- Stairs meet by `links`, or in reading order.
- A room says its name and its `read` text when first entered. `secret` texts are the referee's.
- Creatures go by NHC's id, by their name in any language, or by the BeB bestiary's. One the game lacks
  is a warning, and `like:` gives a stand-in. `state: asleep` is honoured.
- Solid things stand in the way from the moment their level comes into play (`nhc/dungeon/settle.py`),
  in random places too. None may cut anybody off: one that would close a passage stays scenery. A bump
  says what it is, or uses it, once: shelves, drawers, barrels and coffins are searched, and wells and
  fountains drunk from. What little turns up by chance is in `nhc/core/actions/_furniture.py`.
- The rest of a house is for use, by a bump or by searching beside it (`nhc/core/actions/_household.py`):
  beds to sleep in, fires to cook at, benches to hone a blade on, an alchemist's table, dummies, harps,
  cages. Doors to listen at, coals to tip over and ore to dig are in `_fittings.py`, and what one can do
  with the gear in the pack is in `_gear.py`. What can be done again, once a day or while one has what it takes, says so in `READY`.
- An author can say more of a thing, and keep treasure in it:

  ```yaml
  things:
    - {thing: desk at north wall, look: {ca: Cartes sense obrir.}, holds: [potion_healing, {gold: 40}]}
  ```

- A file can be anywhere, so a private book is played without entering this repository.

## 9. Later

Keys and locks, levers, conditions (`wakes: light`), dialogue, shops and quests. `state`, `wakes`,
`wants`, `name` and `secret` of a creature are accepted today, so that authors can write them now.

## 10. Commands

```text
python -m nhc.authoring check  FILE          problems, with line and column; rooms and their exits
python -m nhc.authoring draw   FILE [--level L] [--ink] [--grid COLOUR] [--for dm|players] [--no-labels] [--json] [-o OUT]
python -m nhc.authoring things [WORD]        what can be asked for
python -m nhc.authoring things --sheet FILE  the same, drawn
python -m nhc.authoring freeze dungeon|crypt|cave --seed N [-o FILE]
```

## 11. State of the work

| Step | State |
|---|---|
| Walls that open, things and surfaces, ink and labels | done |
| Place files, checker, placement in words | done |
| Floors of buildings, outdoor plans | done |
| Decks: curved walls, metal, runs, windows, teleporters | done |
| Play indoors, in the browser and the terminal | done |
| `freeze` | done for dungeons and caves; not for sites |
| Things that block, and are looked at, searched or drunk from | done |
| Walk outdoors, and enter buildings from there | to do |
| Regions: the hex map, drawn (§4.9) | done |
| Regions, travelled | to do |
| Keyed packs: a hex that points at a place file | to do |

## 12. Open questions

1. **Where does the text live?** Decided: the book keeps its prose, each text in one source. A place
   file holds plan, keys and game data; texts to be shown in play will be exported from the book.
2. **Letters for rooms** (`1a`), should an adventure need them.
3. **Level of detail of creatures** in the file against the bestiary's own statistics.
