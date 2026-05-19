# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project shape

Two-package monorepo:

- `backend/` — Python 3.11+, FastAPI (`app/`) + framework-independent generation engine (`engine/`). Built as an installable package; see `backend/pyproject.toml`.
- `frontend/` — React + TypeScript SPA served by Vite. Routes: `/` (generate form), `/puzzle/:id` (solver).

`requirements.md` at the repo root is the canonical spec for behavior, ranges, and contracts (difficulty model, validation rules, API shape, persistence schema). Treat it as authoritative when implementation details and code disagree.

## Common commands

All Python commands run from `backend/`. A venv lives at `backend/.venv`.

```powershell
# Backend setup (first time)
cd backend
pip install -e ".[dev]"
python scripts/build_dictionary.py    # REQUIRED before fill works — see below

# Run the API
uvicorn app.main:app --reload --port 8000

# Tests
pytest                                # all
pytest tests/test_fill.py             # one file
pytest tests/test_fill.py::test_name  # one test
```

```powershell
# Frontend (from frontend/)
npm install
npm run dev        # Vite on :5173, proxies /api -> :8000
npm run build      # tsc -b && vite build
npm test           # vitest run
```

## Dictionary is a build artifact

`backend/data/dictionary.sqlite` is **not committed** (see `.gitignore`) and is required for grid fill. It's produced by `scripts/build_dictionary.py` from the `wordfreq` corpus and contains the `words(word, length, w, zipf)` table indexed on `(length, w)`. If you change the binning thresholds in `build_dictionary.py:bin_w` or `MIN_ZIPF`, rebuild before running tests that touch `Dictionary`. The SQLite file is opened read-only (`mode=ro` URI) and `Dictionary` caches candidates per word length in memory on first access.

## Generation pipeline

The `engine/` package is intentionally decoupled from FastAPI — anything in it can be exercised from a script or test without booting the API. The end-to-end pipeline is:

1. **`grid.lay_out_grid(size, pct_dark, rng)`** — constructive randomized placement of black squares. Iterates 180°-rotational pairs (`_symmetric_pairs`); a pair is accepted only if `_min_run_ok` (no 1- or 2-letter runs) and `_connected` (white cells 4-connected) both hold. The achieved density may be less than requested; `Grid.actual_pct_dark` reports it.
2. **`slots.enumerate_slots(grid)` + `slots.build_crossings(slots, size)`** — finds maximal white runs of length ≥ 3 and assigns standard crossword numbering. `build_crossings` returns a `(row, col) -> (across_id, down_id)` map used to look up which slot each white cell belongs to in each direction.
3. **`fill.fill(slots, crossings, dictionary, targets, rng, grid_size)`** — CSP backtracking. Variable order is most-constrained-variable (fewest current candidates); value order is randomized but biased toward the per-slot target `W`. On placement, `_propagate` filters every crossing slot's candidate list to words whose letter at the crossing position matches; an empty filtered list rejects the placement. Up to `max_attempts=5` full restarts before raising `GenerationFailed`. There's also a `step_budget=100_000` hard cap per attempt.
4. **Clue generation (not yet implemented)** — per `requirements.md` §7, will call Anthropic Claude (`ANTHROPIC_API_KEY`, model from env, default `claude-sonnet-4-6`) once per slot with bounded `asyncio.Semaphore` concurrency.

## Difficulty model (the part that's easy to get wrong)

`T = W + C` with `T ∈ [2, 6]`, `W ∈ [1, 3]` (word rarity bin from corpus frequency), `C ∈ [1, 3]` (clue obliqueness, fed to the LLM). Sampling lives in `engine/difficulty.py`:

- `sample_target(ease, deviation, rng)` — samples `r ~ Normal(ease, deviation)`, rounds, clamps to `[1,5]`, returns `T = r + 1`.
- `feasible_w_range(T)` — returns the inclusive `range` of W values compatible with T (so C stays in `[1,3]`).
- `pick_w(T, candidates_by_w, rng)` — picks W with the largest candidate pool; random tie-break. The fill loop calls this once per slot on first visit and caches the result in `target_w`.

The fill loop **never** tries words whose `W` is outside `feasible_w_range(T)` — that invariant is what guarantees `C = T - W` stays in `[1, 3]`.

## Determinism

Stochastic state flows through a single `random.Random` instance. `fill` derives a fresh `sub_rng` per attempt via `Random(rng.randrange(2**31))`. Same `(params, seed)` ⇒ same grid + same fill (clue text may still vary because the LLM is non-deterministic). When debugging an intermittent failure, capture the seed from structured logs and re-run with it.

## Frontend ↔ backend wiring

The Vite dev server proxies `/api/*` to `http://localhost:8000` (see `frontend/vite.config.ts`). FastAPI CORS in `app/main.py` only allows `http://localhost:5173`. If you change either port, update both.

Per the spec, answer letters are stored server-side only — `GET /api/puzzles/{id}` strips `answer` fields unless `?reveal=true`, and `/check` does the comparison server-side. Keep that invariant when adding endpoints.

## Things not to do

- Don't relax grid constraints (symmetry, min word length 3, connectivity) on the fly to make a difficult fill succeed — the spec says surface `generation_failed` instead.
- Don't return Anthropic API responses, headers, or the key itself through any endpoint; the key is read from `ANTHROPIC_API_KEY` and stays server-side.
- Don't add `answer` fields to the public `GET` response without checking the `reveal` flag.
