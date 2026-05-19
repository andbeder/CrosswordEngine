"""Constructive randomized black-square layout.

Builds a `size x size` grid with 180-degree rotational symmetry, where every
maximal horizontal/vertical run of white squares is either length 0 or >= 3,
and the white region is 4-connected.
"""

from __future__ import annotations

from collections import deque
from random import Random

from .types import Grid

MIN_WORD_LEN = 3


def lay_out_grid(size: int, pct_dark: float, rng: Random) -> Grid:
    if size < 5:
        raise ValueError(f"size must be >= 5, got {size}")
    if not 0.0 <= pct_dark <= 1.0:
        raise ValueError(f"pct_dark must be in [0,1], got {pct_dark}")

    target = round(size * size * pct_dark)
    pairs = _symmetric_pairs(size)
    rng.shuffle(pairs)

    black = [[False] * size for _ in range(size)]
    n_black = 0

    for pair in pairs:
        if n_black >= target:
            break
        to_add = [(r, c) for (r, c) in pair if not black[r][c]]
        if not to_add:
            continue
        for r, c in to_add:
            black[r][c] = True
        if _is_valid(black, size):
            n_black += len(to_add)
        else:
            for r, c in to_add:
                black[r][c] = False

    return Grid(size=size, black=tuple(tuple(row) for row in black))


def _symmetric_pairs(size: int) -> list[tuple[tuple[int, int], ...]]:
    """All 180-rotational pairs; the center cell of an odd grid is a singleton."""
    pairs: list[tuple[tuple[int, int], ...]] = []
    seen: set[frozenset[tuple[int, int]]] = set()
    for r in range(size):
        for c in range(size):
            mirror = (size - 1 - r, size - 1 - c)
            key = frozenset({(r, c), mirror})
            if key in seen:
                continue
            seen.add(key)
            if mirror == (r, c):
                pairs.append(((r, c),))
            else:
                pairs.append(((r, c), mirror))
    return pairs


def _is_valid(black: list[list[bool]], size: int) -> bool:
    return _min_run_ok(black, size) and _connected(black, size)


def _min_run_ok(black: list[list[bool]], size: int) -> bool:
    # rows
    for r in range(size):
        run = 0
        for c in range(size):
            if black[r][c]:
                if 0 < run < MIN_WORD_LEN:
                    return False
                run = 0
            else:
                run += 1
        if 0 < run < MIN_WORD_LEN:
            return False
    # cols
    for c in range(size):
        run = 0
        for r in range(size):
            if black[r][c]:
                if 0 < run < MIN_WORD_LEN:
                    return False
                run = 0
            else:
                run += 1
        if 0 < run < MIN_WORD_LEN:
            return False
    return True


def _connected(black: list[list[bool]], size: int) -> bool:
    start: tuple[int, int] | None = None
    total_white = 0
    for r in range(size):
        for c in range(size):
            if not black[r][c]:
                total_white += 1
                if start is None:
                    start = (r, c)
    if start is None:
        return True  # all-black grid is vacuously connected

    seen = {start}
    queue: deque[tuple[int, int]] = deque([start])
    while queue:
        r, c = queue.popleft()
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < size and 0 <= nc < size and not black[nr][nc] and (nr, nc) not in seen:
                seen.add((nr, nc))
                queue.append((nr, nc))
    return len(seen) == total_white
