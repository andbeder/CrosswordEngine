from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from .types import Word


def default_db_path() -> Path:
    # backend/engine/dictionary.py -> backend/data/dictionary.sqlite
    return Path(__file__).resolve().parent.parent / "data" / "dictionary.sqlite"


class Dictionary:
    def __init__(self, db_path: Path | str | None = None) -> None:
        path = Path(db_path) if db_path is not None else default_db_path()
        if not path.exists():
            raise FileNotFoundError(
                f"Dictionary not found at {path}. Run scripts/build_dictionary.py first."
            )
        # read-only URI connection so we can't accidentally mutate
        uri = f"file:{path.as_posix()}?mode=ro"
        self._conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
        self._by_length: dict[int, list[Word]] = {}

    def _load_length(self, length: int) -> list[Word]:
        cached = self._by_length.get(length)
        if cached is not None:
            return cached
        cur = self._conn.execute(
            "SELECT word, w, zipf FROM words WHERE length = ?",
            (length,),
        )
        words = [Word(w_, w_w, w_z) for (w_, w_w, w_z) in cur.fetchall()]
        self._by_length[length] = words
        return words

    def candidates(
        self,
        length: int,
        pattern: str | None = None,
        w: int | None = None,
    ) -> list[Word]:
        """Words of `length` matching `pattern` (with '.' wildcards) and optional bin `w`.

        Letters in `pattern` must already be lowercase a-z; '.' matches any letter.
        """
        if pattern is not None and len(pattern) != length:
            raise ValueError(f"pattern length {len(pattern)} != length {length}")

        words = self._load_length(length)
        if pattern is not None and pattern.count(".") < length:
            regex = re.compile(f"^{pattern}$")
            words = [x for x in words if regex.match(x.word)]
        if w is not None:
            words = [x for x in words if x.w == w]
        return words

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "Dictionary":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
