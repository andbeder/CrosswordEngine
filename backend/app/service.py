"""End-to-end puzzle generation: layout → slots → targets → fill → clues.

This module is the seam between FastAPI and the framework-independent engine.
Inputs are validated upstream by the Pydantic model in `app.main`.
"""

from __future__ import annotations

import logging
import time
from random import Random
from typing import Any

from engine.clues import ClueClient, generate_clues
from engine.dictionary import Dictionary
from engine.difficulty import sample_target
from engine.fill import fill
from engine.grid import lay_out_grid
from engine.slots import build_crossings, enumerate_slots

log = logging.getLogger(__name__)


async def generate_puzzle(
    *,
    pct_dark: float,
    size: int,
    ease: int,
    deviation: float,
    seed: int | None,
    dictionary: Dictionary,
    clue_client: ClueClient,
) -> dict[str, Any]:
    """Generate a full puzzle. Returns a JSON-serializable dict; the caller is
    responsible for persistence and for redacting answers as needed."""
    t0 = time.perf_counter()
    rng = Random(seed) if seed is not None else Random()

    grid = lay_out_grid(size, pct_dark, rng)
    slots = enumerate_slots(grid)
    crossings = build_crossings(slots, grid.size)
    targets = {s.id: sample_target(ease, deviation, rng) for s in slots}

    fill_result = fill(slots, crossings, dictionary, targets, rng, grid.size)
    t_fill = time.perf_counter()

    filled_by_id = {fs.slot_id: fs for fs in fill_result.filled}
    clues = await generate_clues(list(fill_result.filled), client=clue_client)
    t_clues = time.perf_counter()

    slot_dicts: list[dict[str, Any]] = []
    for s in slots:
        fs = filled_by_id[s.id]
        clue, available = clues[s.id]
        slot_dicts.append(
            {
                "id": s.id,
                "number": s.number,
                "direction": s.direction,
                "row": s.row,
                "col": s.col,
                "length": s.length,
                "answer": fs.word,
                "clue": clue,
                "clue_available": available,
                "word_difficulty": fs.word_difficulty,
                "clue_difficulty": fs.clue_difficulty,
            }
        )

    log.info(
        "generated puzzle size=%d pct_dark=%.3f seed=%s fill_ms=%d clues_ms=%d total_ms=%d",
        size, pct_dark, seed,
        int((t_fill - t0) * 1000),
        int((t_clues - t_fill) * 1000),
        int((t_clues - t0) * 1000),
    )

    return {
        "size": grid.size,
        "grid": [list(row) for row in fill_result.grid],
        "slots": slot_dicts,
        "params": {
            "pct_dark": pct_dark,
            "size": size,
            "ease": ease,
            "deviation": deviation,
            "seed": seed,
        },
        "actual_pct_dark": grid.actual_pct_dark,
    }
