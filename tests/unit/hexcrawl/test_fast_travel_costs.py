"""Hours across a flower, against every path there is a search for."""

from __future__ import annotations

import random
from types import SimpleNamespace

from nhc.hexcrawl._flowers import (
    EDGE_TO_RING2, FLOWER_COORDS, _flower_astar, compute_fast_travel_costs,
)


def test_they_are_those_of_the_cheapest_path():
    rng = random.Random(4)
    for _ in range(20):
        cells = {c: SimpleNamespace(
            move_cost_hours=rng.choice((1.0, 1.5, 2.0, 3.0, 99.0)))
            for c in FLOWER_COORDS}
        hours = compute_fast_travel_costs(cells)
        assert len(hours) == 30
        for (entry, out), cost in hours.items():
            assert cost == min(
                sum(cells[c].move_cost_hours for c in _flower_astar(
                    cells, start, goal,
                    lambda _, to: cells[to].move_cost_hours))
                for start in EDGE_TO_RING2[entry]
                for goal in EDGE_TO_RING2[out])
