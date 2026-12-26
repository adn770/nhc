"""Each level of a game is drawn with a seed of its own."""

import inspect

from nhc.rendering.ir_emitter import drawing_seed
from nhc.web import app


def test_the_same_level_is_always_drawn_alike_and_another_is_not():
    assert drawing_seed(7, "site_1_2") == drawing_seed(7, "site_1_2")
    seeds = {drawing_seed(7, f"site_{q}_{r}") for q in range(9)
             for r in range(9)}
    assert len(seeds) == 81
    assert drawing_seed(7, "a") != drawing_seed(8, "a")
    assert drawing_seed(None, "a") >= 0


def test_the_server_draws_with_it():
    assert "seed=drawing_seed(session.game.seed, level.id)" in (
        inspect.getsource(app))
