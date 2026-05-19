"""Build data/dictionary.sqlite from the wordfreq corpus.

Run from the backend directory:
    python scripts/build_dictionary.py
"""

from __future__ import annotations

import re
import sqlite3
import sys
import time
from pathlib import Path

from wordfreq import iter_wordlist, zipf_frequency

WORD_RE = re.compile(r"^[a-z]{3,21}$")
MIN_ZIPF = 2.0  # drop anything rarer than this — too obscure for a crossword


def bin_w(zipf: float) -> int:
    if zipf >= 5.0:
        return 1
    if zipf >= 3.5:
        return 2
    return 3


def build(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE words (
                word   TEXT PRIMARY KEY,
                length INTEGER NOT NULL,
                w      INTEGER NOT NULL,
                zipf   REAL NOT NULL
            )
            """
        )

        rows: list[tuple[str, int, int, float]] = []
        seen: set[str] = set()
        kept = 0
        scanned = 0
        start = time.perf_counter()

        for word in iter_wordlist("en", "large"):
            scanned += 1
            if not WORD_RE.match(word) or word in seen:
                continue
            seen.add(word)
            zipf = zipf_frequency(word, "en")
            if zipf < MIN_ZIPF:
                continue
            rows.append((word, len(word), bin_w(zipf), zipf))
            kept += 1

        conn.executemany(
            "INSERT INTO words (word, length, w, zipf) VALUES (?, ?, ?, ?)",
            rows,
        )
        conn.execute("CREATE INDEX idx_len_w ON words(length, w)")
        conn.commit()

        elapsed = time.perf_counter() - start
        by_w: dict[int, int] = {1: 0, 2: 0, 3: 0}
        for _, _, w, _ in rows:
            by_w[w] += 1
        print(
            f"Built {db_path} in {elapsed:.1f}s: scanned={scanned} kept={kept} "
            f"(W1={by_w[1]} W2={by_w[2]} W3={by_w[3]})"
        )
    finally:
        conn.close()


def main(argv: list[str]) -> int:
    backend_root = Path(__file__).resolve().parent.parent
    db_path = backend_root / "data" / "dictionary.sqlite"
    if len(argv) > 1:
        db_path = Path(argv[1])
    build(db_path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
