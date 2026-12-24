"""The automaton that shapes water and grass, against its definition."""

from __future__ import annotations

import random

import pytest

from nhc.dungeon.terrain import _cellular_automata


def _by_definition(width, height, prob, iterations, rng):
    grid = [[rng.random() < prob for _ in range(width)]
            for _ in range(height)]
    for _ in range(iterations):
        grid = [[0 < x < width - 1 and 0 < y < height - 1
                 and sum(grid[y + j][x + i] for i in (-1, 0, 1)
                         for j in (-1, 0, 1) if (i, j) != (0, 0))
                 >= (4 if grid[y][x] else 5)
                 for x in range(width)] for y in range(height)]
    return grid


@pytest.mark.parametrize("size", [(1, 1), (2, 5), (3, 3), (17, 9), (60, 30)])
@pytest.mark.parametrize("prob", [0.0, 0.35, 0.5, 0.65, 1.0])
def test_it_is_the_same_cell_for_cell(size, prob):
    for iterations in (0, 1, 4):
        ours, theirs = random.Random(5), random.Random(5)
        assert _cellular_automata(*size, prob, iterations, ours) == (
            _by_definition(*size, prob, iterations, theirs))
        assert ours.random() == theirs.random()
