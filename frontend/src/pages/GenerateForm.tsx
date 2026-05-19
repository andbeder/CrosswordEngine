import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, createPuzzle, type GenerateParams } from "../api";

const DEFAULTS: GenerateParams = {
  pct_dark: 0.18,
  size: 15,
  ease: 3,
  deviation: 0.8,
  seed: null,
};

const RANGES = {
  pct_dark: { min: 0.10, max: 0.40, step: 0.01 },
  size: { min: 5, max: 21, step: 2 },
  ease: { min: 1, max: 5, step: 1 },
  deviation: { min: 0.0, max: 2.0, step: 0.1 },
};

export default function GenerateForm() {
  const nav = useNavigate();
  const [params, setParams] = useState<GenerateParams>(DEFAULTS);
  const [seedText, setSeedText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const update = <K extends keyof GenerateParams>(key: K, raw: string) => {
    const n = raw === "" ? NaN : Number(raw);
    if (Number.isNaN(n)) return;
    setParams((p) => ({ ...p, [key]: n }));
  };

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    const seedTrim = seedText.trim();
    const payload: GenerateParams = {
      ...params,
      seed: seedTrim === "" ? null : Number(seedTrim),
    };
    if (payload.seed !== null && Number.isNaN(payload.seed)) {
      setError("Seed must be an integer or blank.");
      setSubmitting(false);
      return;
    }
    try {
      const puzzle = await createPuzzle(payload);
      nav(`/puzzle/${puzzle.id}`);
    } catch (e) {
      if (e instanceof ApiError) {
        setError(describeApiError(e));
      } else {
        setError(String(e));
      }
      setSubmitting(false);
    }
  };

  return (
    <main>
      <h1>Crossword Engine</h1>
      <p className="status">
        Fill four parameters, get a crossword with LLM-generated clues at your
        target difficulty.
      </p>
      <form onSubmit={onSubmit}>
        <div className="form-grid">
          <label htmlFor="pct_dark">Black-square fraction</label>
          <div>
            <input
              id="pct_dark"
              type="number"
              {...RANGES.pct_dark}
              value={params.pct_dark}
              onChange={(e) => update("pct_dark", e.target.value)}
            />{" "}
            <span className="hint">0.10 – 0.40</span>
          </div>

          <label htmlFor="size">Grid size</label>
          <div>
            <input
              id="size"
              type="number"
              {...RANGES.size}
              value={params.size}
              onChange={(e) => update("size", e.target.value)}
            />{" "}
            <span className="hint">5 – 21 (square)</span>
          </div>

          <label htmlFor="ease">Ease (difficulty mean)</label>
          <div>
            <input
              id="ease"
              type="number"
              {...RANGES.ease}
              value={params.ease}
              onChange={(e) => update("ease", e.target.value)}
            />{" "}
            <span className="hint">1 (hardest) – 5 (easiest)</span>
          </div>

          <label htmlFor="deviation">Deviation</label>
          <div>
            <input
              id="deviation"
              type="number"
              {...RANGES.deviation}
              value={params.deviation}
              onChange={(e) => update("deviation", e.target.value)}
            />{" "}
            <span className="hint">0.0 – 2.0 (spread)</span>
          </div>

          <label htmlFor="seed">Seed (optional)</label>
          <div>
            <input
              id="seed"
              type="text"
              inputMode="numeric"
              value={seedText}
              onChange={(e) => setSeedText(e.target.value)}
              placeholder="blank = random"
            />{" "}
            <span className="hint">integer; same seed reproduces the grid</span>
          </div>
        </div>

        <div style={{ marginTop: "1.5rem" }}>
          <button type="submit" className="primary" disabled={submitting}>
            {submitting ? "Generating…" : "Generate"}
          </button>
        </div>
        {error && <p className="error">{error}</p>}
      </form>
    </main>
  );
}

function describeApiError(e: ApiError): string {
  const body = e.body as { detail?: unknown } | null;
  const detail = body?.detail;
  if (e.status === 422 && Array.isArray(detail)) {
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => {
        const field = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : "field";
        return `${String(field)}: ${d.msg ?? "invalid"}`;
      })
      .join("; ");
  }
  if (typeof detail === "object" && detail !== null && "message" in detail) {
    return String((detail as { message: unknown }).message);
  }
  if (typeof detail === "string") return detail;
  return `Request failed (${e.status})`;
}
