# Crossword Engine — Requirements

## 1. Overview

A web app that generates a fully-filled crossword puzzle from four user-supplied parameters and lets the user solve it interactively in the browser. Word selection is constrained by a stochastic difficulty model; clues are generated on demand by an LLM at a target difficulty.

## 2. Tech Stack

- **Backend:** Python 3.11+, FastAPI, served behind Uvicorn.
- **Generation engine:** Pure-Python module, callable from FastAPI but framework-independent (so it can also run as a CLI / be unit-tested in isolation).
- **Frontend:** React (TypeScript), Vite build, single-page app.
- **Persistence:** SQLite (single file) for shareable-URL puzzles. No user accounts.
- **LLM:** Anthropic Claude via the official `anthropic` Python SDK. Default model `claude-sonnet-4-6`. Model ID configurable via environment variable.

## 3. Inputs

All four inputs are supplied through a form on the home page and posted to the generation endpoint.

| Name        | Type    | Range       | Meaning                                                                 |
|-------------|---------|-------------|-------------------------------------------------------------------------|
| `pct_dark`  | float   | 0.10 – 0.40 | Target fraction of black squares as a proportion of total cells.        |
| `size`      | integer | 5 – 21      | Grid is `size × size` (square).                                         |
| `ease`      | integer | 1 – 5       | Mean of the per-slot difficulty distribution.                           |
| `deviation` | float   | 0.0 – 2.0   | Standard deviation of the per-slot difficulty distribution.             |

Validation: reject out-of-range inputs at the API boundary with a 400 response identifying the offending field.

## 4. Grid Generation

### 4.1 Black-square layout

1. Place black squares to reach the requested `pct_dark` (rounded to the nearest integer count of cells).
2. **180° rotational symmetry is required**: every black square at `(r, c)` has a mirror at `(size-1-r, size-1-c)`.
3. **Minimum word length 3**: no across or down run of white squares may be shorter than 3. The layout step must reject candidate placements that would create a 1- or 2-letter run.
4. The set of white squares must form a single connected region (4-connectivity). No isolated word islands.
5. If the requested `pct_dark` cannot be reached under the above constraints, return the closest achievable layout and report the actual density in the response.

### 4.2 Slot enumeration

After the black-square layout is fixed, enumerate every "slot" — a maximal horizontal or vertical run of white squares of length ≥ 3. Each slot has: id, direction (across/down), start cell, length, and the list of cells it occupies. Slots that cross share a cell, which imposes a letter constraint during fill.

### 4.3 Grid fill (word selection)

Fill is a constraint-satisfaction problem: assign one word to each slot such that crossing letters agree.

- **Algorithm:** Backtracking search with constraint propagation. Order slots by most-constrained-first (fewest candidate words remaining). For each slot, iterate candidate words in a randomized order weighted by the slot's target word-difficulty (see §5).
- **Word source:** A pre-built word list (see §6) filtered by exact length and letter pattern from already-placed crossings.
- **Failure handling:** If no word fits a slot, backtrack. If the search exhausts after `MAX_BACKTRACK_ATTEMPTS` (default: 5 full restarts from the root with re-randomized order), surface a clear error to the client: `{"error": "generation_failed", "attempted": N}`. Do **not** relax constraints automatically.

## 5. Difficulty Model

### 5.1 Per-slot target

For each slot, independently:

1. Sample `r ~ Normal(mean=ease, std=deviation)`.
2. Round to the nearest integer, clamp to `[1, 5]`.
3. **Target sum** `T = r + 1`, so `T ∈ [2, 6]`.

### 5.2 Word and clue difficulty

Word difficulty `W ∈ [1, 3]` (1 = easy / very common, 3 = hard / rare).
Clue difficulty `C ∈ [1, 3]` (1 = direct definition, 3 = oblique/wordplay).

For each slot:

1. The feasible word-difficulty range is `W ∈ [max(1, T-3), min(3, T-1)]`.
2. Pick `W` from that range. Preference order: pick the `W` value for which the largest pool of length-matching, pattern-matching candidate words exists. Tie-break randomly.
3. Compute `C = T - W`. This is the target clue difficulty passed to the LLM.

### 5.3 Word difficulty assignment

Every word in the dictionary is pre-tagged with `W ∈ {1, 2, 3}` derived from its corpus frequency (see §6).

## 6. Word List

- Source: a corpus-frequency-tagged English word list, e.g. the `wordfreq` Python package's Zipf frequencies, filtered to:
  - Lowercase, A–Z only (no proper nouns, no punctuation, no spaces).
  - Length 3 – 21.
- **Difficulty bins** (Zipf-frequency cutoffs, tunable):
  - `W = 1`: Zipf ≥ 5.0 (very common)
  - `W = 2`: 3.5 ≤ Zipf < 5.0 (moderate)
  - `W = 3`: Zipf < 3.5 (rare)
- The word list is built once at startup (or shipped as a precomputed SQLite table indexed by `length` and `W`) so candidate lookup during fill is fast.

## 7. Clue Generation

For each filled slot, call the Claude API once with a structured prompt:

- **Inputs to the prompt:** the answer word, the target clue difficulty `C` (1–3), and a short description of what each level means.
- **Output contract:** a single clue string, ≤ 80 characters, no proper-noun-only definitions, no part-of-speech tag. The response must be a JSON object `{"clue": "..."}` to make parsing robust.
- **Parallelism:** clue calls for distinct slots are issued concurrently (bounded by an `asyncio.Semaphore`, default concurrency = 8).
- **Failure:** if a clue call fails or returns an invalid response, retry up to 2 times. If still failing, fall back to the literal string `"[clue unavailable]"` and mark the slot in the response so the UI can show it.
- **API key:** read from `ANTHROPIC_API_KEY` env var. The backend never exposes the key to the frontend.

## 8. API

All endpoints are JSON.

### `POST /api/puzzles`

Body:
```json
{
  "pct_dark": 0.18,
  "size": 15,
  "ease": 3,
  "deviation": 0.8
}
```

Response (201):
```json
{
  "id": "abc123",
  "url": "/puzzle/abc123",
  "size": 15,
  "grid": [["#","A","T",...], ...],         // size × size, "#" for black
  "slots": [
    {
      "id": 1,
      "direction": "across",
      "row": 0, "col": 1, "length": 5,
      "answer": "ATLAS",
      "clue": "Bound collection of maps",
      "word_difficulty": 2,
      "clue_difficulty": 2
    }
  ],
  "params": { "pct_dark": 0.18, "size": 15, "ease": 3, "deviation": 0.8 },
  "actual_pct_dark": 0.177
}
```

The puzzle is persisted to SQLite keyed by `id` (short, URL-safe slug). The `answer` fields are stored server-side but **not** sent to the frontend on the public share-link route until the user explicitly reveals (see §9).

### `GET /api/puzzles/{id}`

Returns the same shape as the POST response, **with `answer` fields omitted** by default. Query param `?reveal=true` includes them (used by the "reveal" feature).

### `POST /api/puzzles/{id}/check`

Body: a 2-D array of user-entered letters. Returns per-cell `correct: bool`. The server does the comparison so answers are not shipped to the client until reveal.

## 9. Frontend

Single-page React app, three routes:

1. `/` — Generation form (the four inputs from §3) + "Generate" button. On submit, POST `/api/puzzles`, redirect to the puzzle URL.
2. `/puzzle/:id` — Interactive solver:
   - Renders the grid. Black cells are filled solid; white cells are tappable inputs.
   - Numbered clue list (Across, Down), grouped and ordered by slot number.
   - Clicking a cell highlights its current slot and scrolls the corresponding clue into view.
   - Keyboard navigation: arrow keys, letter keys, backspace, tab to next slot.
   - Buttons: **Check** (calls `/check`, marks wrong cells red), **Reveal cell**, **Reveal puzzle**, **Clear**.
   - "Copy share link" button copies the current URL.
3. `/puzzle/:id` is the canonical share URL; opening it on another browser shows the same puzzle with empty inputs.

No login or per-user state — solver progress lives in `localStorage` keyed by puzzle id.

## 10. Persistence Schema (SQLite)

```sql
CREATE TABLE puzzles (
  id           TEXT PRIMARY KEY,             -- short slug, e.g. nanoid(8)
  created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  params_json  TEXT NOT NULL,                -- input parameters
  grid_json    TEXT NOT NULL,                -- 2-D array with '#' / letters
  slots_json   TEXT NOT NULL                 -- answers + clues + difficulties
);
```

## 11. Non-Functional Requirements

- **Performance:** End-to-end generation (grid fill + all clue calls) for a 15×15 grid should complete in ≤ 30 s on a typical dev machine, with LLM latency dominating. Grid fill alone should complete in ≤ 5 s for the same size.
- **Determinism:** Generation accepts an optional `seed` parameter (integer) that fully determines the stochastic choices — both grid layout and per-slot difficulty sampling. Same `(params, seed)` ⇒ same puzzle (clues may still vary if the LLM is non-deterministic; record the model ID with the puzzle).
- **Observability:** Structured logs for each generation: input params, seed, backtrack count, per-slot `(W, C, T)`, clue-call latencies, total wall time.
- **Testing:**
  - Unit tests for: symmetry enforcement, min-word-length enforcement, connectivity check, difficulty sampling distribution (statistical test over N samples), word-difficulty binning.
  - Integration test: generate a 7×7 puzzle end-to-end with the LLM call mocked.
- **Security:** Anthropic API key in env var only; never logged; never returned to the frontend.

## 12. Out of Scope (v1)

- Themed puzzles, rebus squares, circled letters.
- User accounts, leaderboards, timing.
- Non-English word lists.
- Mobile-native apps (responsive web only).
- Multiplayer / collaborative solving.

## 13. Open Questions

- Exact Zipf cutoffs for the `W` bins — to be calibrated against a small held-out set of puzzles before launch.
- Whether the LLM should also be given the puzzle's other answers as context (could improve thematic coherence but increases token cost). Default for v1: **no context**, each clue is generated in isolation.
