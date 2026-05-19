import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";
import { useParams } from "react-router-dom";
import {
  ApiError,
  checkPuzzle,
  getPuzzle,
  type Direction,
  type PuzzleDto,
  type SlotDto,
} from "../api";

type CellRef = HTMLInputElement | null;

interface CellSlotIds {
  acrossId: number | null;
  downId: number | null;
}

const storageKey = (id: string) => `crossword:${id}:letters`;

export default function Solver() {
  const { id = "" } = useParams<{ id: string }>();
  const [puzzle, setPuzzle] = useState<PuzzleDto | null>(null);
  const [letters, setLetters] = useState<string[][]>([]);
  const [wrong, setWrong] = useState<boolean[][]>([]);
  const [cursor, setCursor] = useState<{ row: number; col: number }>({
    row: 0,
    col: 0,
  });
  const [direction, setDirection] = useState<Direction>("across");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [shareCopied, setShareCopied] = useState(false);

  const inputRefs = useRef<CellRef[][]>([]);
  const clueRefs = useRef<Record<string, HTMLLIElement | null>>({});

  // Load puzzle.
  useEffect(() => {
    let cancelled = false;
    setPuzzle(null);
    setError(null);
    getPuzzle(id)
      .then((p) => {
        if (cancelled) return;
        setPuzzle(p);
        const blank = emptyLetters(p);
        const persisted = loadLetters(id, p.size);
        setLetters(persisted ?? blank);
        setWrong(blankBoolGrid(p.size));
        const first = firstWhiteCell(p);
        if (first) setCursor(first);
      })
      .catch((e) => {
        if (cancelled) return;
        setError(e instanceof ApiError ? `Failed to load puzzle (${e.status})` : String(e));
      });
    return () => {
      cancelled = true;
    };
  }, [id]);

  // Persist letters.
  useEffect(() => {
    if (!puzzle) return;
    try {
      localStorage.setItem(storageKey(id), JSON.stringify(letters));
    } catch {
      // localStorage may be unavailable in some contexts; ignore.
    }
  }, [letters, id, puzzle]);

  // Cell→slot lookup.
  const cellSlots = useMemo<Map<string, CellSlotIds>>(() => {
    const map = new Map<string, CellSlotIds>();
    if (!puzzle) return map;
    for (const s of puzzle.slots) {
      for (let i = 0; i < s.length; i++) {
        const r = s.direction === "across" ? s.row : s.row + i;
        const c = s.direction === "across" ? s.col + i : s.col;
        const key = `${r},${c}`;
        const cur = map.get(key) ?? { acrossId: null, downId: null };
        if (s.direction === "across") cur.acrossId = s.id;
        else cur.downId = s.id;
        map.set(key, cur);
      }
    }
    return map;
  }, [puzzle]);

  // Number labels: which slot starts at each cell.
  const startNumbers = useMemo<Map<string, number>>(() => {
    const map = new Map<string, number>();
    if (!puzzle) return map;
    for (const s of puzzle.slots) {
      const key = `${s.row},${s.col}`;
      if (!map.has(key)) map.set(key, s.number);
    }
    return map;
  }, [puzzle]);

  const activeSlot = useMemo<SlotDto | null>(() => {
    if (!puzzle) return null;
    const ids = cellSlots.get(`${cursor.row},${cursor.col}`);
    if (!ids) return null;
    const sid = direction === "across" ? ids.acrossId : ids.downId;
    if (sid == null) return null;
    return puzzle.slots.find((s) => s.id === sid) ?? null;
  }, [puzzle, cellSlots, cursor, direction]);

  // Highlighted cells = the active slot's cells.
  const highlightedCells = useMemo<Set<string>>(() => {
    const set = new Set<string>();
    if (!activeSlot) return set;
    for (let i = 0; i < activeSlot.length; i++) {
      const r = activeSlot.direction === "across" ? activeSlot.row : activeSlot.row + i;
      const c = activeSlot.direction === "across" ? activeSlot.col + i : activeSlot.col;
      set.add(`${r},${c}`);
    }
    return set;
  }, [activeSlot]);

  // Focus the cell at the cursor.
  useEffect(() => {
    if (!puzzle) return;
    const node = inputRefs.current[cursor.row]?.[cursor.col];
    if (node) node.focus({ preventScroll: false });
  }, [cursor, puzzle]);

  // Scroll active clue into view.
  useEffect(() => {
    if (!activeSlot) return;
    const key = `${activeSlot.direction}:${activeSlot.id}`;
    clueRefs.current[key]?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [activeSlot]);

  const isBlack = useCallback(
    (r: number, c: number) => puzzle?.grid[r]?.[c] === "#",
    [puzzle],
  );

  const moveCursor = useCallback(
    (dr: number, dc: number) => {
      if (!puzzle) return;
      let r = cursor.row + dr;
      let c = cursor.col + dc;
      while (r >= 0 && r < puzzle.size && c >= 0 && c < puzzle.size) {
        if (!isBlack(r, c)) {
          setCursor({ row: r, col: c });
          return;
        }
        r += dr;
        c += dc;
      }
    },
    [puzzle, cursor, isBlack],
  );

  const advance = useCallback(
    (forward: boolean) => {
      const step = forward ? 1 : -1;
      if (direction === "across") moveCursor(0, step);
      else moveCursor(step, 0);
    },
    [direction, moveCursor],
  );

  const placeLetter = useCallback(
    (letter: string) => {
      if (!puzzle) return;
      setLetters((prev) => {
        const next = prev.map((row) => row.slice());
        next[cursor.row][cursor.col] = letter;
        return next;
      });
      // Clear wrong flag for this cell on edit.
      setWrong((prev) => {
        if (!prev[cursor.row]?.[cursor.col]) return prev;
        const next = prev.map((row) => row.slice());
        next[cursor.row][cursor.col] = false;
        return next;
      });
      advance(true);
    },
    [puzzle, cursor, advance],
  );

  const eraseAtCursor = useCallback(() => {
    if (!puzzle) return;
    setLetters((prev) => {
      const cur = prev[cursor.row]?.[cursor.col];
      if (cur === "") {
        // already empty — move back, clear that.
        advance(false);
        return prev;
      }
      const next = prev.map((row) => row.slice());
      next[cursor.row][cursor.col] = "";
      return next;
    });
  }, [puzzle, cursor, advance]);

  const onKeyDown = useCallback(
    (e: ReactKeyboardEvent<HTMLInputElement>) => {
      if (!puzzle) return;
      const k = e.key;
      if (k === "ArrowLeft") {
        e.preventDefault();
        if (direction !== "across") setDirection("across");
        else moveCursor(0, -1);
        return;
      }
      if (k === "ArrowRight") {
        e.preventDefault();
        if (direction !== "across") setDirection("across");
        else moveCursor(0, 1);
        return;
      }
      if (k === "ArrowUp") {
        e.preventDefault();
        if (direction !== "down") setDirection("down");
        else moveCursor(-1, 0);
        return;
      }
      if (k === "ArrowDown") {
        e.preventDefault();
        if (direction !== "down") setDirection("down");
        else moveCursor(1, 0);
        return;
      }
      if (k === "Backspace") {
        e.preventDefault();
        eraseAtCursor();
        return;
      }
      if (k === " ") {
        e.preventDefault();
        setDirection((d) => (d === "across" ? "down" : "across"));
        return;
      }
      if (k === "Tab") {
        e.preventDefault();
        gotoNextSlot(e.shiftKey ? -1 : 1);
        return;
      }
      if (/^[a-zA-Z]$/.test(k)) {
        e.preventDefault();
        placeLetter(k.toUpperCase());
      }
    },
    [puzzle, direction, moveCursor, eraseAtCursor, placeLetter],
  );

  const gotoNextSlot = useCallback(
    (delta: 1 | -1) => {
      if (!puzzle || !activeSlot) return;
      const idx = puzzle.slots.findIndex((s) => s.id === activeSlot.id);
      if (idx < 0) return;
      const next =
        puzzle.slots[(idx + delta + puzzle.slots.length) % puzzle.slots.length];
      setDirection(next.direction);
      setCursor({ row: next.row, col: next.col });
    },
    [puzzle, activeSlot],
  );

  const onCellClick = useCallback(
    (r: number, c: number) => {
      if (isBlack(r, c)) return;
      if (cursor.row === r && cursor.col === c) {
        setDirection((d) => (d === "across" ? "down" : "across"));
      } else {
        setCursor({ row: r, col: c });
      }
    },
    [cursor, isBlack],
  );

  const onClueClick = useCallback((slot: SlotDto) => {
    setDirection(slot.direction);
    setCursor({ row: slot.row, col: slot.col });
  }, []);

  // Toolbar actions.
  const doCheck = useCallback(async () => {
    if (!puzzle) return;
    setBusy(true);
    setError(null);
    try {
      const { correct } = await checkPuzzle(id, letters);
      const w = correct.map((row, r) =>
        row.map((ok, c) => !ok && !isBlack(r, c) && letters[r][c] !== ""),
      );
      setWrong(w);
    } catch (e) {
      setError(e instanceof ApiError ? `Check failed (${e.status})` : String(e));
    } finally {
      setBusy(false);
    }
  }, [id, puzzle, letters, isBlack]);

  const doRevealCell = useCallback(async () => {
    if (!puzzle) return;
    setBusy(true);
    setError(null);
    try {
      const revealed = await getPuzzle(id, true);
      const letter = revealed.grid[cursor.row][cursor.col];
      if (letter && letter !== "#") {
        setLetters((prev) => {
          const next = prev.map((row) => row.slice());
          next[cursor.row][cursor.col] = letter;
          return next;
        });
        setWrong((prev) => {
          if (!prev[cursor.row]?.[cursor.col]) return prev;
          const next = prev.map((row) => row.slice());
          next[cursor.row][cursor.col] = false;
          return next;
        });
      }
    } catch (e) {
      setError(e instanceof ApiError ? `Reveal failed (${e.status})` : String(e));
    } finally {
      setBusy(false);
    }
  }, [id, puzzle, cursor]);

  const doRevealAll = useCallback(async () => {
    if (!puzzle) return;
    setBusy(true);
    setError(null);
    try {
      const revealed = await getPuzzle(id, true);
      setLetters(
        revealed.grid.map((row) => row.map((cell) => (cell === "#" ? "" : cell))),
      );
      setWrong(blankBoolGrid(puzzle.size));
    } catch (e) {
      setError(e instanceof ApiError ? `Reveal failed (${e.status})` : String(e));
    } finally {
      setBusy(false);
    }
  }, [id, puzzle]);

  const doClear = useCallback(() => {
    if (!puzzle) return;
    setLetters(emptyLetters(puzzle));
    setWrong(blankBoolGrid(puzzle.size));
  }, [puzzle]);

  const doCopyShare = useCallback(async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setShareCopied(true);
      setTimeout(() => setShareCopied(false), 1500);
    } catch {
      // Some browsers block clipboard without HTTPS — show the URL inline.
      setError(`Copy failed. URL: ${window.location.href}`);
    }
  }, []);

  if (error && !puzzle) return <main><p className="error">{error}</p></main>;
  if (!puzzle) return <main><p className="status">Loading puzzle…</p></main>;

  // Build the grid.
  const size = puzzle.size;
  inputRefs.current = Array.from({ length: size }, (_, r) =>
    Array.from({ length: size }, (_, c) => inputRefs.current[r]?.[c] ?? null),
  );

  const acrossSlots = puzzle.slots.filter((s) => s.direction === "across");
  const downSlots = puzzle.slots.filter((s) => s.direction === "down");

  return (
    <main>
      <h1>Puzzle {puzzle.id}</h1>
      <div className="toolbar">
        <button onClick={doCheck} disabled={busy}>Check</button>
        <button onClick={doRevealCell} disabled={busy}>Reveal cell</button>
        <button onClick={doRevealAll} disabled={busy}>Reveal puzzle</button>
        <button onClick={doClear} disabled={busy}>Clear</button>
        <button onClick={doCopyShare} disabled={busy}>
          {shareCopied ? "Copied!" : "Copy share link"}
        </button>
      </div>
      {error && <p className="error">{error}</p>}

      <div className="solver">
        <div
          className="grid"
          style={{ gridTemplateColumns: `repeat(${size}, 36px)` }}
        >
          {Array.from({ length: size }, (_, r) =>
            Array.from({ length: size }, (_, c) => {
              const key = `${r},${c}`;
              const black = isBlack(r, c);
              const classes = ["cell"];
              if (black) classes.push("black");
              else if (highlightedCells.has(key)) classes.push("highlight");
              if (!black && cursor.row === r && cursor.col === c)
                classes.push("cursor");
              if (!black && wrong[r]?.[c]) classes.push("wrong");

              const num = startNumbers.get(key);

              return (
                <div
                  key={key}
                  className={classes.join(" ")}
                  onClick={() => onCellClick(r, c)}
                >
                  {!black && num != null && <span className="num">{num}</span>}
                  {!black && (
                    <input
                      ref={(el) => {
                        inputRefs.current[r][c] = el;
                      }}
                      value={letters[r]?.[c] ?? ""}
                      onChange={() => { /* keys handled in onKeyDown */ }}
                      onKeyDown={onKeyDown}
                      onFocus={() => setCursor({ row: r, col: c })}
                      maxLength={1}
                      aria-label={`Row ${r + 1} column ${c + 1}`}
                    />
                  )}
                </div>
              );
            }),
          )}
        </div>

        <div className="clues">
          <div>
            <h2>Across</h2>
            <ul className="clue-list">
              {acrossSlots.map((s) => (
                <ClueItem
                  key={s.id}
                  slot={s}
                  active={activeSlot?.id === s.id}
                  onClick={() => onClueClick(s)}
                  refSetter={(el) => {
                    clueRefs.current[`across:${s.id}`] = el;
                  }}
                />
              ))}
            </ul>
          </div>
          <div>
            <h2>Down</h2>
            <ul className="clue-list">
              {downSlots.map((s) => (
                <ClueItem
                  key={s.id}
                  slot={s}
                  active={activeSlot?.id === s.id}
                  onClick={() => onClueClick(s)}
                  refSetter={(el) => {
                    clueRefs.current[`down:${s.id}`] = el;
                  }}
                />
              ))}
            </ul>
          </div>
        </div>
      </div>
    </main>
  );
}

function ClueItem({
  slot,
  active,
  onClick,
  refSetter,
}: {
  slot: SlotDto;
  active: boolean;
  onClick: () => void;
  refSetter: (el: HTMLLIElement | null) => void;
}) {
  return (
    <li
      ref={refSetter}
      className={active ? "active" : ""}
      onClick={onClick}
    >
      <span className="num">{slot.number}.</span>{" "}
      <span className={slot.clue_available ? "" : "unavailable"}>{slot.clue}</span>
    </li>
  );
}

function emptyLetters(puzzle: PuzzleDto): string[][] {
  return puzzle.grid.map((row) => row.map(() => ""));
}

function blankBoolGrid(size: number): boolean[][] {
  return Array.from({ length: size }, () => Array.from({ length: size }, () => false));
}

function firstWhiteCell(puzzle: PuzzleDto): { row: number; col: number } | null {
  for (let r = 0; r < puzzle.size; r++) {
    for (let c = 0; c < puzzle.size; c++) {
      if (puzzle.grid[r][c] !== "#") return { row: r, col: c };
    }
  }
  return null;
}

function loadLetters(id: string, size: number): string[][] | null {
  try {
    const raw = localStorage.getItem(storageKey(id));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed) || parsed.length !== size) return null;
    for (const row of parsed) {
      if (!Array.isArray(row) || row.length !== size) return null;
    }
    return parsed as string[][];
  } catch {
    return null;
  }
}
