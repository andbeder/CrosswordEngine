"""Slot enumeration and crossing-cell index for a fixed grid layout."""

from __future__ import annotations

from dataclasses import replace

from .grid import MIN_WORD_LEN
from .types import Grid, Slot


def enumerate_slots(grid: Grid) -> list[Slot]:
    """Return all across and down slots in standard crossword numbering order.

    Slots are ordered by their crossword number; if a cell starts both an
    across and down slot, the across slot precedes the down slot at that
    number.
    """
    across = _find_runs(grid, vertical=False)
    down = _find_runs(grid, vertical=True)

    starts_across: dict[tuple[int, int], int] = {(s.row, s.col): s.id for s in across}
    starts_down: dict[tuple[int, int], int] = {(s.row, s.col): s.id for s in down}

    n = grid.size
    numbered_across: dict[int, int] = {}
    numbered_down: dict[int, int] = {}
    number = 0
    for r in range(n):
        for c in range(n):
            if grid.is_black(r, c):
                continue
            a = starts_across.get((r, c))
            d = starts_down.get((r, c))
            if a is None and d is None:
                continue
            number += 1
            if a is not None:
                numbered_across[a] = number
            if d is not None:
                numbered_down[d] = number

    finalized: list[Slot] = []
    for s in across:
        finalized.append(replace(s, number=numbered_across[s.id]))
    for s in down:
        finalized.append(replace(s, number=numbered_down[s.id]))

    finalized.sort(key=lambda s: (s.number, 0 if s.direction == "across" else 1))

    return [replace(s, id=i) for i, s in enumerate(finalized)]


def build_crossings(
    slots: list[Slot],
    size: int,
) -> dict[tuple[int, int], tuple[int | None, int | None]]:
    """Map each white cell to (across_slot_id, down_slot_id). Either may be None."""
    across_at: dict[tuple[int, int], int] = {}
    down_at: dict[tuple[int, int], int] = {}
    for s in slots:
        target = across_at if s.direction == "across" else down_at
        for cell in s.cells:
            target[cell] = s.id

    crossings: dict[tuple[int, int], tuple[int | None, int | None]] = {}
    for r in range(size):
        for c in range(size):
            a = across_at.get((r, c))
            d = down_at.get((r, c))
            if a is None and d is None:
                continue
            crossings[(r, c)] = (a, d)
    return crossings


def _find_runs(grid: Grid, vertical: bool) -> list[Slot]:
    n = grid.size
    direction = "down" if vertical else "across"
    runs: list[Slot] = []
    for outer in range(n):
        inner = 0
        while inner < n:
            r, c = (inner, outer) if vertical else (outer, inner)
            if grid.is_black(r, c):
                inner += 1
                continue
            start = inner
            while inner < n:
                r, c = (inner, outer) if vertical else (outer, inner)
                if grid.is_black(r, c):
                    break
                inner += 1
            length = inner - start
            if length < MIN_WORD_LEN:
                continue
            if vertical:
                row, col = start, outer
                cells = tuple((start + i, outer) for i in range(length))
            else:
                row, col = outer, start
                cells = tuple((outer, start + i) for i in range(length))
            runs.append(
                Slot(
                    id=len(runs),
                    number=0,
                    direction=direction,
                    row=row,
                    col=col,
                    length=length,
                    cells=cells,
                )
            )
    return runs
