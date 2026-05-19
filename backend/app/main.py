from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from engine.clues import AnthropicClueClient, ClueClient
from engine.dictionary import Dictionary
from engine.fill import GenerationFailed

from .service import generate_puzzle
from .storage import PuzzleStore

log = logging.getLogger(__name__)


class GenerateRequest(BaseModel):
    pct_dark: float = Field(ge=0.10, le=0.40)
    size: int = Field(ge=5, le=21)
    ease: int = Field(ge=1, le=5)
    deviation: float = Field(ge=0.0, le=2.0)
    seed: int | None = None


class CheckRequest(BaseModel):
    letters: list[list[str]]


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.dictionary = Dictionary()
    app.state.store = PuzzleStore()
    app.state.clue_client = (
        AnthropicClueClient() if os.environ.get("ANTHROPIC_API_KEY") else None
    )
    try:
        yield
    finally:
        app.state.dictionary.close()
        app.state.store.close()


app = FastAPI(title="Crossword Engine", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, bool]:
    return {"ok": True}


@app.post("/api/puzzles", status_code=201)
async def create_puzzle(req: GenerateRequest, request: Request) -> dict[str, Any]:
    client: ClueClient | None = request.app.state.clue_client
    if client is None:
        raise HTTPException(
            status_code=503,
            detail="clue generation unavailable: set ANTHROPIC_API_KEY",
        )
    try:
        puzzle = await generate_puzzle(
            pct_dark=req.pct_dark,
            size=req.size,
            ease=req.ease,
            deviation=req.deviation,
            seed=req.seed,
            dictionary=request.app.state.dictionary,
            clue_client=client,
        )
    except GenerationFailed as exc:
        log.warning("generation_failed: %s", exc)
        raise HTTPException(
            status_code=422,
            detail={"error": "generation_failed", "message": str(exc)},
        ) from exc

    pid = request.app.state.store.insert(
        puzzle["params"], puzzle["grid"], puzzle["slots"]
    )
    return _public_view(pid, puzzle, reveal=True)


@app.get("/api/puzzles/{pid}")
def get_puzzle(pid: str, request: Request, reveal: bool = False) -> dict[str, Any]:
    stored = request.app.state.store.get(pid)
    if stored is None:
        raise HTTPException(status_code=404, detail="puzzle not found")
    puzzle = {
        "size": len(stored.grid),
        "grid": stored.grid,
        "slots": stored.slots,
        "params": stored.params,
        "actual_pct_dark": _grid_pct_dark(stored.grid),
    }
    return _public_view(pid, puzzle, reveal=reveal)


@app.post("/api/puzzles/{pid}/check")
def check_puzzle(pid: str, body: CheckRequest, request: Request) -> dict[str, Any]:
    stored = request.app.state.store.get(pid)
    if stored is None:
        raise HTTPException(status_code=404, detail="puzzle not found")
    n = len(stored.grid)
    if len(body.letters) != n or any(len(row) != n for row in body.letters):
        raise HTTPException(
            status_code=400,
            detail=f"letters must be a {n}x{n} array",
        )
    correct = [[False] * n for _ in range(n)]
    for r in range(n):
        for c in range(n):
            truth = stored.grid[r][c]
            entry = (body.letters[r][c] or "").strip().upper()
            if truth == "#":
                correct[r][c] = entry == "" or entry == "#"
            else:
                correct[r][c] = entry == truth
    return {"correct": correct}


def _public_view(pid: str, puzzle: dict[str, Any], reveal: bool) -> dict[str, Any]:
    if reveal:
        slots = puzzle["slots"]
        grid = puzzle["grid"]
    else:
        slots = [
            {k: v for k, v in s.items() if k != "answer"} for s in puzzle["slots"]
        ]
        grid = _mask_grid(puzzle["grid"])
    return {
        "id": pid,
        "url": f"/puzzle/{pid}",
        "size": puzzle["size"],
        "grid": grid,
        "slots": slots,
        "params": puzzle["params"],
        "actual_pct_dark": puzzle["actual_pct_dark"],
    }


def _mask_grid(grid: list[list[str]]) -> list[list[str]]:
    return [["#" if cell == "#" else "" for cell in row] for row in grid]


def _grid_pct_dark(grid: list[list[str]]) -> float:
    n = len(grid)
    if n == 0:
        return 0.0
    black = sum(1 for row in grid for cell in row if cell == "#")
    return black / (n * n)
