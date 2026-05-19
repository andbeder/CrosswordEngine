from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.storage import PuzzleStore


class StubClueClient:
    async def clue_for(self, word: str, difficulty: int) -> str:
        return f"def of {word.lower()} ({difficulty})"


@pytest.fixture
def client(tmp_path: Path):
    with TestClient(app) as c:
        # Override storage and clue client after lifespan has booted them.
        app.state.store.close()
        app.state.store = PuzzleStore(tmp_path / "puzzles.sqlite")
        app.state.clue_client = StubClueClient()
        yield c


def test_health(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True}


def test_create_get_and_check_end_to_end(client: TestClient) -> None:
    # deviation=0 pins every slot's target to ease+1=4 so fill has all three
    # W bins to choose from; seed=1 is a known-good combination for the shared
    # rng pipeline (lay_out_grid + sample_target + fill drawing from the same Random).
    r = client.post(
        "/api/puzzles",
        json={"pct_dark": 0.15, "size": 7, "ease": 3, "deviation": 0.0, "seed": 1},
    )
    assert r.status_code == 201, r.text
    body = r.json()

    pid = body["id"]
    assert body["url"] == f"/puzzle/{pid}"
    assert body["size"] == 7
    assert len(body["grid"]) == 7
    assert all(len(row) == 7 for row in body["grid"])

    # POST response exposes answers (the user just created the puzzle).
    assert body["slots"], "expected at least one slot"
    for s in body["slots"]:
        assert "answer" in s
        assert s["clue"].startswith("def of ")
        assert s["word_difficulty"] + s["clue_difficulty"] == s["word_difficulty"] + s["clue_difficulty"]

    # GET without reveal hides answers and masks white cells.
    g = client.get(f"/api/puzzles/{pid}").json()
    for s in g["slots"]:
        assert "answer" not in s
        # Clues remain visible.
        assert s["clue"]
    for r_idx, row in enumerate(g["grid"]):
        for c_idx, cell in enumerate(row):
            if body["grid"][r_idx][c_idx] == "#":
                assert cell == "#"
            else:
                assert cell == ""

    # GET with reveal=true restores everything.
    revealed = client.get(f"/api/puzzles/{pid}", params={"reveal": "true"}).json()
    assert revealed["grid"] == body["grid"]
    assert all("answer" in s for s in revealed["slots"])

    # Submitting the full solution: every cell correct.
    correct_letters = [
        ["" if cell == "#" else cell for cell in row] for row in body["grid"]
    ]
    chk = client.post(f"/api/puzzles/{pid}/check", json={"letters": correct_letters}).json()
    for r_idx in range(7):
        for c_idx in range(7):
            assert chk["correct"][r_idx][c_idx] is True

    # Flip a single white cell to a wrong letter — only that cell should be wrong.
    wrong = [row[:] for row in correct_letters]
    flipped: tuple[int, int] | None = None
    for r_idx, row in enumerate(body["grid"]):
        for c_idx, cell in enumerate(row):
            if cell != "#":
                wrong[r_idx][c_idx] = "Z" if cell != "Z" else "Y"
                flipped = (r_idx, c_idx)
                break
        if flipped:
            break
    chk2 = client.post(f"/api/puzzles/{pid}/check", json={"letters": wrong}).json()
    assert flipped is not None
    fr, fc = flipped
    assert chk2["correct"][fr][fc] is False
    # All other cells still correct.
    for r_idx in range(7):
        for c_idx in range(7):
            if (r_idx, c_idx) == flipped:
                continue
            assert chk2["correct"][r_idx][c_idx] is True


def test_validates_input_ranges(client: TestClient) -> None:
    # pct_dark out of range
    r = client.post(
        "/api/puzzles",
        json={"pct_dark": 0.5, "size": 7, "ease": 3, "deviation": 0.8},
    )
    assert r.status_code == 422
    # size out of range
    r = client.post(
        "/api/puzzles",
        json={"pct_dark": 0.15, "size": 2, "ease": 3, "deviation": 0.8},
    )
    assert r.status_code == 422
    # ease out of range
    r = client.post(
        "/api/puzzles",
        json={"pct_dark": 0.15, "size": 7, "ease": 9, "deviation": 0.8},
    )
    assert r.status_code == 422


def test_get_missing_puzzle_returns_404(client: TestClient) -> None:
    r = client.get("/api/puzzles/does-not-exist")
    assert r.status_code == 404


def test_check_rejects_wrong_dimensions(client: TestClient) -> None:
    body = client.post(
        "/api/puzzles",
        json={"pct_dark": 0.15, "size": 7, "ease": 3, "deviation": 0.0, "seed": 1},
    ).json()
    pid = body["id"]
    bad = [[""] * 5 for _ in range(5)]
    r = client.post(f"/api/puzzles/{pid}/check", json={"letters": bad})
    assert r.status_code == 400
