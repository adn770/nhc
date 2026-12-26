"""Autosave/restore system using pickle + zlib compression.

Saves complete game state (all floors, entities, identification,
messages) in a compact binary format.  Atomic writes via .tmp +
os.replace prevent corruption on crash.

Autosaves are wrapped in an HMAC-SHA256 signature so
``pickle.loads`` is only ever applied to bytes this process wrote.
The key lives next to the save file (``.autosave.key``, mode
0600) and is created lazily on the first save.  Legacy unsigned
saves are rejected by default; set
``NHC_AUTOSAVE_ALLOW_LEGACY=1`` to permit a one-time migration.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import pickle
import secrets
import threading
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from nhc.core.events import (
    CreatureDied, GameWon, ItemUsed, LevelEntered, MessageEvent,
)
from nhc.entities.registry import EntityRegistry
from nhc.rules.identification import ItemKnowledge

if TYPE_CHECKING:
    from nhc.core.game import Game

logger = logging.getLogger(__name__)

_save_lock = threading.Lock()

THREAD = "autosave"      # the name of the threads that write it
_DEFAULT_DIR = Path.home() / ".nhc" / "saves"
_DEFAULT_PATH = _DEFAULT_DIR / "autosave.nhc"
AUTOSAVE_VERSION = 2

# Binary framing: signed payloads start with this 4-byte magic
# followed by a 32-byte HMAC-SHA256 digest, then the compressed
# pickle bytes.  Anything else is legacy / corrupt.
_MAGIC = b"NHC1"
_DIGEST_LEN = 32
_HEADER_LEN = len(_MAGIC) + _DIGEST_LEN

# Name of the per-save-dir HMAC key file.  Each player has its own
# key so a leak of one save does not taint others, and so the
# keys live on the same persistent volume as the saves (simplifies
# backup / migration).
_KEY_FILENAME = ".autosave.key"

# Per-process cache of loaded HMAC keys, keyed on the resolved key
# file path.  Autosave runs every few turns; re-reading 32 bytes
# from disk each time is wasted I/O, and the key never changes
# without the path itself changing.
_key_cache: dict[Path, bytes] = {}
_key_cache_lock = threading.Lock()


def _resolve(save_dir: Path | None) -> tuple[Path, Path]:
    """Return (directory, file) for the autosave location."""
    if save_dir is not None:
        return save_dir, save_dir / "autosave.nhc"
    return _DEFAULT_DIR, _DEFAULT_PATH


def place_save_dir(place: Path, base: Path | None = None) -> Path:
    """Where the game of an authored place is saved.

    Apart from the player's other game, which would otherwise be
    resumed instead of the place, and then overwritten by it.
    """
    return (base or _DEFAULT_DIR) / "places" / Path(place).stem


def _key_path(save_dir: Path | None) -> Path:
    """Return the path of the HMAC key file for *save_dir*."""
    dir_, _ = _resolve(save_dir)
    return dir_ / _KEY_FILENAME


def _load_or_create_key(save_dir: Path | None) -> bytes:
    """Read the HMAC key for *save_dir*, creating it if missing.

    The key file is 32 random bytes written with mode 0600 and an
    atomic replace so interrupted writes never leave a partial
    key on disk.  The result is cached per-path for the life of
    the process so the autosave hot path does not re-read the key
    on every turn.
    """
    path = _key_path(save_dir)
    with _key_cache_lock:
        cached = _key_cache.get(path)
        if cached is not None:
            return cached
    try:
        key = path.read_bytes()
    except FileNotFoundError:
        key = b""
    if len(key) == _DIGEST_LEN:
        with _key_cache_lock:
            _key_cache[path] = key
        return key
    if key:
        logger.warning(
            "Autosave key %s has unexpected length %d — "
            "generating a fresh key; any existing save will be "
            "unreadable and removed.",
            path, len(key),
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    new_key = secrets.token_bytes(_DIGEST_LEN)
    tmp = path.with_suffix(path.suffix + ".tmp")
    # Use os.open so we can set permissions before any bytes land
    # on disk (write_bytes would briefly leave a world-readable
    # file).
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(str(tmp), flags, 0o600)
    try:
        os.write(fd, new_key)
    finally:
        os.close(fd)
    os.replace(str(tmp), str(path))
    with _key_cache_lock:
        _key_cache[path] = new_key
    return new_key


def _sign(key: bytes, compressed: bytes) -> bytes:
    """Prepend the magic + HMAC-SHA256 digest to *compressed*."""
    digest = hmac.new(key, compressed, "sha256").digest()
    return _MAGIC + digest + compressed


def _verify_and_strip(key: bytes, blob: bytes) -> bytes | None:
    """Return the compressed payload if *blob* is a valid signed
    save, ``None`` if *blob* is not in the signed format.

    Raises :class:`ValueError` on signature mismatch — the caller
    is responsible for deleting corrupt/tampered files.
    """
    if not blob.startswith(_MAGIC):
        return None
    if len(blob) < _HEADER_LEN:
        raise ValueError("autosave too short to be valid")
    digest = blob[len(_MAGIC):_HEADER_LEN]
    compressed = blob[_HEADER_LEN:]
    expected = hmac.new(key, compressed, "sha256").digest()
    if not hmac.compare_digest(digest, expected):
        raise ValueError("autosave signature mismatch")
    return compressed


def _legacy_loads_allowed() -> bool:
    """Return True if legacy (unsigned) autosaves may be loaded.

    Defaults to False.  Operators can flip this once during the
    migration window from the unsigned format.
    """
    value = os.environ.get("NHC_AUTOSAVE_ALLOW_LEGACY", "").strip()
    return value.lower() in {"1", "true", "yes"}


def read_autosave_payload(path: Path) -> dict[str, Any] | None:
    """Decompress and unpickle an autosave file for inspection.

    Verifies the HMAC signature when a key file sits next to the
    save (the normal case for saves produced after the signing
    rollout).  Returns ``None`` for missing files, signature
    mismatches, or legacy-format saves the current environment
    is not allowed to read.

    This is the forensic entry point for the debug tooling; game
    code should keep using :func:`auto_restore` which performs a
    full restore cycle and deletes tampered files.
    """
    if not path.exists():
        return None
    raw = path.read_bytes()
    save_dir = path.parent
    if (save_dir / _KEY_FILENAME).exists():
        key = _load_or_create_key(save_dir)
        try:
            compressed = _verify_and_strip(key, raw)
        except ValueError:
            logger.warning(
                "read_autosave_payload: signature mismatch at %s",
                path,
            )
            return None
    else:
        compressed = None
    if compressed is None:
        if not _legacy_loads_allowed():
            return None
        compressed = raw
    return pickle.loads(zlib.decompress(compressed))


def has_autosave(save_dir: Path | None = None) -> bool:
    """Check if an autosave file exists."""
    _, path = _resolve(save_dir)
    return path.exists()


def delete_autosave(save_dir: Path | None = None) -> None:
    """Remove the autosave file (on death, victory, or reset).

    NIR-only: there are no floor.svg / hatch.svg sidecars to purge
    anymore — the floor is rebuilt from level state on demand.
    """
    _, path = _resolve(save_dir)
    try:
        existed = path.exists()
        path.unlink(missing_ok=True)
        logger.info("Autosave delete: existed=%s, path=%s", existed, path)
    except OSError:
        logger.error("Autosave delete FAILED", exc_info=True)


def autosave(
    game: "Game", save_dir: Path | None = None, *, blocking: bool = True,
) -> None:
    """Save complete game state to disk (fast binary format).

    The state is pickled on the calling thread: the payload holds the
    live objects of the game, which goes on changing them. Compressing
    and writing it, which is most of the work, runs in a background
    thread when *blocking* is False.
    """
    save_dir_resolved, save_path = _resolve(save_dir)
    try:
        payload = pickle.dumps(_build_payload(game), protocol=5)
        turn = game.turn
    except Exception:
        logger.error("Autosave payload build failed", exc_info=True)
        return

    def _write():
        try:
            with _save_lock:
                save_dir_resolved.mkdir(parents=True, exist_ok=True)
                key = _load_or_create_key(save_dir)
                compressed = zlib.compress(payload, level=1)
                data = _sign(key, compressed)
                tmp_path = save_path.with_suffix(".tmp")
                tmp_path.write_bytes(data)
                os.replace(str(tmp_path), str(save_path))
            logger.debug("Autosave: %d bytes, turn %d", len(data), turn)
        except Exception:
            logger.error("Autosave failed", exc_info=True)

    if blocking:
        _write()
    else:
        threading.Thread(
            target=_write, name=THREAD, daemon=True).start()


def auto_restore(game: "Game", save_dir: Path | None = None) -> bool:
    """Restore game state from autosave. Returns True if successful."""
    if not has_autosave(save_dir):
        return False

    _, save_path = _resolve(save_dir)
    try:
        raw = save_path.read_bytes()
        key = _load_or_create_key(save_dir)
        try:
            compressed = _verify_and_strip(key, raw)
        except ValueError:
            logger.error(
                "Autosave signature mismatch — refusing to load",
            )
            delete_autosave(save_dir)
            return False

        if compressed is None:
            # Legacy unsigned save — the payload is raw
            # zlib(pickle).  Never execute pickle on untrusted
            # bytes unless the operator has explicitly opted in.
            if not _legacy_loads_allowed():
                logger.error(
                    "Unsigned legacy autosave refused "
                    "(set NHC_AUTOSAVE_ALLOW_LEGACY=1 to migrate)",
                )
                delete_autosave(save_dir)
                return False
            compressed = raw
            logger.warning(
                "Loading unsigned legacy autosave — next save "
                "will be signed.",
            )

        payload = pickle.loads(zlib.decompress(compressed))

        if payload.get("version") != AUTOSAVE_VERSION:
            logger.warning("Autosave version mismatch, deleting")
            delete_autosave(save_dir)
            return False

        _restore_payload(game, payload)
        logger.info("Restored autosave: turn %d, depth %d",
                     game.turn, game.level.depth if game.level else 0)
        return True

    except Exception:
        logger.error("Autosave restore failed, deleting", exc_info=True)
        delete_autosave(save_dir)
        return False


def _build_payload(game: "Game") -> dict[str, Any]:
    """Extract complete game state into a picklable dict."""
    world = game.world

    # GC long-dead sub-hex mutation records so the player's
    # on-disk footprint stays proportional to recent activity.
    sub_cache = getattr(game, "_site_cache_manager", None)
    if sub_cache is not None:
        try:
            sub_cache.gc_old_records()
        except Exception:
            logger.warning(
                "Sub-hex mutation GC failed", exc_info=True,
            )

    return {
        "version": AUTOSAVE_VERSION,
        "seed": game.seed,
        "turn": game.turn,
        "player_id": game.player_id,
        "god_mode": game.god_mode,
        "style": game.style,

        # ECS world
        "world_next_id": world._next_id,
        "world_entities": set(world._entities),
        "world_components": {
            comp_type: dict(store)
            for comp_type, store in world._components.items()
        },

        # Current level
        "level": game.level,

        # Floor cache (all visited floors)
        "floor_cache": dict(game._floor_cache),

        # Identification state
        "knowledge_identified": set(game._knowledge.identified)
            if game._knowledge else set(),
        "knowledge_appearance": dict(game._knowledge._appearance)
            if game._knowledge else {},

        # Character sheet (for intro/narration)
        "character": game._character,

        # Messages
        "messages": list(game.renderer.messages),

        # Seen creatures
        "seen_creatures": set(game._seen_creatures),

        # Hex-mode state (absent from test FakeGames; getattr fallbacks
        # keep backward compatibility with pre-hex payloads too).
        "world": _enum_value(
            getattr(game, "world_type", None), "dungeon",
        ),
        "difficulty": _enum_value(
            getattr(game, "difficulty", None), "medium",
        ),
        "hex_world": getattr(game, "hex_world", None),
        "hex_player_position": getattr(game, "hex_player_position", None),
        # Staged Fight/Flee/Talk encounter -- survives a restart
        # mid-prompt so the player doesn't lose the choice they
        # were about to make.
        "pending_encounter": getattr(game, "pending_encounter", None),
        # In-site dispatcher state. A player mid-site (sub-hex
        # family, walled macro site, building descent, cave
        # cluster) needs every active marker that the entry
        # dispatcher set, otherwise reconnect snaps them back to
        # the macro hex / feature_cell because current_view and
        # the leave-site flow read these directly.
        "active_site_sub": getattr(game, "_active_site_sub", None),
        "active_site_macro": getattr(
            game, "_active_site_macro", None,
        ),
        "active_site": getattr(game, "_active_site", None),
        "active_descent_building": getattr(
            game, "_active_descent_building", None,
        ),
        "active_descent_return_tile": getattr(
            game, "_active_descent_return_tile", None,
        ),
        "active_cave_cluster": getattr(
            game, "_active_cave_cluster", None,
        ),
        "sub_hex_entry_tile": getattr(
            game, "_sub_hex_entry_tile", None,
        ),
        "site_cache": dict(getattr(game, "_site_cache", {}) or {}),
    }


def _enum_value(val: Any, fallback: str) -> str:
    """Enum → ``.value`` string, with None falling back to ``fallback``."""
    if val is None:
        return fallback
    return val.value if hasattr(val, "value") else str(val)


def _restore_payload(game: "Game", payload: dict[str, Any]) -> None:
    """Rebuild game state from a saved payload."""
    EntityRegistry.discover_all()

    # Core state
    game.seed = payload.get("seed", game.seed)
    game.turn = payload["turn"]
    game.player_id = payload["player_id"]
    game.god_mode = payload.get("god_mode", False)
    game.style = payload.get("style", "classic")
    game.renderer.style = game.style

    # ECS world
    world = game.world
    world._next_id = payload["world_next_id"]
    world._entities = payload["world_entities"]
    world._components = payload["world_components"]

    # Level
    game.level = payload["level"]

    # Floor cache
    game._floor_cache = payload.get("floor_cache", {})

    # IR cache: dropped on resume. The on-disk floor.nir +
    # floor.meta.json sidecar (load_ir_artefacts) is the resume
    # warm-up path for IR; the in-memory cache rebuilds lazily as
    # the .nir / .json / .png routes are hit.
    game._ir_cache = {}

    # Identification
    knowledge = ItemKnowledge.__new__(ItemKnowledge)
    knowledge.identified = payload.get("knowledge_identified", set())
    knowledge._appearance = payload.get("knowledge_appearance", {})
    game._knowledge = knowledge

    # Character sheet
    game._character = payload.get("character")

    # Messages
    game.renderer.messages = payload.get("messages", [])

    # Seen creatures
    game._seen_creatures = payload.get("seen_creatures", set())

    # Hex-mode state
    from nhc.hexcrawl.mode import Difficulty, WorldType
    game.world_type = WorldType.from_str(
        payload.get("world", "dungeon"),
    )
    game.difficulty = Difficulty.from_str(
        payload.get("difficulty", "medium"),
    )
    game.hex_world = payload.get("hex_world")
    game.hex_player_position = payload.get("hex_player_position")
    game.pending_encounter = payload.get("pending_encounter")

    # In-site dispatcher state -- absent on pre-fix payloads so
    # callers fall back to the new-Game defaults (None / empty),
    # which means an old save made outside any site restores fine.
    # ``active_site_sub`` is the M5 key; pre-M5 payloads used
    # ``active_sub_hex`` for the same data. Read either so a
    # mid-site disconnect on an old build can reconnect cleanly.
    game._active_site_sub = payload.get(
        "active_site_sub",
        payload.get("active_sub_hex"),
    )
    # M6d-3: ``_active_site_macro`` joins the dispatcher state.
    # Absent on pre-M6d-3 payloads — those couldn't have a macro
    # site cached on the manager either, so ``None`` is correct.
    game._active_site_macro = payload.get("active_site_macro")
    game._active_site = payload.get("active_site")
    game._active_descent_building = payload.get(
        "active_descent_building",
    )
    game._active_descent_return_tile = payload.get(
        "active_descent_return_tile",
    )
    game._active_cave_cluster = payload.get("active_cave_cluster")
    game._sub_hex_entry_tile = payload.get("sub_hex_entry_tile")
    game._site_cache = payload.get("site_cache", {})

    # Resubscribe event handlers (they're method refs, not persisted)
    game.event_bus.subscribe(MessageEvent, game._on_message)
    game.event_bus.subscribe(GameWon, game._on_game_won)
    game.event_bus.subscribe(CreatureDied, game._on_creature_died)
    game.event_bus.subscribe(LevelEntered, game._on_level_entered)
    game.event_bus.subscribe(ItemUsed, game._on_item_used)

    # Recompute FOV
    game._update_fov()

    # Initialize renderer
    game.renderer.initialize()
    game.running = True


# ── SVG cache ───────────────────────────────────────────────



# ── IR artefact cache (Phase 2.3) ───────────────────────────


@dataclass
class IRArtefacts:
    """Per-floor IR-derived artefacts, paired with the schema version
    that produced them.

    The IR FlatBuffer (``nir``) is the source of truth; ``ir_json``
    (canonical dump) and ``png`` (rasterised) are derived from it
    and lazy-populated on the first ``.json`` / ``.png`` route hit.
    The ``major`` / ``minor`` pair stamps the IR schema version, so
    ``load_ir_artefacts`` can reject a stale on-disk cache after a
    schema bump and force the bootstrap to re-render. See the
    "Schema-evolution discipline" section of
    plans/nhc_ir_migration_plan.md.
    """

    nir: bytes
    major: int
    minor: int
    ir_json: str | None = None
    png: bytes | None = None
    # The floor it is of (``Game.current_location_id``).
    floor: str = ""


def save_ir_artefacts(
    entry: IRArtefacts, save_dir: Path | None = None,
) -> None:
    """Persist *entry* alongside the autosave directory.

    Writes ``floor.nir`` (always), plus ``floor.ir.json`` and
    ``floor.png`` when those derived artefacts are present, and a
    ``floor.meta.json`` sidecar carrying the schema version pair.
    A previous ``floor.png`` is unlinked when the new entry has no
    PNG so a stale rasterisation never ships under a fresh IR.
    """
    d, _ = _resolve(save_dir)
    d.mkdir(parents=True, exist_ok=True)
    try:
        (d / "floor.nir").write_bytes(entry.nir)
        if entry.ir_json is not None:
            (d / "floor.ir.json").write_text(
                entry.ir_json, encoding="utf-8",
            )
        else:
            _unlink_if_exists(d / "floor.ir.json")
        if entry.png is not None:
            (d / "floor.png").write_bytes(entry.png)
        else:
            _unlink_if_exists(d / "floor.png")
        (d / "floor.meta.json").write_text(
            json.dumps(
                {"major": entry.major, "minor": entry.minor,
                 "floor": entry.floor},
            ),
            encoding="utf-8",
        )
        logger.debug(
            "IR cache saved: nir=%d ir_json=%s png=%s schema=%d.%d",
            len(entry.nir),
            len(entry.ir_json) if entry.ir_json is not None else None,
            len(entry.png) if entry.png is not None else None,
            entry.major, entry.minor,
        )
    except Exception:
        logger.error("IR cache save failed", exc_info=True)


def load_ir_artefacts(
    save_dir: Path | None = None, floor: str | None = None,
) -> IRArtefacts | None:
    """Load IR artefacts persisted by :func:`save_ir_artefacts`.

    Returns ``None`` when any required file is absent, when the meta
    sidecar is malformed, or when the on-disk schema doesn't match
    the running ``ir_emitter`` constants — a schema mismatch means
    the cached buffer was emitted by a different version of the
    code and may carry ops or fields the running build doesn't
    handle, so a re-render is the only safe path.

    With *floor*, what was saved must be of that floor: going back to
    one already drawn, or opening a chest, leaves an older drawing on
    disk than the floor in play.
    """
    d, _ = _resolve(save_dir)
    nir_path = d / "floor.nir"
    meta_path = d / "floor.meta.json"
    if not (nir_path.exists() and meta_path.exists()):
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        major = int(meta["major"])
        minor = int(meta["minor"])
    except Exception:
        logger.warning("IR cache meta corrupted at %s", meta_path)
        return None
    if floor is not None and meta.get("floor") != floor:
        logger.info("IR cache is of another floor: %s", meta.get("floor"))
        return None
    # Imported here so the autosave module stays importable in
    # bootstrap contexts where the rendering subsystem isn't ready.
    from nhc.rendering.ir_emitter import SCHEMA_MAJOR, SCHEMA_MINOR
    if major != SCHEMA_MAJOR or minor != SCHEMA_MINOR:
        logger.info(
            "IR cache schema mismatch: disk=%d.%d running=%d.%d",
            major, minor, SCHEMA_MAJOR, SCHEMA_MINOR,
        )
        return None
    try:
        nir = nir_path.read_bytes()
        ir_json = None
        ir_json_path = d / "floor.ir.json"
        if ir_json_path.exists():
            ir_json = ir_json_path.read_text(encoding="utf-8")
        png = None
        png_path = d / "floor.png"
        if png_path.exists():
            png = png_path.read_bytes()
        logger.debug(
            "IR cache loaded: nir=%d ir_json=%s png=%s schema=%d.%d",
            len(nir),
            len(ir_json) if ir_json is not None else None,
            len(png) if png is not None else None,
            major, minor,
        )
        return IRArtefacts(
            nir=nir, major=major, minor=minor,
            ir_json=ir_json, png=png, floor=meta.get("floor", ""),
        )
    except Exception:
        logger.error("IR cache load failed", exc_info=True)
        return None


def _unlink_if_exists(p: Path) -> None:
    try:
        p.unlink()
    except FileNotFoundError:
        pass
