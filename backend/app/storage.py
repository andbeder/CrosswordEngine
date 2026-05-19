"""SQLite-backed puzzle persistence.

Schema per requirements §10: one row per puzzle keyed by a short URL-safe id.
The id, params, grid, and slot list (with answers and clues) are stored
together; the API layer is responsible for redacting answers from public
responses.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nanoid import generate as _nanoid

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "puzzles.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS puzzles (
  id           TEXT PRIMARY KEY,
  created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  params_json  TEXT NOT NULL,
  grid_json    TEXT NOT NULL,
  slots_json   TEXT NOT NULL
)
"""


@dataclass
class StoredPuzzle:
    id: str
    params: dict[str, Any]
    grid: list[list[str]]
    slots: list[dict[str, Any]]


class PuzzleStore:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self._path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._path, check_same_thread=False)
        self._conn.execute(SCHEMA)
        self._conn.commit()

    def insert(
        self,
        params: dict[str, Any],
        grid: list[list[str]],
        slots: list[dict[str, Any]],
    ) -> str:
        pid = _nanoid(size=8)
        self._conn.execute(
            "INSERT INTO puzzles (id, params_json, grid_json, slots_json) VALUES (?, ?, ?, ?)",
            (pid, json.dumps(params), json.dumps(grid), json.dumps(slots)),
        )
        self._conn.commit()
        return pid

    def get(self, pid: str) -> StoredPuzzle | None:
        row = self._conn.execute(
            "SELECT params_json, grid_json, slots_json FROM puzzles WHERE id = ?",
            (pid,),
        ).fetchone()
        if row is None:
            return None
        return StoredPuzzle(
            id=pid,
            params=json.loads(row[0]),
            grid=json.loads(row[1]),
            slots=json.loads(row[2]),
        )

    def close(self) -> None:
        self._conn.close()
