export type Direction = "across" | "down";

export interface SlotDto {
  id: number;
  number: number;
  direction: Direction;
  row: number;
  col: number;
  length: number;
  answer?: string;
  clue: string;
  clue_available: boolean;
  word_difficulty: number;
  clue_difficulty: number;
}

export interface PuzzleDto {
  id: string;
  url: string;
  size: number;
  grid: string[][];
  slots: SlotDto[];
  params: {
    pct_dark: number;
    size: number;
    ease: number;
    deviation: number;
    seed: number | null;
  };
  actual_pct_dark: number;
}

export interface GenerateParams {
  pct_dark: number;
  size: number;
  ease: number;
  deviation: number;
  seed?: number | null;
}

export class ApiError extends Error {
  constructor(public status: number, public body: unknown) {
    super(typeof body === "string" ? body : JSON.stringify(body));
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  const text = await res.text();
  const body = text ? JSON.parse(text) : null;
  if (!res.ok) throw new ApiError(res.status, body);
  return body as T;
}

export function createPuzzle(params: GenerateParams): Promise<PuzzleDto> {
  return request<PuzzleDto>("/api/puzzles", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export function getPuzzle(id: string, reveal = false): Promise<PuzzleDto> {
  const q = reveal ? "?reveal=true" : "";
  return request<PuzzleDto>(`/api/puzzles/${encodeURIComponent(id)}${q}`);
}

export function checkPuzzle(
  id: string,
  letters: string[][],
): Promise<{ correct: boolean[][] }> {
  return request<{ correct: boolean[][] }>(
    `/api/puzzles/${encodeURIComponent(id)}/check`,
    { method: "POST", body: JSON.stringify({ letters }) },
  );
}
