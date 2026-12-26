"""What is left in the rooms that are nothing in particular, and along
the passages: a last stand, a fire gone cold, webs, a torch still alight.

A scene is written like the furniture of :mod:`nhc.dungeon.furnish`,
which puts it in its room.
"""

from __future__ import annotations

import random

from nhc.dungeon.model import Decor, Level, SurfaceType, Terrain
from nhc.dungeon.placing import SIDES, Square
from nhc.rendering.things import THINGS

SCENES: dict[str, tuple[str, ...]] = {
    "last-stand": ("barricade at centre long 2", "fallen arms x2",
                   "spent arrows x2", "bloodstain x3", "skull"),
    "cold-camp": ("cold campfire at centre", "straw bed x2",
                  "sack in corner nw", "stool"),
    "cave-in": ("rubble x4 in corner ne", "rubble x2 in corner se",
                "small boulder x4", "crack x2"),
    "fallen-idol": ("pedestal at centre", "rubble x3", "stone head"),
    "rite": ("chalk circle at centre size 2.4", "candelabrum in corners",
             "bloodstain"),
    "old-well": ("well at centre", "rope", "puddle x2"),
    "webs": ("cobweb in corners", "cocoon x2", "torn web x2", "bones"),
    "dripping": ("stalagmite x3", "puddle x4"),
    "colonnade": ("pillar in rows 2x2", "rubble", "torch along north wall x2"),
    "wake": ("coffin at centre", "candelabrum x2", "chair x3"),
    "damp-growth": ("giant mushroom", "mushroom x6", "puddle x2"),
    "forgotten-goods": ("crate x3 in corner sw", "barrel x2 in corner se",
                        "rope", "sack"),
    "rats": ("hole in corner nw", "bones x3", "dung heap in corner ne",
             "sack"),
    "standing-stones": ("rune stone in rows 2x2", "chalk circle at centre"),
    "card-game": ("round table at centre", "stool x3", "coins",
                  "torch at north wall"),
    "drag-marks": ("shackles along west wall x2", "bloodstain x3",
                   "paw prints x3"),
    "broken-jars": ("jar x2 in corner nw", "amphora in corner ne",
                    "small boulder x2", "puddle"),
    "watchers": ("stone guardian in corners", "crack x2"),
    "fallen-star": ("fallen star at centre", "crack x3"),
    "roost": ("pipistrelle x4", "dung heap x2", "bones"),
    "crystals": ("crystal x3", "small boulder x3"),
    "trapdoor": ("trapdoor at centre size 1.4", "crate x2 in corner sw",
                 "torn web"),
    "pitfall": ("spiked pit at centre size 1.8", "skull x2",
                "spent arrows x2", "bloodstain"),
    "dug-pit": ("pit at centre size 1.6", "small boulder x3", "rope"),
    "hole-above": ("ceiling hole at centre size 1.8", "rubble x3",
                   "ladder"),
}
_ANYWHERE = ("last-stand", "cold-camp", "cave-in", "webs", "dripping",
             "rats", "drag-marks", "forgotten-goods", "pitfall",
             "trapdoor", "hole-above")
SCENES_OF: dict[str, tuple[str, ...]] = {
    "dungeon": (*_ANYWHERE, "fallen-idol", "rite", "old-well", "colonnade",
                "card-game", "broken-jars", "watchers", "damp-growth"),
    "crypt": (*_ANYWHERE, "fallen-idol", "rite", "wake", "colonnade",
              "standing-stones", "broken-jars", "watchers"),
    "cave": ("last-stand", "cold-camp", "cave-in", "webs", "dripping", "rats",
             "damp-growth", "crystals", "standing-stones", "fallen-star",
             "dug-pit", "hole-above", "roost"),
    "castle": ("last-stand", "cold-camp", "forgotten-goods", "webs", "rats",
               "old-well", "colonnade", "card-game", "broken-jars",
               "trapdoor"),
    "abyss": ("last-stand", "rite", "drag-marks", "fallen-idol", "watchers",
              "crystals", "fallen-star", "standing-stones", "cave-in",
              "pitfall", "dug-pit"),
}

SCENE_SHARE = 0.6       # of the rooms of no kind
LIT_SHARE = 0.35        # of the floors, whose passages have torches
BETWEEN_TORCHES = 9     # squares of straight passage
LITTERED = 0.045        # of the squares of a passage
# None of these blocks the way.
LITTER: dict[str, tuple[str, ...]] = {
    "dungeon": ("bones", "cobweb", "puddle", "small-boulder", "bloodstain",
                "crack", "spent-arrows", "skull", "mushroom", "torn-web"),
    "crypt": ("bones", "skull", "cobweb", "urn", "crack", "torn-web",
              "candelabrum", "bones"),
    "cave": ("small-boulder", "puddle", "mushroom", "bones", "paw-prints",
             "crack", "anthill"),
    "castle": ("cobweb", "bloodstain", "small-boulder", "spent-arrows",
               "puddle", "sack", "rope"),
    "abyss": ("skull", "bloodstain", "crack", "bones", "fallen-arms",
              "small-boulder"),
}
_FACING = {side: {"north": "south", "south": "north",
                  "west": "east", "east": "west"}[side] for side in SIDES}


def dress_passages(level: Level, seed: object) -> None:
    """Leave some things along the passages, and torches in some floors."""
    theme = level.metadata.theme if level.metadata else ""
    rng = random.Random(f"{seed}:passages")
    litter = LITTER.get(theme, LITTER["dungeon"])
    taken = {(e.x, e.y) for e in level.entities}
    lit = theme != "cave" and rng.random() < LIT_SHARE
    torches: list[Square] = []
    for x, y, tile in level.iter_world():
        if (tile.surface_type is not SurfaceType.CORRIDOR or tile.feature
                or tile.terrain is not Terrain.FLOOR or (x, y) in taken):
            continue
        about = {side: level.tile_at(x + dx, y + dy)
                 for side, (dx, dy) in SIDES.items()}
        if any(t is not None and "door" in (t.feature or "")
               for t in about.values()):
            continue
        walls = [side for side, t in about.items() if t is None
                 or t.terrain in (Terrain.WALL, Terrain.VOID)]
        if lit and walls and all(
                abs(x - a) + abs(y - b) >= BETWEEN_TORCHES
                for a, b in torches):
            torches.append((x, y))
            level.decor.append(Decor(
                "torch", x, y, facing=_FACING[walls[0]]))
        elif rng.random() < LITTERED:
            level.decor.append(Decor(
                rng.choice(litter), x, y,
                turn=float(rng.randrange(0, 360, 30))))
