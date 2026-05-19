from dataclasses import dataclass
from typing import Literal, NamedTuple

Direction = Literal["across", "down"]


class Word(NamedTuple):
    word: str
    w: int
    zipf: float


@dataclass(frozen=True)
class Slot:
    id: int
    number: int
    direction: Direction
    row: int
    col: int
    length: int
    cells: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class FilledSlot:
    slot_id: int
    word: str  # uppercase A-Z
    word_difficulty: int  # W in [1, 3]
    clue_difficulty: int  # C in [1, 3]
    target: int  # T = W + C, in [2, 6]


@dataclass(frozen=True)
class FillResult:
    grid: tuple[tuple[str, ...], ...]  # cells are 'A'..'Z' for white, '#' for black
    filled: tuple[FilledSlot, ...]  # one entry per slot, ordered by slot_id


@dataclass(frozen=True)
class Grid:
    """Black/white layout for a crossword. True means a black (blocked) cell."""

    size: int
    black: tuple[tuple[bool, ...], ...]

    def is_black(self, r: int, c: int) -> bool:
        return self.black[r][c]

    @property
    def n_black(self) -> int:
        return sum(1 for row in self.black for cell in row if cell)

    @property
    def actual_pct_dark(self) -> float:
        return self.n_black / (self.size * self.size)
