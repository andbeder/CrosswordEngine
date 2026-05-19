from random import Random

import pytest

from engine.dictionary import Dictionary
from engine.fill import GenerationFailed, fill
from engine.grid import lay_out_grid
from engine.slots import build_crossings, enumerate_slots
from engine.types import Grid, Word


class FakeDictionary:
    """In-memory dictionary for tests. Words are stored as Word(word, w, zipf)."""

    def __init__(self, words: list[Word]) -> None:
        self._by_length: dict[int, list[Word]] = {}
        for x in words:
            self._by_length.setdefault(len(x.word), []).append(x)

    def candidates(self, length: int) -> list[Word]:
        return list(self._by_length.get(length, []))


def grid_from_text(rows: list[str]) -> Grid:
    n = len(rows)
    black = tuple(tuple(ch == "#" for ch in row) for row in rows)
    return Grid(size=n, black=black)


def _all_w(words: list[str], w: int = 2, zipf: float = 4.0) -> list[Word]:
    return [Word(s, w, zipf) for s in words]


def _verify_fill(result, grid, slots) -> None:
    # All letters in white cells are uppercase A-Z, black cells are '#'.
    for r in range(grid.size):
        for c in range(grid.size):
            cell = result.grid[r][c]
            if grid.is_black(r, c):
                assert cell == "#"
            else:
                assert cell.isalpha() and cell.isupper()

    # Every slot is filled, the recorded word matches the grid cells, and lengths match.
    filled_by_id = {fs.slot_id: fs for fs in result.filled}
    assert set(filled_by_id) == {s.id for s in slots}
    for s in slots:
        fs = filled_by_id[s.id]
        assert len(fs.word) == s.length
        grid_word = "".join(result.grid[r][c] for r, c in s.cells)
        assert grid_word == fs.word

    # No word repeats.
    used = [fs.word for fs in result.filled]
    assert len(used) == len(set(used))

    # T = W + C, with W and C both in [1, 3].
    for fs in result.filled:
        assert 1 <= fs.word_difficulty <= 3
        assert 1 <= fs.clue_difficulty <= 3
        assert fs.target == fs.word_difficulty + fs.clue_difficulty


def test_fill_small_grid_synthetic_dictionary() -> None:
    # 5x5 grid with one black corner pair.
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
    crossings = build_crossings(slots, grid.size)

    # Hand-curated word list large enough to make the search succeed.
    words = _all_w(
        [
            "apple", "amber", "ample", "alpha", "alley",
            "bravo", "bread", "brick", "berry", "blame",
            "crane", "crime", "crepe", "crowd", "creek",
            "drape", "dream", "drink", "drone", "delta",
            "epoch", "eagle", "evict", "every", "elope",
            "frame", "fresh", "front", "fudge", "fancy",
            "grace", "grave", "grant", "green", "globe",
            "haste", "honey", "hover", "humid", "happy",
            # Also include some 4-letter words for the 4-length slots.
            "able", "acid", "alps", "atom", "amen",
            "ride", "rive", "rope", "rump", "rang",
            "side", "size", "spin", "song", "soup",
            "tide", "tone", "trim", "turn", "type",
            "near", "neon", "nice", "node", "nose",
        ]
    )
    dictionary = FakeDictionary(words)
    targets = {s.id: 4 for s in slots}  # T=4 allows W in [1,3]
    result = fill(slots, crossings, dictionary, targets, Random(0), grid.size)
    _verify_fill(result, grid, slots)


def test_failure_when_dictionary_too_small() -> None:
    grid = grid_from_text(["...", "...", "..."])  # 3x3 all-white
    slots = enumerate_slots(grid)
    crossings = build_crossings(slots, grid.size)

    # Only one 3-letter word — can't fill 6 slots (3 across + 3 down).
    dictionary = FakeDictionary([Word("cat", 2, 4.0)])
    targets = {s.id: 4 for s in slots}
    with pytest.raises(GenerationFailed):
        fill(slots, crossings, dictionary, targets, Random(0), grid.size, max_attempts=2)


def test_deterministic_with_seed() -> None:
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
    crossings = build_crossings(slots, grid.size)
    words = _all_w(
        [
            "apple", "alpha", "alley", "amber", "ample",
            "bravo", "bread", "berry", "brick", "blame",
            "crane", "crime", "crepe", "crowd", "creek",
            "drape", "dream", "drink", "drone", "delta",
            "epoch", "eagle", "every", "evict", "elope",
            "fresh", "front", "fudge", "fancy", "frame",
            "grace", "grave", "grant", "green", "globe",
            "able", "acid", "alps", "atom", "amen",
            "ride", "rive", "rope", "rump", "rang",
            "side", "size", "spin", "song", "soup",
            "tide", "tone", "trim", "turn", "type",
            "near", "neon", "nice", "node", "nose",
        ]
    )
    dictionary = FakeDictionary(words)
    targets = {s.id: 4 for s in slots}

    a = fill(slots, crossings, dictionary, targets, Random(123), grid.size)
    b = fill(slots, crossings, dictionary, targets, Random(123), grid.size)
    assert a.grid == b.grid
    assert a.filled == b.filled


def test_respects_target_feasibility() -> None:
    # T=2 means only W=1 words allowed.
    grid = grid_from_text(["...", "...", "..."])
    slots = enumerate_slots(grid)
    crossings = build_crossings(slots, grid.size)

    w1_words = [Word(s, 1, 6.0) for s in
                ["the", "and", "for", "you", "are", "but", "not", "all", "her", "she"]]
    w2_words = [Word(s, 2, 4.0) for s in
                ["xyz", "abc", "def", "ghi", "jkl"]]
    dictionary = FakeDictionary(w1_words + w2_words)
    targets = {s.id: 2 for s in slots}  # only W=1 feasible

    result = fill(slots, crossings, dictionary, targets, Random(0), grid.size)
    _verify_fill(result, grid, slots)
    for fs in result.filled:
        assert fs.word_difficulty == 1
        assert fs.clue_difficulty == 1
        assert fs.target == 2


def test_fill_real_dictionary_small_grid() -> None:
    # Integration: real wordfreq-built dictionary on a real Phase-3 grid.
    dictionary = Dictionary()
    grid = lay_out_grid(7, 0.15, Random(0))
    slots = enumerate_slots(grid)
    crossings = build_crossings(slots, grid.size)
    targets = {s.id: 4 for s in slots}  # T=4 allows all W

    result = fill(slots, crossings, dictionary, targets, Random(0), grid.size)
    _verify_fill(result, grid, slots)
