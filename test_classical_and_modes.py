"""Tests for Classical Tic-Tac-Toe, Human-vs-AI, and mode isolation."""

from __future__ import annotations

from fastapi.testclient import TestClient

from main import create_app


def test_classical_mode_human_vs_human_win_and_draw() -> None:
    client = TestClient(create_app())
    created = client.post("/games", json={"mode": "classical", "opponent": "human"}).json()
    gid = created["game_id"]
    assert created["mode"] == "classical"
    assert created["opponent"] == "human"
    assert created["classical_marks"] == [None] * 9
    assert created["quantum_marks"] == [[] for _ in range(9)]
    assert created["graph"]["edges"] == []

    # X wins on diagonal (0, 4, 8)
    client.post(f"/games/{gid}/move", json={"cell": 0})  # X
    client.post(f"/games/{gid}/move", json={"cell": 1})  # O
    client.post(f"/games/{gid}/move", json={"cell": 4})  # X
    client.post(f"/games/{gid}/move", json={"cell": 2})  # O
    win_state = client.post(f"/games/{gid}/move", json={"cell": 8}).json()  # X

    assert win_state["winner"] == "X"
    assert win_state["winning_line"] == [0, 4, 8]
    assert win_state["game_over"] is True
    assert win_state["last_collapse"] is None
    assert win_state["measurement_results"] == []

    # Reject move after game over
    assert client.post(f"/games/{gid}/move", json={"cell": 3}).status_code == 400

    # Reset and verify draw
    client.post(f"/games/{gid}/reset")
    # Draw sequence: X(0), O(4), X(8), O(1), X(7), O(6), X(2), O(5), X(3)
    for c in (0, 4, 8, 1, 7, 6, 2, 5):
        s = client.post(f"/games/{gid}/move", json={"cell": c}).json()
        assert s["winner"] is None
    draw_state = client.post(f"/games/{gid}/move", json={"cell": 3}).json()
    assert draw_state["winner"] == "DRAW"
    assert draw_state["game_over"] is True


def test_classical_mode_human_vs_ai() -> None:
    client = TestClient(create_app())
    gid = client.post("/games", json={"mode": "classical", "opponent": "ai"}).json()["game_id"]

    # Human X plays corner 0 -> optimal Minimax AI O should respond automatically (likely center 4)
    s1 = client.post(f"/games/{gid}/move", json={"cell": 0}).json()
    assert s1["move_count"] == 2
    assert s1["ai_move"] is not None
    assert s1["ai_move"]["player"] == "O"
    assert s1["classical_marks"][0] == "X"
    assert s1["classical_marks"][s1["ai_move"]["cell"]] == "O"

    # Human X plays 1 -> AI O must block cell 2!
    s2 = client.post(f"/games/{gid}/move", json={"cell": 1}).json()
    assert s2["classical_marks"][2] == "O"


def test_quantum_mode_human_vs_ai() -> None:
    client = TestClient(create_app())
    gid = client.post("/games", json={"mode": "quantum", "opponent": "ai"}).json()["game_id"]

    s1 = client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 1}).json()
    assert s1["mode"] == "quantum"
    assert s1["opponent"] == "ai"
    assert s1["move_count"] == 2
    assert s1["ai_move"] is not None
    assert s1["ai_move"]["player"] == "O"
    assert "cell_a" in s1["ai_move"] and "cell_b" in s1["ai_move"]


def test_mode_validation_and_classical_quantum_isolation() -> None:
    client = TestClient(create_app())
    c_gid = client.post("/games", json={"mode": "classical"}).json()["game_id"]
    q_gid = client.post("/games", json={"mode": "quantum"}).json()["game_id"]

    # Classical mode rejects 2-cell quantum moves and occupied cells
    assert client.post(f"/games/{c_gid}/move", json={"cell_a": 0, "cell_b": 1}).status_code == 400
    client.post(f"/games/{c_gid}/move", json={"cell": 4})
    assert client.post(f"/games/{c_gid}/move", json={"cell": 4}).status_code == 400

    # Quantum mode rejects single-cell classical move
    assert client.post(f"/games/{q_gid}/move", json={"cell": 4}).status_code == 400

    # Quantum-only endpoints reject classical sessions cleanly with HTTP 400
    assert client.get(f"/games/{c_gid}/circuit").status_code == 400
    assert client.get(f"/games/{c_gid}/quantum-state").status_code == 400
    assert client.get(f"/games/{c_gid}/bloch-sphere").status_code == 400
    assert client.get(f"/games/{c_gid}/circuit-execution").status_code == 400
    assert client.post(f"/games/{c_gid}/simulate-measurement", json={"shots": 100}).status_code == 400
    assert (
        client.post(
            f"/games/{c_gid}/simulate-noise",
            json={"channel": "bit_flip", "probability": 0.2},
        ).status_code
        == 400
    )

    # Quantum session remains untouched and functional
    q_after = client.post(f"/games/{q_gid}/move", json={"cell_a": 0, "cell_b": 1}).json()
    assert q_after["move_count"] == 1
    assert len(q_after["graph"]["edges"]) == 1
