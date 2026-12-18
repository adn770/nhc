"""What each thing on a map is called and how it is drawn.

One row per thing. The generators, the site assemblers and authored
places all name things by these ids; only this table knows the painter
behind them. Two ways in:

- ``Level.decor``: a list of :class:`~nhc.dungeon.model.Decor`, placed
  things with a facing and a size.
- ``Tile.feature``: the tags some sites put on their centrepiece tile
  (``campfire``, ``tomb_entrance``...), through :data:`FEATURE_THINGS`.

``design/authored_content.md`` §6 describes the registry's role.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from nhc.rendering.ir._fb.FixtureKind import FixtureKind

# ``Anchor.variant`` flag for the view from above (``props.rs``).
PLAN = 0x80

# Quarter turns clockwise from a thing that faces south.
_TURNS = {"south": 0, "west": 1, "north": 2, "east": 3}


@dataclass(frozen=True)
class Thing:
    """A row of the registry."""

    id: str
    kind: int
    variant: int = 0
    names: dict[str, str] = field(default_factory=dict)
    turns: bool = True      # has a front, so it can be turned
    faces: str = "south"    # where its drawing looks unturned
    solid: bool = False     # fills its square, in play
    wall: bool = False      # belongs against a wall
    back: float = 0.04      # gap between its back and the square's edge


_K = FixtureKind


def _t(id: str, kind: int, ca: str, es: str, variant: int = 0,
       **kw: object) -> Thing:
    en = id.replace("-", " ")
    return Thing(id, kind, variant, {"en": en, "ca": ca, "es": es}, **kw)


THINGS: dict[str, Thing] = {t.id: t for t in (
    # Worship and burial
    _t("altar", _K.Altar, "altar", "altar", PLAN, solid=True,
       back=0.24),
    _t("stained-altar", _K.Altar, "altar tacat", "altar manchado",
       PLAN | 1, solid=True, back=0.24),
    _t("sarcophagus", _K.Sarcophagus, "sarcòfag", "sarcófago",
       solid=True),
    _t("open-sarcophagus", _K.Sarcophagus, "sarcòfag obert",
       "sarcófago abierto", 1, solid=True),
    _t("gravestone", _K.Gravestone, "làpida", "lápida", PLAN),
    _t("grave-cross", _K.Gravestone, "creu de tomba", "cruz de tumba",
       PLAN | 1),
    _t("bench", _K.Bench, "banc", "banco", back=0.36),
    # Stonework
    _t("statue", _K.Statue, "estàtua", "estatua", PLAN, turns=False,
       solid=True),
    _t("pillar", _K.Pillar, "columna", "columna", PLAN, turns=False,
       solid=True),
    _t("square-pillar", _K.Pillar, "pilar", "pilar", PLAN | 1,
       turns=False, solid=True),
    _t("pedestal", _K.Pedestal, "pedestal", "pedestal", PLAN,
       turns=False, solid=True),
    _t("throne", _K.Throne, "tron", "trono", wall=True),
    _t("well", _K.Well, "pou", "pozo", turns=False, solid=True),
    _t("square-well", _K.Well, "pou quadrat", "pozo cuadrado", 1,
       turns=False, solid=True),
    _t("fountain", _K.Fountain, "font", "fuente", turns=False,
       solid=True),
    _t("monolith", _K.Monolith, "menhir", "menhir", turns=False,
       solid=True),
    _t("cairn", _K.Cairn, "munt de pedres", "mojón", turns=False),
    _t("boulder", _K.Boulder, "roca", "roca", PLAN, solid=True),
    _t("small-boulder", _K.Boulder, "pedra", "piedra", PLAN | 1),
    _t("rubble", _K.LooseStone, "runa", "escombros", turns=False),
    # Storage
    _t("chest", _K.Chest, "cofre", "cofre", PLAN, wall=True,
       back=0.28),
    _t("open-chest", _K.Chest, "cofre obert", "cofre abierto",
       PLAN | 1, wall=True),
    _t("crate", _K.Crate, "caixa", "caja", turns=False),
    _t("barrel", _K.Barrel, "bóta", "barril", PLAN, turns=False),
    _t("bookshelf", _K.Bookshelf, "prestatgeria", "estantería", PLAN,
       solid=True, wall=True),
    _t("weapon-rack", _K.WeaponRack, "armer", "armero", wall=True),
    _t("cage", _K.Cage, "gàbia", "jaula", turns=False),
    # Furniture
    _t("table", _K.Table, "taula", "mesa", PLAN, back=0.20),
    _t("round-table", _K.Table, "taula rodona", "mesa redonda",
       PLAN | 1, turns=False),
    _t("chair", _K.Chair, "cadira", "silla", PLAN),
    _t("bed", _K.Bed, "llit", "cama", PLAN, wall=True),
    _t("rug", _K.Rug, "catifa", "alfombra"),
    _t("telescope", _K.Telescope, "ullera", "telescopio"),
    _t("anvil", _K.Anvil, "enclusa", "yunque"),
    # Fire
    _t("brazier", _K.Brazier, "braser", "brasero", PLAN, turns=False),
    _t("hearth", _K.Hearth, "llar de foc", "chimenea", turns=False,
       solid=True, wall=True),
    _t("cold-hearth", _K.Hearth, "llar apagada", "chimenea apagada", 1,
       turns=False, solid=True, wall=True),
    _t("cauldron", _K.Cauldron, "calder", "caldero", turns=False),
    _t("campfire", _K.Campfire, "foguera", "hoguera", turns=False),
    _t("cold-campfire", _K.Campfire, "foguera apagada",
       "hoguera apagada", 1, turns=False),
    # Ways and workings
    _t("ladder", _K.Ladder, "escala de mà", "escalera de mano"),
    _t("trapdoor", _K.Trapdoor, "trapa", "trampilla"),
    _t("hole", _K.Trapdoor, "forat", "agujero", PLAN),
    _t("bars", _K.Bars, "reixa", "reja"),
    _t("portal", _K.Portal, "portal", "portal", turns=False),
    _t("chalk-circle", _K.ChalkCircle, "cercle de guix",
       "círculo de tiza", turns=False),
    _t("sign", _K.Sign, "cartell", "cartel", turns=False),
    _t("billboard", _K.Sign, "tauler", "tablón", 1, turns=False),
    # Remains and growth
    _t("bones", _K.Bone, "ossos", "huesos", turns=False),
    _t("skull", _K.Skull, "crani", "cráneo", turns=False),
    _t("mushroom", _K.Mushroom, "bolet", "seta", turns=False),
    _t("flowers", _K.Flower, "flors", "flores", turns=False),
    _t("tree", _K.Tree, "arbre", "árbol", turns=False, solid=True),
    _t("bush", _K.Bush, "arbust", "arbusto", turns=False),
    _t("crystal", _K.Crystal, "cristall", "cristal", turns=False,
       solid=True),
    _t("logs", _K.Logs, "troncs", "troncos"),
    _t("stump", _K.Stump, "soca", "tocón", turns=False),
    # Camp, farm and shore
    _t("tent", _K.Tent, "tenda", "tienda", PLAN, solid=True),
    _t("cart", _K.Cart, "carro", "carro", faces="north"),
    _t("boat", _K.Boat, "barca", "barca", faces="north"),
    _t("hayrick", _K.Hayrick, "paller", "almiar", turns=False),
    _t("trough", _K.Trough, "abeurador", "abrevadero"),
    _t("beehive", _K.Beehive, "rusc", "colmena", turns=False),
    _t("scarecrow", _K.Scarecrow, "espantaocells", "espantapájaros",
       turns=False),
    _t("plough", _K.Plough, "arada", "arado", faces="east"),
    _t("cow", _K.Cow, "vaca", "vaca", faces="east"),
    _t("sheep", _K.Sheep, "ovella", "oveja", faces="east"),
    _t("pig", _K.Pig, "porc", "cerdo", faces="east"),
    _t("chicken", _K.Chicken, "gallina", "gallina", faces="east"),
    _t("goat", _K.Goat, "cabra", "cabra", faces="east"),
    _t("horse", _K.Horse, "cavall", "caballo", faces="east"),
)}


# Centrepiece tags of the sub-hex sites → (thing, size in squares).
# ``well``, stairs and vegetation have emitters of their own.
FEATURE_THINGS: dict[str, tuple[str, float]] = {
    "campfire": ("campfire", 2.2),
    "tomb_entrance": ("open-sarcophagus", 1.6),
    "shrine": ("altar", 1.6),
    "monolith": ("monolith", 1.8),
    "cairn": ("cairn", 1.6),
    "crystals": ("crystal", 1.8),
    "wonder": ("statue", 1.8),
    "portal": ("portal", 2.0),
    "signpost": ("sign", 1.4),
    "landmark": ("pedestal", 1.4),
    "mushrooms": ("mushroom", 1.6),
    "herbs": ("flowers", 1.4),
    "hollow_log": ("logs", 1.8),
    "bones": ("bones", 1.6),
    "den_mouth": ("hole", 2.4),
}


def quarter_turns(thing: Thing, facing: str) -> int:
    """Clockwise quarter turns that make ``thing`` face ``facing``."""
    if not thing.turns or not facing:
        return 0
    return (_TURNS[facing] - _TURNS[thing.faces]) % 4
