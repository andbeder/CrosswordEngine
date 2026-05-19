"""Per-slot difficulty sampling.

Per requirements:
    1. Sample r ~ Normal(ease, deviation), round, clamp to [1, 5].
    2. Target sum T = r + 1, so T in [2, 6].
    3. Choose word difficulty W in [max(1, T-3), min(3, T-1)].
    4. Clue difficulty C = T - W.
"""

from __future__ import annotations

from random import Random


def sample_target(ease: int, deviation: float, rng: Random) -> int:
    """Sample a per-slot difficulty target T in [2, 6]."""
    if not 1 <= ease <= 5:
        raise ValueError(f"ease must be in [1, 5], got {ease}")
    if deviation < 0:
        raise ValueError(f"deviation must be >= 0, got {deviation}")

    r = round(rng.gauss(ease, deviation))
    r = max(1, min(5, r))
    return r + 1


def feasible_w_range(target: int) -> range:
    """Inclusive-on-low, exclusive-on-high range of feasible word difficulties for T."""
    lo = max(1, target - 3)
    hi = min(3, target - 1)
    return range(lo, hi + 1)


def pick_w(target: int, candidates_by_w: dict[int, int], rng: Random) -> int:
    """Pick the word difficulty W with the largest candidate pool, random tie-break.

    Bins with no entry in `candidates_by_w` are treated as count 0. If every
    feasible bin has zero candidates, ties break randomly across the feasible
    range (so the caller still gets a valid W).
    """
    feasible = list(feasible_w_range(target))
    if not feasible:
        raise ValueError(f"no feasible W for target={target}")

    counts = [candidates_by_w.get(w, 0) for w in feasible]
    best = max(counts)
    tied = [w for w, c in zip(feasible, counts) if c == best]
    return rng.choice(tied)
