from random import Random

import pytest

from engine.grid import lay_out_grid
from engine.slots import build_crossings, enumerate_slots
from engine.types import Grid


def grid_from_text(rows: list[str]) -> Grid:
    n = len(rows)
    assert all(len(r) == n for r in rows), "fixture must be square"
    black = tuple(tuple(ch == "#" for ch in row) for row in rows)
    return Grid(size=n, black=black)


def test_corner_blacked_5x5() -> None:
    # Two black corners (rotationally symmetric).
    grid = grid_from_text(
        [
            "#....",
            ".....",
            ".....",
            ".....",
            "....#",
        ]
    )
    slots = enumerate_slots(grid)
    summary = [(s.number, s.direction, s.row, s.col, s.length) for s in slots]

    # Expected: numbering as worked out by hand.
    assert summary == [
        (1, "across", 0, 1, 4),
        (1, "down", 0, 1, 5),
        (2, "down", 0, 2, 5),
        (3, "down", 0, 3, 5),
        (4, "down", 0, 4, 4),
        (5, "across", 1, 0, 5),
        (5, "down", 1, 0, 4),
        (6, "across", 2, 0, 5),
        (7, "across", 3, 0, 5),
        (8, "across", 4, 0, 4),
    ]
    # Ids are 0..N-1 in the returned order.
    assert [s.id for s in slots] == list(range(len(slots)))


def test_all_white_5x5() -> None:
    grid = grid_from_text(["....." for _ in range(5)])
    slots = enumerate_slots(grid)

    # 5 across (rows) + 5 down (cols) = 10 slots.
    assert len(slots) == 10

    # Numbers: (0,0) starts 1A and 1D; (0,1)..(0,4) start 2D..5D; (1,0)..(4,0) start 6A..9A.
    by_num_dir = {(s.number, s.direction): (s.row, s.col, s.length) for s in slots}
    assert by_num_dir[(1, "across")] == (0, 0, 5)
    assert by_num_dir[(1, "down")] == (0, 0, 5)
    assert by_num_dir[(2, "down")] == (0, 1, 5)
    assert by_num_dir[(3, "down")] == (0, 2, 5)
    assert by_num_dir[(4, "down")] == (0, 3, 5)
    assert by_num_dir[(5, "down")] == (0, 4, 5)
    assert by_num_dir[(6, "across")] == (1, 0, 5)
    assert by_num_dir[(7, "across")] == (2, 0, 5)
    assert by_num_dir[(8, "across")] == (3, 0, 5)
    assert by_num_dir[(9, "across")] == (4, 0, 5)


def test_short_runs_filtered() -> None:
    # Manually craft a grid with a 2-letter white run; enumerate_slots must drop it.
    # Row 0: WW#WWWW   (2-letter run on the left, 4-letter run on the right)
    # We need a 7x7 to make the symmetric mirror clean; let's just use 7x7 fully.
    grid = grid_from_text(
        [
            "..#....",
            ".......",
            ".......",
            ".......",
            ".......",
            ".......",
            "....#..",
        ]
    )
    slots = enumerate_slots(grid)
    # Row 0 has two runs: length 2 (cols 0-1) and length 4 (cols 3-6). Only the 4 is a slot.
    row0_across = [s for s in slots if s.direction == "across" and s.row == 0]
    assert len(row0_across) == 1
    assert row0_across[0].length == 4
    assert row0_across[0].col == 3


def test_crossings_consistency() -> None:
    grid = lay_out_grid(11, 0.18, Random(3))
    slots = enumerate_slots(grid)
    crossings = build_crossings(slots, grid.size)
    by_id = {s.id: s for s in slots}

    # Every cell in a slot should resolve via crossings back to that slot.
    for s in slots:
        for cell in s.cells:
            a, d = crossings[cell]
            target = a if s.direction == "across" else d
            assert target == s.id, (
                f"cell {cell} in slot {s.id} ({s.direction}) does not resolve back"
            )

    # And: every white cell on the grid appears in crossings.
    for r in range(grid.size):
        for c in range(grid.size):
            if grid.is_black(r, c):
                assert (r, c) not in crossings
            else:
                # white cell — must be in at least one slot of length >= 3 in some
                # direction (Phase 3 invariants guarantee min-run >= 3).
                assert (r, c) in crossings
                a, d = crossings[(r, c)]
                if a is not None:
                    assert by_id[a].direction == "across"
                if d is not None:
                    assert by_id[d].direction == "down"


@pytest.mark.parametrize("size", [7, 11, 15])
@pytest.mark.parametrize("pct_dark", [0.12, 0.20, 0.30])
def test_invariants_on_random_grids(size: int, pct_dark: float) -> None:
    for seed in range(5):
        grid = lay_out_grid(size, pct_dark, Random(seed))
        slots = enumerate_slots(grid)

        # min length
        assert all(s.length >= 3 for s in slots)

        # slots only cover white cells
        for s in slots:
            for r, c in s.cells:
                assert not grid.is_black(r, c)

        # ids are 0..N-1
        assert [s.id for s in slots] == list(range(len(slots)))

        # numbers are strictly increasing within direction-paired ordering by number
        nums = [s.number for s in slots]
        assert nums == sorted(nums)

        # at any number, across precedes down
        for i in range(len(slots) - 1):
            if slots[i].number == slots[i + 1].number:
                assert slots[i].direction == "across"
                assert slots[i + 1].direction == "down"
