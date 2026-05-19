"""CSP backtracking fill: assign one word per slot so crossings agree.

Variable ordering: most-constrained-variable (fewest current candidates), ties
broken by slot id.

Value ordering: for each slot, on first visit, pick a target word difficulty W
via difficulty.pick_w() restricted to the feasible W range for the slot's T.
Iterate candidate words at the target W first, then the other feasible W's.
Words outside the feasible W range are never tried (so the resulting clue
difficulty C = T - W is always in [1, 3]).

Constraint propagation: when a word is placed, every crossing slot's candidate
list is filtered to words whose letter at the crossing position matches. If any
crossing slot becomes empty, the placement is rejected.

Restart: a fresh search is attempted up to `max_attempts` times with
re-randomized order; after that, GenerationFailed is raised.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass
from random import Random

from .difficulty import feasible_w_range, pick_w
from .types import FilledSlot, FillResult, Slot, Word

log = logging.getLogger(__name__)

DEFAULT_MAX_ATTEMPTS = 5
DEFAULT_STEP_BUDGET = 100_000


class GenerationFailed(RuntimeError):
    """Raised when the CSP search cannot produce a valid fill within the budget."""


class DictionaryLike:
    """Structural protocol — anything with `.candidates(length)` returning Words."""

    def candidates(self, length: int) -> list[Word]:  # pragma: no cover - structural
        raise NotImplementedError


@dataclass
class _SearchStats:
    steps: int = 0
    backtracks: int = 0
    attempts: int = 0


def fill(
    slots: list[Slot],
    crossings: dict[tuple[int, int], tuple[int | None, int | None]],
    dictionary: DictionaryLike,
    targets: dict[int, int],
    rng: Random,
    grid_size: int,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    step_budget: int = DEFAULT_STEP_BUDGET,
) -> FillResult:
    slots_by_id = {s.id: s for s in slots}
    base_candidates: dict[int, list[Word]] = {
        s.id: list(dictionary.candidates(s.length)) for s in slots
    }
    stats = _SearchStats()

    for attempt in range(max_attempts):
        stats.attempts += 1
        sub_rng = Random(rng.randrange(2**31))
        target_w: dict[int, int] = {}
        result = _backtrack(
            slots_by_id=slots_by_id,
            crossings=crossings,
            targets=targets,
            rng=sub_rng,
            candidates=dict(base_candidates),
            assignment={},
            target_w=target_w,
            stats=stats,
            step_budget=step_budget,
        )
        if result is not None:
            log.info(
                "fill: solved in attempt %d (steps=%d backtracks=%d)",
                attempt + 1, stats.steps, stats.backtracks,
            )
            return _build_result(slots_by_id, result, targets, grid_size)

    log.warning(
        "fill: failed after %d attempts (steps=%d backtracks=%d)",
        max_attempts, stats.steps, stats.backtracks,
    )
    raise GenerationFailed(
        f"could not fill grid after {max_attempts} attempts "
        f"(steps={stats.steps}, backtracks={stats.backtracks})"
    )


def _backtrack(
    *,
    slots_by_id: dict[int, Slot],
    crossings: dict[tuple[int, int], tuple[int | None, int | None]],
    targets: dict[int, int],
    rng: Random,
    candidates: dict[int, list[Word]],
    assignment: dict[int, Word],
    target_w: dict[int, int],
    stats: _SearchStats,
    step_budget: int,
) -> dict[int, Word] | None:
    if len(assignment) == len(slots_by_id):
        return assignment
    if stats.steps >= step_budget:
        return None

    # MRV variable order
    unassigned_ids = [sid for sid in slots_by_id if sid not in assignment]
    slot_id = min(unassigned_ids, key=lambda sid: (len(candidates[sid]), sid))
    slot = slots_by_id[slot_id]

    used = {w.word for w in assignment.values()}
    feasible = set(feasible_w_range(targets[slot_id]))
    cands = [w for w in candidates[slot_id] if w.word not in used and w.w in feasible]

    if not cands:
        stats.backtracks += 1
        return None

    if slot_id not in target_w:
        by_w: Counter[int] = Counter()
        for x in cands:
            by_w[x.w] += 1
        target_w[slot_id] = pick_w(targets[slot_id], by_w, rng)
    tw = target_w[slot_id]

    rng.shuffle(cands)
    ordering = [w for w in cands if w.w == tw] + [w for w in cands if w.w != tw]

    for word in ordering:
        stats.steps += 1
        if stats.steps >= step_budget:
            return None
        new_candidates = _propagate(
            slot=slot,
            word_str=word.word,
            candidates=candidates,
            crossings=crossings,
            slots_by_id=slots_by_id,
        )
        if new_candidates is None:
            continue
        new_assignment = dict(assignment)
        new_assignment[slot_id] = word
        result = _backtrack(
            slots_by_id=slots_by_id,
            crossings=crossings,
            targets=targets,
            rng=rng,
            candidates=new_candidates,
            assignment=new_assignment,
            target_w=target_w,
            stats=stats,
            step_budget=step_budget,
        )
        if result is not None:
            return result

    stats.backtracks += 1
    return None


def _propagate(
    *,
    slot: Slot,
    word_str: str,
    candidates: dict[int, list[Word]],
    crossings: dict[tuple[int, int], tuple[int | None, int | None]],
    slots_by_id: dict[int, Slot],
) -> dict[int, list[Word]] | None:
    new_candidates = dict(candidates)
    new_candidates.pop(slot.id, None)

    for cell_idx, (r, c) in enumerate(slot.cells):
        letter = word_str[cell_idx]
        a_id, d_id = crossings[(r, c)]
        x_id = d_id if slot.direction == "across" else a_id
        if x_id is None or x_id not in new_candidates:
            continue
        x_slot = slots_by_id[x_id]
        pos = _pos_in_slot(x_slot, (r, c))
        filtered = [w for w in new_candidates[x_id] if w.word[pos] == letter]
        if not filtered:
            return None
        new_candidates[x_id] = filtered

    return new_candidates


def _pos_in_slot(slot: Slot, cell: tuple[int, int]) -> int:
    r, c = cell
    if slot.direction == "across":
        return c - slot.col
    return r - slot.row


def _build_result(
    slots_by_id: dict[int, Slot],
    assignment: dict[int, Word],
    targets: dict[int, int],
    grid_size: int,
) -> FillResult:
    grid_rows: list[list[str]] = [["#"] * grid_size for _ in range(grid_size)]
    for slot in slots_by_id.values():
        word = assignment[slot.id].word.upper()
        for i, (r, c) in enumerate(slot.cells):
            grid_rows[r][c] = word[i]

    filled: list[FilledSlot] = []
    for sid in sorted(slots_by_id):
        slot = slots_by_id[sid]
        w_obj = assignment[sid]
        t = targets[sid]
        w_val = w_obj.w
        c_val = t - w_val
        filled.append(
            FilledSlot(
                slot_id=sid,
                word=w_obj.word.upper(),
                word_difficulty=w_val,
                clue_difficulty=c_val,
                target=t,
            )
        )

    return FillResult(
        grid=tuple(tuple(row) for row in grid_rows),
        filled=tuple(filled),
    )
