"""What the weather does to whoever is out in it, turn by turn."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nhc.core.actions._death import strike_dead
from nhc.core.events import MessageEvent, VisualEffect
from nhc.dungeon.model import Decor
from nhc.entities.components import StatusEffect
from nhc.hexcrawl.weather import Weather
from nhc.i18n import t
from nhc.rules.combat import apply_damage, is_dead
from nhc.utils.rng import get_rng, roll_dice
from nhc.utils.spatial import chebyshev

if TYPE_CHECKING:
    from nhc.core.game import Game

Square = tuple[int, int]

#: In a storm, one turn in so many a tree draws the lightning.
STRIKES = 14
#: As far as this one hears it crackle, and the bolt can fall.
NEAR = 9
BOLT = "1d8+1"
#: Turns between two bites of the cold, and between two gusts of sand.
COLD, SAND = 10, 14
#: What keeps the cold away, as far as this.
FIRES = frozenset({"campfire", "hearth", "brazier"})
WARMTH = 2


def tick_sky(game: "Game") -> None:
    """Let the weather do what it does out of doors."""
    sky = game.sky()
    game.world.weather = sky.weather.value if sky else ""
    works = _WORKS.get(sky.weather) if sky else None
    if works is not None:
        works(game)
    else:
        game.drawn_bolt = None


def _here(game: "Game") -> Square:
    pos = game.world.get_component(game.player_id, "Position")
    return pos.x, pos.y


def _status(game: "Game") -> StatusEffect:
    status = game.world.get_component(game.player_id, "StatusEffect")
    if status is None:
        status = StatusEffect()
        game.world.add_component(game.player_id, "StatusEffect", status)
    return status


def _flash(game: "Game", effect: str, at: Square) -> None:
    game._on_visual_effect(VisualEffect(effect=effect, x=at[0], y=at[1]))


def _storm(game: "Game") -> None:
    """The bolt tells of itself a turn before it falls, so that one can
    step away from the tree, or leave somebody else beside it."""
    due = getattr(game, "drawn_bolt", None)
    game.drawn_bolt = None
    if due is not None and due[0] == game.level.id:
        _strike(game, due[1])
        return
    rng = get_rng()
    if rng.randrange(STRIKES):
        return
    hero = _here(game)
    trees = [(x, y) for x, y, tile in game.level.iter_world()
             if tile.feature == "tree" and tile.visible
             and chebyshev(x, y, *hero) <= NEAR]
    if not trees:
        game.renderer.add_message(t("sky.thunder"))
        return
    # The nearer of two, so that it is seldom far from the hero.
    at = min((rng.choice(trees) for _ in range(2)),
             key=lambda s: chebyshev(*s, *hero))
    game.drawn_bolt = game.level.id, at
    beside = chebyshev(*at, *hero) <= 1
    game.renderer.add_message(
        t("sky.hair_rises" if beside else "sky.tree_crackles"))
    _flash(game, "spark", at)


def _strike(game: "Game", at: Square) -> None:
    """Split a tree, and strike all that are beside it."""
    world, level = game.world, game.level
    level.tile_at(*at).feature = None
    level.decor.append(Decor("blasted-tree", *at, size=1.8))
    _flash(game, "lightning", at)
    game.renderer.add_message(t("sky.strikes"))
    for eid, health, pos in list(world.query("Health", "Position")):
        if (pos is None or pos.level_id != level.id
                or chebyshev(pos.x, pos.y, *at) > 1 or is_dead(health)):
            continue
        hurt = apply_damage(health, roll_dice(BOLT))
        hero = eid == game.player_id
        name = world.get_component(eid, "Description")
        game.renderer.add_message(
            t("sky.struck_you", damage=hurt) if hero else
            t("sky.struck", target=name.name if name else "?", damage=hurt))
        if not is_dead(health):
            continue
        if hero:
            game.killed_by = t("sky.bolt")
        else:
            events: list = []
            strike_dead(world, eid, None, events)
            for event in events:
                if isinstance(event, MessageEvent):
                    game.renderer.add_message(event.text)
    game._redraw_if_worn()


def _blizzard(game: "Game") -> None:
    """The cold bites who is far from a fire, though it never kills."""
    if game.turn % COLD or _status(game).resist_cold > 0:
        return
    hero = _here(game)
    fires = [(d.x, d.y) for d in game.level.decor if d.thing in FIRES] + [
        (x, y) for x, y, tile in game.level.iter_world()
        if tile.feature in FIRES]
    if any(chebyshev(*fire, *hero) <= WARMTH for fire in fires):
        return
    health = game.world.get_component(game.player_id, "Health")
    if health is not None and health.current > 1:
        apply_damage(health, 1)
        game.renderer.add_message(t("sky.cold_bites"))


def _dust(game: "Game") -> None:
    """Sand in the eyes, for who has no helmet to turn it."""
    equip = game.world.get_component(game.player_id, "Equipment")
    if (equip is not None and equip.helmet is not None
            or get_rng().randrange(SAND)):
        return
    status = _status(game)
    if status.blinded <= 0:
        status.blinded = 3
        game.renderer.add_message(t("sky.sand_in_eyes"))


_WORKS = {Weather.STORM: _storm, Weather.BLIZZARD: _blizzard,
          Weather.DUST: _dust}
