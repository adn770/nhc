"""Play at random, to find what crashes or never ends.

Each seed is a game of its own, played by somebody who walks, searches,
bumps into everything and chooses at random from every menu::

    .venv/bin/python scripts/random_play.py 1 5
    .venv/bin/python scripts/random_play.py 1 5 --dungeon

The first walks the land and explores the sites of its flowers. With
``--dungeon`` the player goes down from floor to floor, with as many
special rooms as fit, and stands in each of them. A crash is told with
its seed and its traceback; a game that hangs, with where it was.
"""

from __future__ import annotations

import argparse
import asyncio
import faulthandler
import random
import sys
import tempfile
import threading
import traceback
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import nhc.core.game as game_module
from nhc.core.autosave import THREAD
from nhc.entities.registry import EntityRegistry
from nhc.hexcrawl.mode import GameMode
from nhc.i18n import init as i18n_init

SIDES = [(0, 1), (1, 0), (-1, 0), (0, -1), (1, -1), (-1, 1)]
# How long to stay in a site of the land, and in a special room.
SITE_TURNS, ROOM_TURNS = 90, 25


@dataclass
class Played:
    """What came of one game."""

    seed: int
    error: str = ""
    views: Counter = field(default_factory=Counter)
    rooms: Counter = field(default_factory=Counter)
    said: Counter = field(default_factory=Counter)


class Wanderer:
    """A client that plays the land at random."""

    game_mode = "classic"
    edge_doors = False

    def __init__(self, seed: int, turns: int, lang: str = "ca") -> None:
        self.lang = lang
        self.dice = random.Random(seed)
        self.left = turns
        self.game = None
        self.messages: list[str] = []       # which autosave keeps
        self.played = Played(seed)
        self.heading = (0, 1)
        self.stayed = 0

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *_a, **_kw: None

    def add_message(self, text: str, *_a, **_kw) -> None:
        self.played.said[text] += 1
        self.messages = [*self.messages[-49:], text]

    def show_selection_menu(self, _title, options, *_a, **_kw):
        # Or close it: some menus stay open until one does.
        return self.dice.choice([None, *(o[0] for o in options or ())])

    async def get_input(self):
        self.left -= 1
        if self.left <= 0:
            return ("disconnect", None)
        health = self.game.world.get_component(self.game.player_id, "Health")
        if health:
            health.current = health.maximum = 900
        self.played.views[self.game.current_view()] += 1
        return self.turn()

    def turn(self) -> tuple:
        game, dice = self.game, self.dice
        if game.level is not None:
            self.stayed += 1
            if self.stayed > SITE_TURNS:
                game._exit_to_overland_sync()
                return ("wait", None)
            return self.wander()
        self.stayed = 0
        if game.hex_world.exploring_hex is None:
            return dice.choice([
                ("hex_explore", None), ("hex_step", dice.choice(SIDES))])
        return dice.choice([
            ("hex_enter", None), ("hex_enter", None),
            ("flower_search", None), ("flower_forage", None),
            ("flower_step", dice.choice(SIDES))])

    def wander(self) -> tuple:
        dice = self.dice
        if dice.random() < 0.3:
            self.heading = (dice.choice((-1, 0, 1)), dice.choice((-1, 0, 1)))
        what = dice.random()
        if what < 0.25:
            return ("search", None)
        if what < 0.32:
            return ("pickup", None)
        return ("move", self.heading)


class Delver(Wanderer):
    """One that stands in each special room, and goes down."""

    level = None

    def turn(self) -> tuple:
        level = self.game.level
        at = self.game.world.get_component(self.game.player_id, "Position")
        if level is not self.level:
            self.level, self.stayed = level, 0
        special = [r for r in level.rooms if "special" in r.tags]
        n, just_come = divmod(self.stayed, ROOM_TURNS)
        self.stayed += 1
        if n < len(special) and just_come == 0:
            free = [s for s in sorted(special[n].floor_tiles())
                    if level.tile_at(*s).walkable]
            at.x, at.y = self.dice.choice(free)
            self.played.rooms[special[n].tags[1]] += 1
        elif n >= len(special):
            down = next(((x, y) for x, y, tile in level.iter_world()
                         if tile.feature == "stairs_down"), None)
            if down:
                at.x, at.y = down
                return ("descend", None)
        return self.wander()


def play(seed: int, turns: int, *, dungeon: bool = False, lang: str = "ca",
         patience: float = 0) -> Played:
    """One game. After ``patience`` seconds a hung one ends the process
    and tells where it was."""
    i18n_init(lang)
    EntityRegistry.discover_all()
    mode = GameMode.DUNGEON_EASY if dungeon else GameMode.HEX_EASY
    client = (Delver if dungeon else Wanderer)(seed, turns, lang)
    share = game_module.SPECIAL_ROOM_SHARE
    if patience:
        print(f"seed {seed}", flush=True)
        faulthandler.dump_traceback_later(patience, exit=True)
    with tempfile.TemporaryDirectory() as saves:
        try:
            if dungeon:
                game_module.SPECIAL_ROOM_SHARE = 1.0
            client.game = game_module.Game(
                client=client, backend=None, style="classic",
                world_type=mode.world_type, difficulty=mode.difficulty,
                save_dir=Path(saves), seed=seed)
            client.game.initialize(generate=dungeon)
            asyncio.run(client.game.run())
        except Exception:
            client.played.error = traceback.format_exc()
        finally:
            game_module.SPECIAL_ROOM_SHARE = share
            if patience:
                faulthandler.cancel_dump_traceback_later()
            # The last save may still be on its way to the folder.
            for thread in threading.enumerate():
                if thread.name == THREAD:
                    thread.join()
    return client.played


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="random_play", description=__doc__.split("\n")[0])
    parser.add_argument("first", type=int, help="the first seed")
    parser.add_argument("end", type=int, help="the seed to stop before")
    parser.add_argument("--dungeon", action="store_true")
    parser.add_argument("--turns", type=int, default=800)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--lang", default="ca")
    parser.add_argument("--patience", type=float, default=120,
                        help="seconds a game may take")
    parser.add_argument("--said", action="store_true",
                        help="list all the messages seen")
    args = parser.parse_args(argv)
    if args.end <= args.first:
        parser.error("the seeds are FIRST up to, not including, END")
    how = {"dungeon": args.dungeon, "lang": args.lang}
    seeds = range(args.first, args.end)
    if args.jobs > 1:
        with ProcessPoolExecutor(args.jobs) as pool:
            games = [pool.submit(play, s, args.turns,
                                 patience=args.patience, **how)
                     for s in seeds]
            done = [g.result() for g in games]
    else:
        done = [play(s, args.turns, **how) for s in seeds]
    crashed = [d for d in done if d.error]
    for d in crashed:
        print(f"seed {d.seed} crashed\n{d.error}")
    views, rooms, said = (
        sum((getattr(d, what) for d in done), Counter())
        for what in ("views", "rooms", "said"))
    print(f"{len(done)} games, {len(crashed)} crashed", dict(views),
          dict(rooms) or "")
    if args.said:
        for text, n in said.most_common():
            print(n, text)
    return 1 if crashed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
