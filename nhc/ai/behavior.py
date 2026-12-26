"""Creature AI behavior: decide what action to take each turn."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

logger = logging.getLogger(__name__)

from nhc.ai.pathfinding import astar
from nhc.ai.retreat import best_retreat_step
from nhc.ai.tactics import morale_check
from nhc.entities.components import (
    AI,
    CharmSong,
    DeathWail,
    FearAura,
    Position,
    StatusEffect,
)
from nhc.core.actions._helpers import _msg, has_ring_effect
from nhc.utils.rng import d20, get_rng
from nhc.utils.spatial import adjacent, chebyshev

if TYPE_CHECKING:
    from nhc.core.actions import Action
    from nhc.core.ecs import EntityId, World
    from nhc.dungeon.model import Level


# Factions whose creatures can open closed doors
HUMANOID_FACTIONS: frozenset[str] = frozenset({
    "goblinoid", "human", "humanoid", "giant", "gnoll", "undead",
})

# AI behaviors classified as "peaceful" for the attack-confirmation
# prompt. A melee bump directed at a creature in this set opens a
# confirmation dialog on the first strike — so the player can't
# accidentally cut down villagers, shopkeepers, or disguised
# pickpockets on the way through a crowded street.
PEACEFUL_BEHAVIORS: frozenset[str] = frozenset({
    "idle", "errand", "thief", "patrol",
})

# Maximum chase distance per behavior type
SHOOTS_AT = 0.5         # how often an archer shoots rather than come nearer
NOISE_STEPS = 1500      # how far afield to look for a way to a noise

CHASE_RADIUS: dict[str, int] = {
    "aggressive_melee": 8,
    "guard": 5,
    "idle": 0,
    "shrieker": 5,  # detection range; shrieker never moves
    "errand": 0,    # town villagers never chase
    "thief": 0,     # pickpockets wander + lift; never combat
    "patrol": 0,    # guards/crier walk routes; never hunt the player
}

# Tile features an errand NPC will not step onto. Door tiles
# trigger interior teleport on entry, which would whisk a villager
# into a building off-screen; keeping them on the surface means the
# player reliably sees the crowd.
_ERRAND_BLOCKING_FEATURES: frozenset[str] = frozenset({
    "door_closed", "door_open", "door_locked", "door_secret",
    "stairs_up", "stairs_down",
})

# How long an errand NPC lingers at its destination before picking
# the next one. Roughly "visiting a shop / chatting at a stall".
_ERRAND_IDLE_TURNS_RANGE = (3, 8)


def _find_attack_targets(
    entity_id: int,
    world: "World",
    pos: "Position",
    player_id: int,
) -> list[int]:
    """Find adjacent entities this creature can attack.

    Returns player and/or hired henchmen that are adjacent,
    sorted by distance (nearest first, random on tie).
    """
    targets: list[int] = []

    # Check player
    player_pos = world.get_component(player_id, "Position")
    if player_pos and adjacent(pos.x, pos.y, player_pos.x, player_pos.y):
        targets.append(player_id)

    # Check henchmen
    for eid, hench in world.query("Henchman"):
        if not hench.hired:
            continue
        hpos = world.get_component(eid, "Position")
        if hpos and adjacent(pos.x, pos.y, hpos.x, hpos.y):
            targets.append(eid)

    # Shuffle so ties are random
    if len(targets) > 1:
        get_rng().shuffle(targets)

    return targets


def _aggressive_behavior(behavior: str) -> bool:
    """Behaviors whose creatures roll morale at all.

    Idle / shrieker / henchman creatures have their own decision
    pipelines and never enter the morale state machine.
    """
    return behavior in ("aggressive_melee", "guard")


def _decide_flee_action(
    entity_id: int,
    world: "World",
    level: "Level",
    player_id: int,
) -> "Action | None":
    """Move one tile strictly away from the player.

    Used by morale-broken creatures in the ``fleeing`` state.
    Falls back to the cornered melee swing when no retreat tile
    is available — this matches the unhired-adventurer logic
    and prevents fleeing creatures from getting stuck in place.
    """
    from nhc.core.actions import HoldAction, MeleeAttackAction, MoveAction

    pos = world.get_component(entity_id, "Position")
    player_pos = world.get_component(player_id, "Position")
    if not pos or not player_pos:
        return None

    def is_walkable(x: int, y: int) -> bool:
        tile = level.tile_at(x, y)
        if not tile or not tile.walkable:
            return False
        for eid, _, bpos in world.query("BlocksMovement", "Position"):
            if bpos.x == x and bpos.y == y and eid != entity_id:
                return False
        return True

    step = best_retreat_step(
        (pos.x, pos.y),
        (player_pos.x, player_pos.y),
        is_walkable,
    )
    if step is not None:
        return MoveAction(actor=entity_id, dx=step[0], dy=step[1])

    # Cornered: swing back if adjacent, otherwise hold and snarl.
    if adjacent(pos.x, pos.y, player_pos.x, player_pos.y):
        return MeleeAttackAction(actor=entity_id, target=player_id)
    return HoldAction(
        actor=entity_id,
        message_text=_msg("morale.cornered", world, actor=entity_id),
    )


def _errand_walkable(
    world: "World",
    level: "Level",
    x: int,
    y: int,
    entity_id: int,
) -> bool:
    """Whether an errand NPC may stand on ``(x, y)``."""
    tile = level.tile_at(x, y)
    if not tile or not tile.walkable:
        return False
    if tile.feature in _ERRAND_BLOCKING_FEATURES:
        return False
    for eid, _, bpos in world.query("BlocksMovement", "Position"):
        if bpos.x == x and bpos.y == y and eid != entity_id:
            return False
    return True


def _effective_anchor(world: "World", entity_id: int):
    """Resolve the active :class:`RoutineAnchor` for an errand NPC.

    A citizen with a ``DailyRoutine`` uses the anchor scheduled for
    the current town segment (``World.time_of_day``); when that
    segment has no entry (or the world has no town time yet) it falls
    back to the NPC's static ``Errand`` anchor. Returns ``None`` when
    the NPC has neither, i.e. it wanders freely.
    """
    from nhc.entities.components import RoutineAnchor

    routine = world.get_component(entity_id, "DailyRoutine")
    tod = getattr(world, "time_of_day", None)
    if routine is not None and tod is not None:
        scheduled = routine.anchors.get(tod)
        if scheduled is not None:
            return scheduled
    errand = world.get_component(entity_id, "Errand")
    if errand and errand.anchor_x is not None \
            and errand.anchor_y is not None:
        return RoutineAnchor(
            x=errand.anchor_x, y=errand.anchor_y,
            weight=errand.anchor_weight, despawn=False,
        )
    return None


def _pick_errand_destination(
    world: "World",
    level: "Level",
    pos: "Position",
    entity_id: int,
) -> tuple[int, int] | None:
    """Pick a fresh destination for an errand NPC.

    Order of preference:
      1. Despawn anchor (night "go home"): route to the exact anchor
         tile so the NPC leaves town on arrival.
      2. Anchor bias (if the active routine/Errand anchor's roll
         beats its ``weight``) — a street tile within 3 chebyshev of
         the anchor.
      3. Door-adjacent bias (~40%) — tiles next to a building door
         so villagers visibly gather near shops and homes.
      4. Any walkable street tile, uniform.

    The active anchor is segment-aware via :func:`_effective_anchor`.
    """
    rng = get_rng()
    eff = _effective_anchor(world, entity_id)

    if eff is not None and eff.despawn:
        # Head straight home; arrival despawns the citizen.
        return (eff.x, eff.y)

    candidates: list[tuple[int, int]] = []
    door_adjacent: list[tuple[int, int]] = []
    anchor_near: list[tuple[int, int]] = []
    anchor = (eff.x, eff.y) if eff is not None else None
    anchor_weight = eff.weight if eff is not None else 0.0

    # Iterate in world coordinates: building-floor levels are anchored
    # via origin_x / origin_y, so a raw 0-based range would fall
    # outside the grid and leave a resident with no candidates (it
    # would idle forever). ``iter_world`` yields global (x, y).
    for x, y, _tile in level.iter_world():
        if (x, y) == (pos.x, pos.y):
            continue
        if not _errand_walkable(world, level, x, y, entity_id):
            continue
        candidates.append((x, y))
        if anchor is not None:
            ax, ay = anchor
            if max(abs(x - ax), abs(y - ay)) <= 3:
                anchor_near.append((x, y))
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nx, ny = x + dx, y + dy
            ntile = level.tile_at(nx, ny)
            if ntile is None:
                continue
            feat = ntile.feature
            if feat is not None and feat.startswith("door_"):
                door_adjacent.append((x, y))
                break
    if not candidates:
        return None
    if (anchor_weight > 0.0
            and anchor_near and rng.random() < anchor_weight):
        return rng.choice(anchor_near)
    if door_adjacent and rng.random() < 0.4:
        return rng.choice(door_adjacent)
    return rng.choice(candidates)


def _decide_errand_action(
    entity_id: int,
    world: "World",
    level: "Level",
    player_id: int,
) -> "Action | None":
    """Tick an errand NPC: idle → pick target → walk one step."""
    from nhc.core.actions import HoldAction, MoveAction

    errand = world.get_component(entity_id, "Errand")
    pos = world.get_component(entity_id, "Position")
    if not errand or not pos:
        return None

    if errand.idle_turns_remaining > 0:
        errand.idle_turns_remaining -= 1
        return HoldAction(actor=entity_id)

    if errand.target_x is None or errand.target_y is None:
        target = _pick_errand_destination(
            world, level, pos, entity_id,
        )
        if target is None:
            return HoldAction(actor=entity_id)
        errand.target_x, errand.target_y = target

    target_xy = (errand.target_x, errand.target_y)
    if (pos.x, pos.y) == target_xy:
        # Reached a night "go home" anchor: leave town.
        eff = _effective_anchor(world, entity_id)
        if eff is not None and eff.despawn \
                and (pos.x, pos.y) == (eff.x, eff.y):
            world.destroy_entity(entity_id)
            return None
        lo, hi = _ERRAND_IDLE_TURNS_RANGE
        errand.idle_turns_remaining = get_rng().randint(lo, hi)
        errand.target_x = None
        errand.target_y = None
        return HoldAction(actor=entity_id)

    def is_walkable(x: int, y: int) -> bool:
        if (x, y) == target_xy:
            # Always allow the goal tile itself (blocker check
            # already ran when we picked the destination).
            tile = level.tile_at(x, y)
            if not tile or not tile.walkable:
                return False
            return tile.feature not in _ERRAND_BLOCKING_FEATURES
        return _errand_walkable(world, level, x, y, entity_id)

    edge_blocks = None
    if level.interior_edges or level.walls:
        from nhc.dungeon.edges import edge_blocks_movement

        def edge_blocks(a, b):
            return edge_blocks_movement(level, a, b)

    path = astar(
        (pos.x, pos.y), target_xy, is_walkable,
        edge_blocks=edge_blocks,
    )
    if not path:
        # Unreachable — drop the target and idle a beat so the
        # next tick rolls a fresh one.
        errand.target_x = None
        errand.target_y = None
        return HoldAction(actor=entity_id)

    nx, ny = path[0]
    return MoveAction(actor=entity_id, dx=nx - pos.x, dy=ny - pos.y)


def _decide_flee_to_edge(
    entity_id: int,
    world: "World",
    level: "Level",
    thief,
    pos: "Position",
) -> "Action | None":
    """Path one step toward the flee target, despawning on arrival.

    Fallbacks: if the target is stale or the path cannot be found,
    downgrade the thief to an errand villager so it doesn't freeze
    mid-street.
    """
    from nhc.core.actions import HoldAction, MoveAction

    tx = thief.flee_target_x
    ty = thief.flee_target_y
    if tx is None or ty is None:
        thief.fleeing = False
        return HoldAction(actor=entity_id)

    if (pos.x, pos.y) == (tx, ty):
        world.destroy_entity(entity_id)
        return None

    target_xy = (tx, ty)

    def is_walkable(x: int, y: int) -> bool:
        if (x, y) == target_xy:
            tile = level.tile_at(x, y)
            if not tile or not tile.walkable:
                return False
            return tile.feature not in _ERRAND_BLOCKING_FEATURES
        return _errand_walkable(world, level, x, y, entity_id)

    edge_blocks = None
    if level.interior_edges or level.walls:
        from nhc.dungeon.edges import edge_blocks_movement

        def edge_blocks(a, b):
            return edge_blocks_movement(level, a, b)

    path = astar(
        (pos.x, pos.y), target_xy, is_walkable,
        edge_blocks=edge_blocks,
    )
    if not path:
        # Unreachable edge (crowd, new blockers). Fall back to
        # blending so the thief doesn't lock in place.
        ai = world.get_component(entity_id, "AI")
        if ai is not None:
            ai.behavior = "errand"
        if world.has_component(entity_id, "Thief"):
            world.remove_component(entity_id, "Thief")
        return HoldAction(actor=entity_id)

    nx, ny = path[0]
    return MoveAction(actor=entity_id, dx=nx - pos.x, dy=ny - pos.y)


def _decide_thief_action(
    entity_id: int,
    world: "World",
    level: "Level",
    player_id: int,
) -> "Action | None":
    """Thief tick: wander like a villager until adjacent to the
    player, then attempt one theft per adjacency streak.

    When the thief was caught on a noticed attempt and lacked crowd
    cover, ``react_to_notice`` flips ``Thief.fleeing`` and this
    branch paths to the chosen town-edge tile, despawning on
    arrival. Cooldown lives on the ``Thief`` component:
    ``attempted_in_streak`` flips True after a theft roll fires and
    only resets when the thief breaks adjacency again.
    """
    from nhc.core.actions import PickpocketAction, player_has_stealable

    thief = world.get_component(entity_id, "Thief")
    pos = world.get_component(entity_id, "Position")
    player_pos = world.get_component(player_id, "Position")
    if not thief or not pos or not player_pos:
        return None

    if thief.fleeing:
        return _decide_flee_to_edge(
            entity_id, world, level, thief, pos,
        )

    is_adj = adjacent(pos.x, pos.y, player_pos.x, player_pos.y)

    if not is_adj:
        thief.attempted_in_streak = False
        return _decide_errand_action(
            entity_id, world, level, player_id,
        )

    if thief.attempted_in_streak:
        return _decide_errand_action(
            entity_id, world, level, player_id,
        )

    if not player_has_stealable(world, player_id):
        return _decide_errand_action(
            entity_id, world, level, player_id,
        )

    thief.attempted_in_streak = True
    return PickpocketAction(actor=entity_id, target=player_id)


# How long a patroller pauses (scanning) at a waypoint or after
# investigating a diversion before moving on.
_PATROL_PAUSE_RANGE = (1, 3)


def divert_patrol(
    world: "World", entity_id: int, x: int, y: int,
) -> None:
    """Break a patroller off its route to investigate ``(x, y)``.

    The patroller paths to the incident next tick and resumes from
    the nearest waypoint on arrival. Used by the event director when
    an incident needs the watch to converge. No-op if the entity has
    no :class:`PatrolRoute`.
    """
    route = world.get_component(entity_id, "PatrolRoute")
    if route is not None:
        route.divert_x, route.divert_y = x, y
        route.pause_remaining = 0


def _advance_cursor(route) -> int:
    """Next waypoint index, wrapping when ``loop`` is set and
    clamping to the last waypoint otherwise."""
    nxt = route.cursor + 1
    if nxt >= len(route.waypoints):
        return 0 if route.loop else len(route.waypoints) - 1
    return nxt


def _nearest_waypoint_index(route, pos) -> int:
    """Index of the waypoint closest to ``pos`` (chebyshev)."""
    best_i, best_d = 0, None
    for i, (wx, wy) in enumerate(route.waypoints):
        d = max(abs(wx - pos.x), abs(wy - pos.y))
        if best_d is None or d < best_d:
            best_i, best_d = i, d
    return best_i


def _patrol_step_toward(
    entity_id: int, world: "World", level: "Level", pos: "Position",
    target_xy: tuple[int, int],
) -> "Action | None":
    """One A* step toward ``target_xy``, or ``None`` if unreachable.

    Shares the errand walkability rules so patrollers stay on the
    surface (no stepping onto door / stair tiles that would whisk
    them off-screen)."""
    from nhc.core.actions import MoveAction

    def is_walkable(x: int, y: int) -> bool:
        if (x, y) == target_xy:
            tile = level.tile_at(x, y)
            if not tile or not tile.walkable:
                return False
            return tile.feature not in _ERRAND_BLOCKING_FEATURES
        return _errand_walkable(world, level, x, y, entity_id)

    edge_blocks = None
    if level.interior_edges or level.walls:
        from nhc.dungeon.edges import edge_blocks_movement

        def edge_blocks(a, b):
            return edge_blocks_movement(level, a, b)

    path = astar(
        (pos.x, pos.y), target_xy, is_walkable, edge_blocks=edge_blocks,
    )
    if not path:
        return None
    nx, ny = path[0]
    return MoveAction(actor=entity_id, dx=nx - pos.x, dy=ny - pos.y)


def _decide_patrol_action(
    entity_id: int,
    world: "World",
    level: "Level",
    player_id: int,
) -> "Action | None":
    """Tick a patrol NPC: investigate a diversion, else walk the
    waypoint loop, pausing a beat at each."""
    from nhc.core.actions import HoldAction

    route = world.get_component(entity_id, "PatrolRoute")
    pos = world.get_component(entity_id, "Position")
    if not route or not pos or not route.waypoints:
        return HoldAction(actor=entity_id)

    if route.pause_remaining > 0:
        route.pause_remaining -= 1
        return HoldAction(actor=entity_id)

    # Interrupt: investigate the incident, then rejoin the route.
    if route.divert_x is not None and route.divert_y is not None:
        target = (route.divert_x, route.divert_y)
        if (pos.x, pos.y) == target:
            route.divert_x = route.divert_y = None
            route.cursor = _nearest_waypoint_index(route, pos)
            lo, hi = _PATROL_PAUSE_RANGE
            route.pause_remaining = get_rng().randint(lo, hi)
            return HoldAction(actor=entity_id)
        step = _patrol_step_toward(entity_id, world, level, pos, target)
        if step is None:
            # Unreachable incident — give up and resume the route.
            route.divert_x = route.divert_y = None
            return HoldAction(actor=entity_id)
        return step

    target = route.waypoints[route.cursor]
    if (pos.x, pos.y) == target:
        route.cursor = _advance_cursor(route)
        lo, hi = _PATROL_PAUSE_RANGE
        route.pause_remaining = get_rng().randint(lo, hi)
        return HoldAction(actor=entity_id)

    step = _patrol_step_toward(entity_id, world, level, pos, target)
    if step is None:
        # Skip an unreachable waypoint so the patrol never freezes.
        route.cursor = _advance_cursor(route)
        return HoldAction(actor=entity_id)
    return step


def decide_action(
    entity_id: int,
    world: "World",
    level: "Level",
    player_id: int,
) -> "Action | None":
    """Determine what action a creature should take this turn."""
    from nhc.core.actions import (
        BansheeWailAction,
        HoldAction,
        MeleeAttackAction,
        MoveAction,
        ShootAction,
        ShriekAction,
    )
    from nhc.core.actions._hide import is_hidden, look_about

    ai = world.get_component(entity_id, "AI")
    pos = world.get_component(entity_id, "Position")
    player_pos = world.get_component(player_id, "Position")

    if not ai or not pos or not player_pos:
        return None

    # Henchman AI is handled separately
    if ai.behavior == "henchman":
        from nhc.ai.henchman_ai import decide_henchman_action
        return decide_henchman_action(
            entity_id, world, level, player_id,
        )

    # Non-combat town behavior: errand NPCs never engage the player.
    if ai.behavior == "errand":
        return _decide_errand_action(
            entity_id, world, level, player_id,
        )

    # Pickpockets wander like villagers but lift on adjacency.
    if ai.behavior == "thief":
        return _decide_thief_action(
            entity_id, world, level, player_id,
        )

    # Guards / crier walk a waypoint loop; never engage the player.
    if ai.behavior == "patrol":
        return _decide_patrol_action(
            entity_id, world, level, player_id,
        )

    # Status effects: skip turn when immobilised
    status = world.get_component(entity_id, "StatusEffect")
    if status:
        if status.paralyzed > 0:
            status.paralyzed -= 1
            return None
        if status.sleeping > 0:
            status.sleeping -= 1
            return None
        if status.webbed > 0:
            status.webbed -= 1
            return None
        if status.charmed > 0:
            status.charmed -= 1
            return None

    dist = chebyshev(pos.x, pos.y, player_pos.x, player_pos.y)
    chase_radius = CHASE_RADIUS.get(ai.behavior, 0)

    # Ring of shadows: halve all detection ranges
    if has_ring_effect(world, player_id, "shadows"):
        chase_radius = chase_radius // 2

    if chase_radius and is_hidden(world, player_id):
        return look_about(entity_id, world, level, player_id)

    # ── Morale state machine (Knave / Basic D&D 2d6 ≤ morale) ──
    # Only aggressive_melee / guard creatures roll morale; others
    # have their own pipelines (shrieker, idle, special auras).
    if _aggressive_behavior(ai.behavior) and dist <= chase_radius:
        if ai.state == "fleeing":
            return _decide_flee_action(
                entity_id, world, level, player_id,
            )
        if ai.state == "unaware":
            if morale_check(ai.morale):
                ai.state = "engaged"
                # fall through to existing chase / attack logic
            else:
                ai.state = "hesitant"
                return HoldAction(
                    actor=entity_id,
                    message_text=_msg(
                        "morale.hesitate", world, actor=entity_id,
                    ),
                )
        elif ai.state == "hesitant":
            if morale_check(ai.morale):
                ai.state = "engaged"
                # Spend this turn shouting the rally; attack
                # resumes next tick. Keeps the narration cleanly
                # attached to the transition.
                return HoldAction(
                    actor=entity_id,
                    message_text=_msg(
                        "morale.rally", world, actor=entity_id,
                    ),
                )
            # Continued hesitation: stay silent so the log does
            # not spam the player every turn.
            return HoldAction(actor=entity_id)
        # ai.state == "engaged" → fall through to chase / attack

    # Shrieker: stationary; screams when player enters detection range
    if ai.behavior == "shrieker":
        if dist <= chase_radius and not (status and status.silenced > 0):
            return ShriekAction(actor=entity_id)
        return None

    # Banshee: wail when player is in range, then also attack if adjacent
    shadows = has_ring_effect(world, player_id, "shadows")
    mute = status is not None and status.silenced > 0
    death_wail = world.get_component(entity_id, "DeathWail")
    if death_wail and not mute:
        wail_range = death_wail.radius // 2 if shadows else death_wail.radius
        if dist <= wail_range:
            return BansheeWailAction(actor=entity_id, player_id=player_id)

    # FearAura: player must save STR or be webbed (paralyzed with fear)
    fear_aura = world.get_component(entity_id, "FearAura")
    fear_range = fear_aura.radius // 2 if fear_aura and shadows else (fear_aura.radius if fear_aura else 0)
    if fear_aura and dist <= fear_range:
        p_stats = world.get_component(player_id, "Stats")
        if p_stats:
            player_status = world.get_component(player_id, "StatusEffect")
            # Only apply fear if not already paralyzed/feared
            if (player_status is None or player_status.webbed == 0) and \
               d20() + p_stats.strength < fear_aura.save_dc:
                if player_status is None:
                    world.add_component(player_id, "StatusEffect",
                                        StatusEffect(webbed=1))
                else:
                    player_status.webbed = 1

    # CharmSong: force player toward creature each turn (skip player turn)
    charm_song = world.get_component(entity_id, "CharmSong")
    charm_range = charm_song.radius // 2 if charm_song and shadows else (charm_song.radius if charm_song else 0)
    if charm_song and not mute and dist <= charm_range:
        p_stats = world.get_component(player_id, "Stats")
        if p_stats:
            player_status = world.get_component(player_id, "StatusEffect")
            if (player_status is None or player_status.charmed == 0) and \
               d20() + p_stats.wisdom < charm_song.save_dc:
                if player_status is None:
                    world.add_component(player_id, "StatusEffect",
                                        StatusEffect(charmed=2))
                else:
                    player_status.charmed = 2

    if chase_radius == 0:
        return None

    # Adjacent: attack player or henchman (pick nearest/random)
    targets = _find_attack_targets(
        entity_id, world, pos, player_id,
    )
    if targets:
        target = targets[0]
        logger.debug(
            "AI entity=%d attacks target=%d (adjacent)", entity_id, target,
        )
        return MeleeAttackAction(actor=entity_id, target=target)

    # Find nearest chase target (player or hired henchman)
    chase_target_pos = player_pos
    chase_dist = dist

    for eid, hench in world.query("Henchman"):
        if not hench.hired:
            continue
        hpos = world.get_component(eid, "Position")
        if not hpos:
            continue
        h_dist = chebyshev(pos.x, pos.y, hpos.x, hpos.y)
        if h_dist < chase_dist:
            chase_dist = h_dist
            chase_target_pos = hpos

    shoots = world.get_component(entity_id, "Shoots")
    if shoots is not None and shoots.shots > 0:
        at = level.tile_at(pos.x, pos.y)
        if (dist <= min(shoots.reach, chase_radius) and at and at.visible
                and get_rng().random() < SHOOTS_AT):
            return ShootAction(actor=entity_id, target=player_id)

    # Within chase range: pathfind toward nearest target, or else
    # go and see what made a noise.
    here = level.tile_at(pos.x, pos.y)
    if ai.heard is not None and (
            (chase_dist <= chase_radius and here and here.visible)
            or chebyshev(pos.x, pos.y, *ai.heard) <= 1):
        ai.heard = None
    if chase_dist <= chase_radius or ai.heard is not None:
        can_open_doors = ai.faction in HUMANOID_FACTIONS

        target_xy = ai.heard or (chase_target_pos.x, chase_target_pos.y)

        def is_open(x: int, y: int) -> bool:
            tile = level.tile_at(x, y)
            if not tile or not tile.walkable:
                return False
            # Non-humanoids cannot path through closed/locked doors
            if (not can_open_doors
                    and tile.feature in ("door_closed", "door_locked")):
                return False
            return True

        def is_walkable(x: int, y: int) -> bool:
            if not is_open(x, y):
                return False
            # Don't walk through other creatures (except target)
            if (x, y) == target_xy:
                return True
            for eid, _, bpos in world.query("BlocksMovement", "Position"):
                if bpos.x == x and bpos.y == y and eid != entity_id:
                    return False
            return True

        edge_blocks = None
        if level.interior_edges or level.walls:
            from nhc.dungeon.edges import edge_blocks_movement

            def edge_blocks(a, b):
                return edge_blocks_movement(level, a, b)

        path = astar(
            (pos.x, pos.y), target_xy, is_walkable,
            edge_blocks=edge_blocks,
            max_steps=NOISE_STEPS if ai.heard else 200,
        )
        if path:
            nx, ny = path[0]
            dx = nx - pos.x
            dy = ny - pos.y
            return MoveAction(actor=entity_id, dx=dx, dy=dy)
        # Somebody in the way will move on; a wall will not.
        if ai.heard is not None and not astar(
                (pos.x, pos.y), target_xy, is_open,
                edge_blocks=edge_blocks, max_steps=NOISE_STEPS):
            ai.heard = None

    return None
