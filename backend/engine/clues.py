"""LLM clue generation for filled slots.

For each filled slot, call the Anthropic Claude API once to produce a clue at
the target clue difficulty. Calls run concurrently bounded by an
``asyncio.Semaphore``. On failure, retry up to ``retries`` times, then fall
back to ``CLUE_UNAVAILABLE`` and mark the slot in the response.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Protocol

from .types import FilledSlot

log = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-sonnet-4-6"
DEFAULT_CONCURRENCY = 8
DEFAULT_RETRIES = 2
CLUE_UNAVAILABLE = "[clue unavailable]"
MAX_CLUE_LEN = 80

DIFFICULTY_DESCRIPTIONS = {
    1: "direct, dictionary-style definition",
    2: "definition with light misdirection or a familiar phrase",
    3: "oblique wordplay, pun, or cryptic-style indirection",
}


class ClueClient(Protocol):
    async def clue_for(self, word: str, difficulty: int) -> str: ...


def build_prompt(word: str, difficulty: int) -> str:
    desc = DIFFICULTY_DESCRIPTIONS[difficulty]
    return (
        f'You write crossword clues. Write one clue for the answer "{word.upper()}".\n\n'
        f"Difficulty level: {difficulty} of 3 ({desc}).\n\n"
        "Requirements:\n"
        f"- {MAX_CLUE_LEN} characters or fewer\n"
        "- No part-of-speech tag\n"
        "- Do not include the answer word in the clue\n"
        "- Avoid clues that work only because of a specific proper noun\n\n"
        'Respond with a single JSON object: {"clue": "..."}'
    )


class AnthropicClueClient:
    """Wraps the official `anthropic` async SDK. Constructed lazily so the
    backend can boot without `ANTHROPIC_API_KEY` set (e.g. for /health)."""

    def __init__(self, model: str | None = None, api_key: str | None = None) -> None:
        from anthropic import AsyncAnthropic  # local import: optional at boot

        self.model = model or os.environ.get("CROSSWORD_MODEL", DEFAULT_MODEL)
        self._client = AsyncAnthropic(api_key=api_key)

    async def clue_for(self, word: str, difficulty: int) -> str:
        resp = await self._client.messages.create(
            model=self.model,
            max_tokens=256,
            messages=[{"role": "user", "content": build_prompt(word, difficulty)}],
        )
        text = "".join(block.text for block in resp.content if getattr(block, "type", None) == "text")
        return _parse_clue(text)


def _parse_clue(text: str) -> str:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError(f"no JSON object in response: {text!r}")
    obj = json.loads(text[start : end + 1])
    clue = obj.get("clue")
    if not isinstance(clue, str):
        raise ValueError(f"clue field is missing or not a string: {obj!r}")
    clue = clue.strip()
    if not clue:
        raise ValueError("empty clue")
    if len(clue) > MAX_CLUE_LEN:
        clue = clue[:MAX_CLUE_LEN].rstrip()
    return clue


async def generate_clues(
    filled: list[FilledSlot],
    *,
    client: ClueClient,
    concurrency: int = DEFAULT_CONCURRENCY,
    retries: int = DEFAULT_RETRIES,
) -> dict[int, tuple[str, bool]]:
    """Return ``{slot_id: (clue, available)}``. ``available=False`` indicates
    every attempt failed and the fallback string is being returned."""
    sem = asyncio.Semaphore(concurrency)

    async def one(fs: FilledSlot) -> tuple[int, str, bool]:
        async with sem:
            last_exc: Exception | None = None
            for attempt in range(retries + 1):
                try:
                    clue = await client.clue_for(fs.word, fs.clue_difficulty)
                    return fs.slot_id, clue, True
                except Exception as exc:  # noqa: BLE001 — bubble up only after retries
                    last_exc = exc
                    log.warning(
                        "clue attempt %d/%d failed for %s: %s",
                        attempt + 1, retries + 1, fs.word, exc,
                    )
            log.error("clue gen exhausted retries for %s: %s", fs.word, last_exc)
            return fs.slot_id, CLUE_UNAVAILABLE, False

    results = await asyncio.gather(*(one(fs) for fs in filled))
    return {sid: (clue, ok) for sid, clue, ok in results}
