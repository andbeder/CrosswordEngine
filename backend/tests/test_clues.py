import asyncio
import json

import pytest

from engine.clues import (
    CLUE_UNAVAILABLE,
    MAX_CLUE_LEN,
    _parse_clue,
    build_prompt,
    generate_clues,
)
from engine.types import FilledSlot


def _fs(slot_id: int, word: str, c: int = 2) -> FilledSlot:
    w = 4 - c
    return FilledSlot(
        slot_id=slot_id,
        word=word,
        word_difficulty=w,
        clue_difficulty=c,
        target=w + c,
    )


class FakeClient:
    def __init__(
        self,
        mapping: dict[str, str] | None = None,
        fail_n_times: dict[str, int] | None = None,
        delay: float = 0.0,
    ) -> None:
        self._mapping = mapping or {}
        self._fail_remaining = dict(fail_n_times or {})
        self._delay = delay
        self.calls: list[tuple[str, int]] = []

    async def clue_for(self, word: str, difficulty: int) -> str:
        self.calls.append((word, difficulty))
        if self._delay:
            await asyncio.sleep(self._delay)
        remaining = self._fail_remaining.get(word, 0)
        if remaining > 0:
            self._fail_remaining[word] = remaining - 1
            raise RuntimeError(f"forced failure for {word}")
        return self._mapping.get(word, f"clue for {word}")


async def test_generate_clues_happy_path() -> None:
    filled = [_fs(0, "APPLE"), _fs(1, "BREAD", c=3)]
    client = FakeClient({"APPLE": "Pie fruit", "BREAD": "Sandwich material"})
    result = await generate_clues(filled, client=client)
    assert result[0] == ("Pie fruit", True)
    assert result[1] == ("Sandwich material", True)
    # Difficulty was passed through.
    assert sorted(client.calls) == [("APPLE", 2), ("BREAD", 3)]


async def test_retries_succeed_eventually() -> None:
    filled = [_fs(0, "APPLE")]
    client = FakeClient({"APPLE": "Pie fruit"}, fail_n_times={"APPLE": 2})
    result = await generate_clues(filled, client=client, retries=2)
    assert result[0] == ("Pie fruit", True)
    assert len(client.calls) == 3  # 2 failures + 1 success


async def test_falls_back_after_exhausting_retries() -> None:
    filled = [_fs(0, "APPLE")]
    client = FakeClient(fail_n_times={"APPLE": 99})
    result = await generate_clues(filled, client=client, retries=2)
    assert result[0] == (CLUE_UNAVAILABLE, False)
    assert len(client.calls) == 3  # initial + 2 retries


async def test_concurrency_limits_simultaneous_calls() -> None:
    inflight = 0
    peak = 0

    class Counting:
        async def clue_for(self, word: str, difficulty: int) -> str:
            nonlocal inflight, peak
            inflight += 1
            peak = max(peak, inflight)
            await asyncio.sleep(0.005)
            inflight -= 1
            return "x"

    filled = [_fs(i, f"WORD{i:02d}") for i in range(20)]
    await generate_clues(filled, client=Counting(), concurrency=4)
    assert peak <= 4


def test_parse_clue_extracts_json() -> None:
    assert _parse_clue('{"clue": "Pie fruit"}') == "Pie fruit"
    assert _parse_clue('Sure! {"clue": "Pie fruit"} — done.') == "Pie fruit"


def test_parse_clue_truncates_to_max_len() -> None:
    long = "x" * (MAX_CLUE_LEN + 50)
    out = _parse_clue(json.dumps({"clue": long}))
    assert len(out) == MAX_CLUE_LEN


def test_parse_clue_raises_on_bad_payload() -> None:
    with pytest.raises(ValueError):
        _parse_clue("no json here")
    with pytest.raises(ValueError):
        _parse_clue('{"not_clue": "x"}')
    with pytest.raises(ValueError):
        _parse_clue('{"clue": ""}')
    with pytest.raises(ValueError):
        _parse_clue('{"clue": 42}')


def test_build_prompt_mentions_word_and_difficulty() -> None:
    p = build_prompt("apple", 3)
    assert "APPLE" in p
    assert "3 of 3" in p
    assert "JSON" in p
