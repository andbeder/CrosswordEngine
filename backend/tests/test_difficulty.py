import statistics
from random import Random

import pytest

from engine.difficulty import feasible_w_range, pick_w, sample_target


def test_target_range() -> None:
    rng = Random(0)
    for _ in range(10_000):
        T = sample_target(3, 1.0, rng)
        assert 2 <= T <= 6


def test_deviation_zero_pins_target() -> None:
    rng = Random(0)
    for ease in range(1, 6):
        for _ in range(50):
            assert sample_target(ease, 0.0, rng) == ease + 1


def test_mean_matches_ease_for_centered_distribution() -> None:
    # ease=3 puts the distribution comfortably away from the [1,5] clamp.
    rng = Random(42)
    samples = [sample_target(3, 1.0, rng) for _ in range(20_000)]
    assert abs(statistics.mean(samples) - 4) < 0.05  # T mean = ease + 1


def test_std_approximates_deviation_when_not_clamping() -> None:
    rng = Random(42)
    samples = [sample_target(3, 1.0, rng) for _ in range(20_000)]
    # Clamping mildly compresses the std; expect close to but slightly below 1.0.
    assert 0.7 < statistics.stdev(samples) < 1.1


def test_deterministic_with_seed() -> None:
    a = [sample_target(3, 1.0, Random(7)) for _ in range(100)]
    b = [sample_target(3, 1.0, Random(7)) for _ in range(100)]
    assert a == b


def test_clamp_at_extremes() -> None:
    rng = Random(0)
    # ease=1 with deviation pulls samples down but they clamp to 1, so T pins at 2.
    samples = [sample_target(1, 0.5, rng) for _ in range(5_000)]
    assert min(samples) == 2
    # Some should still drift up to 3 thanks to deviation.
    assert 3 in samples


def test_invalid_inputs() -> None:
    rng = Random(0)
    with pytest.raises(ValueError):
        sample_target(0, 1.0, rng)
    with pytest.raises(ValueError):
        sample_target(6, 1.0, rng)
    with pytest.raises(ValueError):
        sample_target(3, -0.1, rng)


@pytest.mark.parametrize(
    "T,expected",
    [
        (2, [1]),
        (3, [1, 2]),
        (4, [1, 2, 3]),
        (5, [2, 3]),
        (6, [3]),
    ],
)
def test_feasible_w_range(T: int, expected: list[int]) -> None:
    assert list(feasible_w_range(T)) == expected


def test_feasible_range_empty_for_invalid_T() -> None:
    assert list(feasible_w_range(1)) == []
    assert list(feasible_w_range(7)) == []


def test_pick_w_picks_largest_pool() -> None:
    rng = Random(0)
    # T=4 allows W in [1,2,3]; pick the largest pool.
    assert pick_w(4, {1: 5, 2: 100, 3: 5}, rng) == 2
    assert pick_w(4, {1: 100, 2: 5, 3: 50}, rng) == 1
    assert pick_w(4, {1: 5, 2: 50, 3: 100}, rng) == 3


def test_pick_w_respects_feasible_range() -> None:
    rng = Random(0)
    # T=2 only allows W=1, even if W=2 or W=3 have huge pools.
    assert pick_w(2, {1: 1, 2: 1000, 3: 1000}, rng) == 1
    # T=6 only allows W=3.
    assert pick_w(6, {1: 1000, 2: 1000, 3: 1}, rng) == 3


def test_pick_w_tie_break_random() -> None:
    rng = Random(0)
    # All tied — must hit every feasible W across many draws.
    seen = set()
    for _ in range(200):
        seen.add(pick_w(4, {1: 10, 2: 10, 3: 10}, rng))
    assert seen == {1, 2, 3}


def test_pick_w_handles_zero_counts() -> None:
    rng = Random(0)
    # No words at all — should still return a feasible W.
    w = pick_w(4, {1: 0, 2: 0, 3: 0}, rng)
    assert w in {1, 2, 3}


def test_pick_w_missing_keys_treated_as_zero() -> None:
    rng = Random(0)
    # Only W=2 has entries; W=1 and W=3 missing entirely.
    assert pick_w(4, {2: 5}, rng) == 2


def test_pick_w_invalid_target_raises() -> None:
    rng = Random(0)
    with pytest.raises(ValueError):
        pick_w(1, {1: 10}, rng)
    with pytest.raises(ValueError):
        pick_w(7, {3: 10}, rng)
