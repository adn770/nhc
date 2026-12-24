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

import nhc_render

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
    use: str = ""           # what a bump or a search does: "drink",
                            # a table of finds (``core/actions/_furniture.py``)
                            # or a work (``core/actions/_nature.py``)
    back: float = 0.04      # gap between its back and the square's edge
    grows: bool = False     # can be several squares long or deep
    span: int = 1           # squares each way, if it is always that big
    spills: bool = False    # is drawn a little over the squares around
    flat: bool = False      # lies on the floor, under everything else


_K = FixtureKind

# Props that are only data share one fixture kind; their variant is
# their place in the painter's own table (``prop_shapes.rs``).
PROPS: tuple[str, ...] = tuple(nhc_render.prop_names())


def _t(id: str, kind: int, ca: str, es: str, variant: int = 0,
       **kw: object) -> Thing:
    en = id.replace("-", " ")
    return Thing(id, kind, variant, {"en": en, "ca": ca, "es": es}, **kw)


def _p(id: str, ca: str, es: str, **kw: object) -> Thing:
    return _t(id, _K.Prop, ca, es, PROPS.index(id), **kw)


_ROWS: dict[str, tuple[Thing, ...]] = {
  "Worship and burial": (
    _t("altar", _K.Altar, "altar", "altar", PLAN, solid=True,
       back=0.24, grows=True,
       use="pray"),
    _t("stained-altar", _K.Altar, "altar tacat", "altar manchado",
       PLAN | 1, solid=True, back=0.24,
       use="pray"),
    _t("sarcophagus", _K.Sarcophagus, "sarcòfag", "sarcófago",
       solid=True, use="grave"),
    _t("open-sarcophagus", _K.Sarcophagus, "sarcòfag obert",
       "sarcófago abierto", 1, solid=True,
       use="remains"),
    _t("gravestone", _K.Gravestone, "làpida", "lápida", PLAN,
       use="epitaph"),
    _t("grave-cross", _K.Gravestone, "creu de tomba", "cruz de tumba",
       PLAN | 1,
       use="epitaph"),
    _t("bench", _K.Bench, "banc", "banco", back=0.36, grows=True),
    _p("coffin", "taüt", "ataúd", solid=True, use="grave"),
    _p("open-coffin", "taüt obert", "ataúd abierto", solid=True,
       use="remains"),
    _p("burial-niche", "nínxol", "nicho", wall=True, grows=True),
    _p("grave-mound", "túmul", "túmulo"),
    _p("urn", "urna", "urna", turns=False,
       use="grave"),
    _p("baptismal-font", "pica", "pila", turns=False, solid=True,
       use="pray"),
    _p("idol", "ídol", "ídolo", solid=True,
       use="pray"),
    _p("gong", "gong", "gong"),
    _p("bell", "campana", "campana"),
    _p("magic-circle", "cercle màgic", "círculo mágico", flat=True),
    _p("rune-stone", "pedra rúnica", "piedra rúnica", solid=True,
       use="runes"),
    _p("obelisk", "obelisc", "obelisco", turns=False, solid=True,
       use="runes"),
  ),
  "Stonework": (
    _t("statue", _K.Statue, "estàtua", "estatua", PLAN, turns=False,
       solid=True,
       use="pray"),
    _t("pillar", _K.Pillar, "columna", "columna", PLAN, turns=False,
       solid=True),
    _t("square-pillar", _K.Pillar, "pilar", "pilar", PLAN | 1,
       turns=False, solid=True),
    _t("pedestal", _K.Pedestal, "pedestal", "pedestal", PLAN,
       turns=False, solid=True),
    _t("throne", _K.Throne, "tron", "trono", wall=True, solid=True,
       use="throne"),
    _t("well", _K.Well, "pou", "pozo", turns=False, solid=True,
       spills=True, use="drink"),
    _t("square-well", _K.Well, "pou quadrat", "pozo cuadrado", 1,
       turns=False, solid=True, spills=True, use="drink"),
    _t("fountain", _K.Fountain, "font", "fuente", turns=False,
       solid=True, span=2, use="drink"),
    _t("square-fountain", _K.Fountain, "font quadrada",
       "fuente cuadrada", 1, turns=False, solid=True, span=2, use="drink"),
    _t("large-fountain", _K.Fountain, "font gran", "fuente grande", 2,
       turns=False, solid=True, span=3, use="drink"),
    _t("large-square-fountain", _K.Fountain, "font gran quadrada",
       "fuente grande cuadrada", 3, turns=False, solid=True, span=3,
       use="drink"),
    _t("cross-fountain", _K.Fountain, "font en creu",
       "fuente en cruz", 4, turns=False, solid=True, span=3, use="drink"),
    _t("monolith", _K.Monolith, "menhir", "menhir", turns=False,
       solid=True,
       use="runes"),
    _t("cairn", _K.Cairn, "munt de pedres", "mojón", turns=False, solid=True,
       use="cairn"),
    _t("boulder", _K.Boulder, "roca", "roca", PLAN, solid=True),
    _t("small-boulder", _K.Boulder, "pedra", "piedra", PLAN | 1),
    _p("rubble", "runa", "escombros", turns=False),
  ),
  "Storage": (
    _t("chest", _K.Chest, "cofre", "cofre", PLAN, wall=True,
       back=0.28, solid=True, use="valuables"),
    _t("open-chest", _K.Chest, "cofre obert", "cofre abierto",
       PLAN | 1, wall=True, solid=True),
    _t("crate", _K.Crate, "caixa", "caja", turns=False, solid=True,
       use="food"),
    _t("barrel", _K.Barrel, "bóta", "barril", PLAN, turns=False, solid=True,
       use="food"),
    _t("bookshelf", _K.Bookshelf, "prestatgeria", "estantería", PLAN,
       solid=True, wall=True, grows=True, use="read"),
    _t("weapon-rack", _K.WeaponRack, "armer", "armero", wall=True, grows=True,
       solid=True,
       use="arms"),
    _t("cage", _K.Cage, "gàbia", "jaula", turns=False, solid=True,
       use="cage"),
    _p("sack", "sac", "saco",
       use="food"),
    _p("sack-pile", "pila de sacs", "pila de sacos", solid=True, use="food"),
    _p("basket", "cistell", "cesta", turns=False,
       use="food"),
    _p("jar", "gerra", "tinaja", turns=False, solid=True),
    _p("amphora", "àmfora", "ánfora"),
    _p("wine-rack", "ampoller", "botellero",
       wall=True, grows=True, solid=True, use="food"),
    _p("strongbox", "caixa forta", "caja fuerte", wall=True, solid=True,
       use="valuables"),
    _p("cask", "bóta gran", "tonel", solid=True, use="food"),
    _p("coins", "munt de monedes", "montón de monedas", turns=False),
  ),
  "Furniture": (
    _t("table", _K.Table, "taula", "mesa", PLAN, back=0.20, grows=True,
       solid=True),
    _t("round-table", _K.Table, "taula rodona", "mesa redonda",
       PLAN | 1, turns=False, solid=True),
    _t("chair", _K.Chair, "cadira", "silla", PLAN),
    _t("bed", _K.Bed, "llit", "cama", PLAN, wall=True,
       use="sleep"),
    _t("rug", _K.Rug, "catifa", "alfombra", grows=True, flat=True,
       use="under"),
    _t("telescope", _K.Telescope, "ullera", "telescopio", solid=True,
       use="telescope"),
    _t("anvil", _K.Anvil, "enclusa", "yunque", solid=True,
       use="hone"),
    _p("stool", "tamboret", "taburete", turns=False),
    _p("armchair", "butaca", "butaca"),
    _p("sofa", "sofà", "sofá", grows=True, solid=True),
    _p("double-bed", "llit doble", "cama doble", wall=True,
       use="sleep"),
    _p("straw-bed", "màrfega", "jergón", wall=True,
       use="sleep"),
    _p("cradle", "bressol", "cuna"),
    _p("wardrobe", "armari", "armario", wall=True, grows=True, solid=True,
       use="clothes"),
    _p("dresser", "calaixera", "cómoda", wall=True, grows=True, solid=True,
       use="clothes"),
    _p("desk", "escriptori", "escritorio", grows=True, solid=True,
       use="read"),
    _p("counter", "taulell", "mostrador", grows=True, solid=True),
    _p("jar-shelf", "prestatge de pots", "estante de tarros",
       wall=True, grows=True, solid=True, use="jars"),
    _p("mirror", "mirall", "espejo", wall=True),
    _p("screen", "paravent", "biombo", grows=True),
    _p("bathtub", "banyera", "bañera", solid=True,
       use="wash"),
    _p("washbasin", "gibrell", "palangana", wall=True, solid=True,
       use="wash"),
    _p("loom", "teler", "telar", solid=True),
    _p("spinning-wheel", "filosa", "rueca", solid=True),
    _p("lectern", "faristol", "atril", solid=True,
       use="study"),
    _p("harp", "arpa", "arpa",
       use="play"),
    _p("round-rug", "catifa rodona", "alfombra redonda",
       turns=False, flat=True,
       use="under"),
    _p("cushions", "coixins", "cojines", turns=False),
    _p("curtain", "cortina", "cortina", wall=True, grows=True),
    _p("tapestry", "tapís", "tapiz", wall=True, grows=True,
       use="under"),
    _p("banner", "estendard", "estandarte", wall=True),
  ),
  "Fire": (
    _t("brazier", _K.Brazier, "braser", "brasero", PLAN, turns=False,
       solid=True),
    _t("hearth", _K.Hearth, "llar de foc", "chimenea", turns=False,
       solid=True, wall=True,
       use="fire"),
    _t("cold-hearth", _K.Hearth, "llar apagada", "chimenea apagada", 1,
       turns=False, solid=True, wall=True),
    _t("cauldron", _K.Cauldron, "calder", "caldero", turns=False,
       use="cook"),
    _t("campfire", _K.Campfire, "foguera", "hoguera", turns=False,
       solid=True,
       use="fire"),
    _t("cold-campfire", _K.Campfire, "foguera apagada",
       "hoguera apagada", 1, turns=False,
       use="cold-fire"),
    _p("stove", "fogó", "fogón", wall=True, solid=True,
       use="cook"),
    _p("oven", "forn", "horno", wall=True, solid=True,
       use="cook"),
    _p("candelabrum", "canelobre", "candelabro", turns=False),
    _p("torch", "torxa", "antorcha", wall=True),
    _p("lantern", "fanal", "farol", turns=False),
  ),
  "Ways and workings": (
    _t("ladder", _K.Ladder, "escala de mà", "escalera de mano"),
    _t("trapdoor", _K.Trapdoor, "trapa", "trampilla"),
    _t("hole", _K.Trapdoor, "forat", "agujero", PLAN,
       use="den"),
    _t("bars", _K.Bars, "reixa", "reja", grows=True, solid=True),
    _t("portal", _K.Portal, "portal", "portal", turns=False,
       use="portal"),
    _p("chalk-circle", "cercle de guix", "círculo de tiza",
       turns=False, flat=True),
    _t("sign", _K.Sign, "cartell", "cartel", turns=False),
    _t("billboard", _K.Sign, "tauler", "tablón", 1, turns=False),
    _p("lever", "palanca", "palanca", wall=True),
    _p("winch", "torn", "torno", grows=True, solid=True),
    _p("pressure-plate", "placa de pressió", "placa de presión",
       turns=False, flat=True, grows=True),
    _p("pit", "fossa", "foso", turns=False, grows=True),
    _p("spiked-pit", "fossa amb punxes", "foso con pinchos", turns=False),
    _p("floor-grate", "reixa de terra", "rejilla de suelo", grows=True),
    _p("ceiling-hole", "forat al sostre", "agujero en el techo",
       turns=False, flat=True),
    _p("rope", "corda", "cuerda"),
    _p("gears", "engranatge", "engranaje", turns=False, solid=True),
    _p("pipe", "canonada", "tubería", grows=True),
    _p("bridge", "pont", "puente", grows=True, flat=True),
    _p("rope-bridge", "pont de corda", "puente de cuerda",
       grows=True, flat=True),
    _p("plank", "tauló", "tablón de paso", grows=True, flat=True),
    _p("steps", "graons", "escalones", grows=True, flat=True),
    _p("dais", "tarima", "tarima", turns=False, grows=True, flat=True),
  ),
  "Remains and growth": (
    _t("bones", _K.Bone, "ossos", "huesos", turns=False,
       use="remains"),
    _p("skull", "crani", "cráneo", turns=False,
       use="remains"),
    _p("mushroom", "bolet", "seta", turns=False,
       use="mushrooms"),
    _p("flowers", "flors", "flores", turns=False,
       use="herbs"),
    _t("tree", _K.Tree, "arbre", "árbol", turns=False,
       spills=True),
    _t("bush", _K.Bush, "arbust", "arbusto", turns=False),
    _p("berry-bush", "esbarzer", "zarza", turns=False, use="berries"),
    _p("fern", "falguera", "helecho", turns=False),
    _p("cactus", "cactus", "cactus", turns=False, solid=True),
    _p("fallen-tree", "arbre caigut", "árbol caído", faces="south",
       solid=True, grows=True, use="hollow"),
    _p("paw-prints", "petjades", "huellas", faces="north", flat=True),
    _p("anthill", "formiguer", "hormiguero", turns=False),
    _t("crystal", _K.Crystal, "cristall", "cristal", turns=False,
       solid=True,
       use="gems"),
    _p("logs", "troncs", "troncos",
       use="hollow"),
    _p("stump", "soca", "tocón", turns=False,
       use="hollow"),
    _p("eggs", "ous", "huevos", turns=False,
       use="nest"),
    _p("cocoon", "capoll", "capullo"),
    _p("nest", "niu", "nido", turns=False,
       use="nest"),
    _p("cobweb", "teranyina", "telaraña",
       use="web"),
    _p("puddle", "bassal", "charco", flat=True),
    _p("bloodstain", "taca de sang", "mancha de sangre", flat=True),
    _p("stalagmite", "estalagmita", "estalagmita", solid=True),
    _p("dead-tree", "arbre mort", "árbol muerto"),
    _p("fir", "avet", "abeto", turns=False),
    _p("palm", "palmera", "palmera", turns=False),
    _p("reeds", "canyís", "cañas", turns=False),
    _p("lily-pads", "nenúfars", "nenúfares"),
  ),
  "Camp, farm and shore": (
    _t("tent", _K.Tent, "tenda", "tienda", PLAN, solid=True),
    _t("cart", _K.Cart, "carro", "carro", faces="north", solid=True),
    _t("boat", _K.Boat, "barca", "barca", faces="north"),
    _p("hayrick", "paller", "almiar", turns=False, solid=True),
    _p("trough", "abeurador", "abrevadero", grows=True, solid=True),
    _p("beehive", "rusc", "colmena", turns=False,
       use="hive"),
    _t("scarecrow", _K.Scarecrow, "espantaocells", "espantapájaros",
       turns=False,
       use="clothes"),
    _p("plough", "arada", "arado"),
    _p("cow", "vaca", "vaca",
       use="milk"),
    _p("sheep", "ovella", "oveja"),
    _p("pig", "porc", "cerdo"),
    _p("chicken", "gallina", "gallina"),
    _p("goat", "cabra", "cabra",
       use="milk"),
    _p("horse", "cavall", "caballo"),
    _p("fence", "tanca", "valla", grows=True, solid=True),
    _p("hedge", "bardissa", "seto", grows=True, solid=True),
    _p("stone-wall", "marge", "muro de piedra", grows=True, solid=True),
    _p("market-stall", "parada", "puesto", grows=True, solid=True),
    _p("covered-wagon", "carreta coberta", "carreta cubierta", solid=True),
    _p("woodpile", "llenyer", "leñera", grows=True, solid=True),
    _p("kennel", "caseta de gos", "caseta de perro", solid=True),
    _p("raft", "rai", "balsa"),
    _p("jetty", "moll", "muelle", grows=True, flat=True),
    _p("stepping-stones", "passeres", "pasaderas", grows=True, flat=True),
    _p("anchor", "àncora", "ancla"),
    _p("fishing-net", "xarxa", "red"),
  ),
  "Workshop and laboratory": (
    _p("workbench", "banc de treball", "banco de trabajo",
       wall=True, grows=True, solid=True,
       use="hone"),
    _p("alchemy-table", "taula d'alquímia", "mesa de alquimia", grows=True,
       solid=True,
       use="brew"),
    _p("bellows", "manxa", "fuelle"),
    _p("grindstone", "pedra d'esmolar", "piedra de afilar", solid=True,
       use="hone"),
    _p("millstone", "mola", "muela", turns=False, solid=True),
    _p("globe", "globus", "globo", turns=False,
       use="study"),
    _p("orb", "bola de cristall", "bola de cristal", turns=False,
       use="study"),
    _p("hourglass", "rellotge de sorra", "reloj de arena"),
  ),
  "Arms and prison": (
    _p("training-dummy", "ninot d'entrenament", "muñeco de entrenamiento",
       solid=True,
       use="train"),
    _p("target", "diana", "diana", turns=False,
       use="train"),
    _p("armor-stand", "armadura", "armadura", solid=True,
       use="armour"),
    _p("ballista", "balista", "balista", solid=True),
    _p("catapult", "catapulta", "catapulta", solid=True),
    _p("barricade", "barricada", "barricada", grows=True, solid=True),
    _p("stakes", "estaques", "estacas", grows=True, solid=True),
    _p("shackles", "grillons", "grilletes", wall=True),
    _p("stocks", "cep", "cepo", solid=True),
    _p("torture-rack", "poltre", "potro", solid=True),
    _p("iron-maiden", "donzella de ferro", "doncella de hierro",
       wall=True, solid=True),
    _p("gallows", "forca", "horca", solid=True),
  ),
  "Mine": (
    _p("mine-cart", "vagoneta", "vagoneta", solid=True),
    _p("rails", "rails", "raíles", grows=True, flat=True),
    _p("ore", "mena", "mena", solid=True),
    _p("timber-prop", "puntal", "puntal", grows=True),
  ),
  "Ships and machines": (
    _p("capsule", "càpsula", "cápsula", solid=True),
    _p("cryo-pod", "llit de fred", "cama de frío", solid=True),
    _p("open-pod", "càpsula oberta", "cápsula abierta", solid=True),
    _p("bunk", "llitera de nau", "litera de nave",
       use="sleep"),
    _p("growth-vat", "tanc de cultiu", "tanque de cultivo", solid=True),
    _p("surgery-table", "taula d'operacions", "mesa de operaciones",
       solid=True),
    _p("console", "consola", "consola", wall=True, grows=True, solid=True),
    _p("helm", "pont de comandament", "puente de mando", solid=True),
    _p("pilot-seat", "seient de pilot", "asiento de piloto"),
    _p("wall-screen", "pantalla", "pantalla", wall=True, grows=True),
    _p("holo-table", "taula de llum", "mesa de luz", solid=True),
    _p("data-bank", "armari de memòria", "armario de memoria", wall=True,
       grows=True, solid=True),
    _p("locker", "taquilles", "taquillas", wall=True, grows=True,
       solid=True, use="clothes"),
    _p("exo-suit", "vestit de metall", "traje de metal", solid=True),
    _p("teleporter", "teletransportador", "teletransportador", flat=True),
    _p("gate-ring", "porta d'estels", "puerta de estrellas", grows=True),
    _p("lift", "elevador", "elevador", turns=False, flat=True),
    _p("floor-hatch", "escotilla", "escotilla", flat=True),
    _p("reactor", "reactor", "reactor", turns=False, solid=True),
    _p("energy-column", "columna d'energia", "columna de energía",
       turns=False, solid=True),
    _p("pylon", "piló", "pilón", turns=False, solid=True),
    _p("great-engine", "motor", "motor", solid=True),
    _p("generator", "generador", "generador", grows=True, solid=True),
    _p("power-cells", "piles", "pilas", wall=True, grows=True, solid=True),
    _p("junction-box", "quadre de llum", "cuadro de luz", wall=True),
    _p("tank", "dipòsit", "depósito", grows=True, solid=True),
    _p("pump", "bomba", "bomba", solid=True),
    _p("fan", "ventilador", "ventilador", turns=False, grows=False),
    _p("vent", "respirador", "respiradero", grows=True, flat=True),
    _p("light-strip", "tira de llum", "tira de luz", grows=True, flat=True),
    _p("fabricator", "fabricadora", "fabricadora", solid=True),
    _p("robot-arm", "braç mecànic", "brazo mecánico", solid=True),
    _p("drone", "dron", "dron"),
    _p("shuttle", "barca de l'aire", "barca del aire", solid=True),
    _p("broken-shuttle", "barca de l'aire partida",
       "barca del aire rota", solid=True),
    _p("turret", "torreta", "torreta", solid=True),
    _p("dish", "antena", "antena", solid=True),
    _p("force-cage", "gàbia de llum", "jaula de luz", turns=False),
    _p("glyph", "signe estrany", "signo extraño", flat=True),
    _p("pod-seed", "llavor gegant", "semilla gigante"),
    _p("metal-plate", "planxa de metall", "plancha de metal",
       turns=False, grows=True, flat=True),
    _p("wreckage", "ferralla", "chatarra"),
    _p("crack", "esquerda", "grieta", flat=True),
    _p("loose-cables", "cables solts", "cables sueltos", flat=True),
  ),
  "Marks on the map": (
    _p("arrow", "fletxa", "flecha"),
    _p("cross", "aspa", "aspa", turns=False),
  ),
}

THINGS: dict[str, Thing] = {
    t.id: t for group in _ROWS.values() for t in group}
GROUPS: dict[str, tuple[str, ...]] = {
    name: tuple(t.id for t in group) for name, group in _ROWS.items()}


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
    "hollow_log": ("fallen-tree", 2.6),
    "bones": ("bones", 1.6),
    "den_mouth": ("hole", 2.4),
}


def quarter_turns(thing: Thing, facing: str) -> int:
    """Clockwise quarter turns that make ``thing`` face ``facing``."""
    if not thing.turns or not facing:
        return 0
    return (_TURNS[facing] - _TURNS[thing.faces]) % 4
