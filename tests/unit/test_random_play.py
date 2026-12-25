"""The random player (``scripts/random_play.py``)."""

from __future__ import annotations

import importlib.util
import logging
import sys
import threading
import time
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "random_play.py"
_SPEC = importlib.util.spec_from_file_location("random_play", _PATH)
random_play = importlib.util.module_from_spec(_SPEC)
sys.modules["random_play"] = random_play     # its dataclass looks there
_SPEC.loader.exec_module(random_play)


def test_it_wanders_the_land():
    done = random_play.play(1, 60)
    assert done.error == ""
    assert sum(done.views.values()) >= 59
    assert done.views["flower"]


def test_its_games_can_be_saved(caplog):
    caplog.set_level(logging.DEBUG, "nhc")
    random_play.play(1, 60)
    assert [r for r in caplog.records if "Autosave" in r.message]
    assert not [r.message for r in caplog.records
                if r.levelno >= logging.ERROR]


def test_it_waits_for_the_last_save(monkeypatch):
    """A save made behind one's back may start late, and the folder it
    goes to is about to be thrown away."""
    from nhc.core import autosave

    began = []

    class Late(threading.Thread):
        def run(self):
            began.append(self)
            time.sleep(0.5)
            super().run()

    monkeypatch.setattr(autosave.threading, "Thread", Late)
    random_play.play(1, 60)
    assert began and not any(thread.is_alive() for thread in began)


def test_it_goes_down_a_dungeon_from_special_room_to_special_room():
    done = random_play.play(1, 120, dungeon=True)
    assert done.error == ""
    assert done.rooms


def test_it_plays_the_same_with_the_same_seed():
    for seed in (3, 4):
        first, again = (random_play.play(seed, 150) for _ in range(2))
        assert first.said == again.said
        assert first.views == again.views


def test_it_closes_a_menu_some_time():
    """Some menus stay open until one does."""
    player = random_play.Wanderer(1, 10)
    chosen = {player.show_selection_menu("", [(1, "a"), (2, "b")])
              for _ in range(50)}
    assert chosen == {None, 1, 2}
    assert player.show_selection_menu("", []) is None


def test_a_crash_is_told_with_its_seed(monkeypatch, capsys):
    async def fall(_self):
        raise RuntimeError("the sky")

    monkeypatch.setattr(random_play.Wanderer, "get_input", fall)
    assert random_play.main(["5", "6", "--jobs", "1", "--turns", "5"]) == 1
    out = capsys.readouterr().out
    assert "seed 5" in out and "the sky" in out


def test_seeds_are_a_range():
    with pytest.raises(SystemExit):
        random_play.main(["7", "7"])
