from collections import deque
from random import Random

import pytest

from engine.grid import MIN_WORD_LEN, lay_out_grid
from engine.types import Grid


def _is_symmetric(grid: Grid) -> bool:
    n = grid.size
    for r in range(n):
        for c in range(n):
            if grid.black[r][c] != grid.black[n - 1 - r][n - 1 - c]:
                return False
    return True


def _min_run_ok(grid: Grid) -> bool:
    n = grid.size
    for r in range(n):
        run = 0
        for c in range(n):
            if grid.black[r][c]:
                if 0 < run < MIN_WORD_LEN:
                    return False
                run = 0
            else:
                run += 1
        if 0 < run < MIN_WORD_LEN:
            return False
    for c in range(n):
        run = 0
        for r in range(n):
            if grid.black[r][c]:
                if 0 < run < MIN_WORD_LEN:
                    return False
                run = 0
            else:
                run += 1
        if 0 < run < MIN_WORD_LEN:
            return False
    return True


def _connected(grid: Grid) -> bool:
    n = grid.size
    whites = [(r, c) for r in range(n) for c in range(n) if not grid.black[r][c]]
    if not whites:
        return True
    seen = {whites[0]}
    q: deque[tuple[int, int]] = deque([whites[0]])
    while q:
        r, c = q.popleft()
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < n and 0 <= nc < n and not grid.black[nr][nc] and (nr, nc) not in seen:
                seen.add((nr, nc))
                q.append((nr, nc))
    return len(seen) == len(whites)


@pytest.mark.parametrize("size", [5, 7, 11, 15, 21])
@pytest.mark.parametrize("pct_dark", [0.10, 0.18, 0.25, 0.35])
def test_grid_invariants(size: int, pct_dark: float) -> None:
    for seed in range(10):
        grid = lay_out_grid(size, pct_dark, Random(seed))
        assert grid.size == size
        assert _is_symmetric(grid), f"symmetry failed at seed={seed}"
        assert _min_run_ok(grid), f"min-run failed at seed={seed}"
        assert _connected(grid), f"connectivity failed at seed={seed}"


def test_deterministic_with_seed() -> None:
    a = lay_out_grid(15, 0.18, Random(42))
    b = lay_out_grid(15, 0.18, Random(42))
    assert a.black == b.black


def test_different_seeds_produce_different_grids() -> None:
    a = lay_out_grid(15, 0.18, Random(1))
    b = lay_out_grid(15, 0.18, Random(2))
    assert a.black != b.black


def test_actual_pct_dark_within_tolerance() -> None:
    # On large enough grids with moderate density, we should hit close to target.
    grid = lay_out_grid(15, 0.18, Random(7))
    assert abs(grid.actual_pct_dark - 0.18) < 0.05


def test_zero_pct_dark_gives_all_white() -> None:
    grid = lay_out_grid(7, 0.0, Random(0))
    assert grid.n_black == 0


def test_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        lay_out_grid(3, 0.2, Random(0))
    with pytest.raises(ValueError):
        lay_out_grid(11, 1.5, Random(0))
