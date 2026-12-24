"""Tests for Quantum Tic-Tac-Toe engine and FastAPI endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from main import app, engine
from quantum_engine import QuantumTicTacToeEngine


def test_initial_engine_state() -> None:
    eng = QuantumTicTacToeEngine()
    assert eng.board == [None] * 9
    assert list(eng.graph.nodes()) == list(range(9))
    assert eng.graph.number_of_edges() == 0
    assert eng.qc.num_qubits == 18
    assert eng.qc.num_clbits == 9
    assert eng.check_cycle() is None
    assert eng.check_winner() is None


def test_apply_quantum_move_circuit_and_graph() -> None:
    eng = QuantumTicTacToeEngine()
    eng.apply_quantum_move(0, 4, "X", 1)

    ops = eng.qc.count_ops()
    assert ops.get("h") == 1
    assert ops.get("cx") == 2
    assert ops.get("x") == 2

    assert eng.graph.has_edge(0, 4)
    edge_data = eng.graph[0][4]
    assert edge_data["move_id"] == 1
    assert edge_data["player"] == "X"
    assert eng.check_cycle() is None


def test_cycle_detection_and_collapse_with_cascade() -> None:
    eng = QuantumTicTacToeEngine()
    eng.apply_quantum_move(0, 1, "X", 1)
    eng.apply_quantum_move(1, 2, "O", 2)
    eng.apply_quantum_move(2, 3, "X", 3)  # Tail attached to cycle
    assert eng.check_cycle() is None

    eng.apply_quantum_move(2, 0, "O", 4)  # Completes 3-cycle (0-1-2)
    cycle = eng.check_cycle()
    assert cycle is not None
    assert set(cycle) == {0, 1, 2}

    result = eng.resolve_collapse(cycle)
    assert len(result["bitstring"]) == 9
    assert set(result["bitstring"]).issubset({"0", "1"})
    assert eng.graph.number_of_edges() == 0

    # All 4 cells in the connected component (0, 1, 2, 3) should now be locked
    for cell in (0, 1, 2, 3):
        assert eng.board[cell] in ("X", "O")
    for cell in range(4, 9):
        assert eng.board[cell] is None

    # Verify exact player counts from moves 1..4 (2 X's, 2 O's)
    locked_marks = [eng.board[c] for c in (0, 1, 2, 3)]
    assert locked_marks.count("X") == 2
    assert locked_marks.count("O") == 2


def test_parallel_two_cycle_collapse() -> None:
    eng = QuantumTicTacToeEngine()
    eng.apply_quantum_move(0, 1, "X", 1)
    eng.apply_quantum_move(0, 1, "O", 2)
    cycle = eng.check_cycle()
    assert cycle is not None
    assert set(cycle) == {0, 1}

    result = eng.resolve_collapse(cycle)
    assert len(result["bitstring"]) == 9
    assert eng.graph.number_of_edges() == 0
    assert {eng.board[0], eng.board[1]} == {"X", "O"}


def test_disjoint_second_collapse() -> None:
    eng = QuantumTicTacToeEngine()
    eng.make_move(0, 1)  # X
    eng.make_move(0, 1)  # O -> collapses {0, 1}
    assert eng.board[0] in ("X", "O")
    assert eng.board[1] in ("X", "O")

    eng.make_move(3, 4)  # X
    eng.make_move(4, 5)  # O
    state = eng.make_move(5, 3)  # X -> collapses {3, 4, 5}
    assert state["last_collapse"] is not None
    assert len(state["last_collapse"]["bitstring"]) == 9
    for cell in (3, 4, 5):
        assert state["classical_marks"][cell] in ("X", "O")


def test_classical_only_win_and_draw() -> None:
    eng = QuantumTicTacToeEngine()
    # Spooky marks along top row do NOT constitute a win
    eng.apply_quantum_move(0, 1, "X", 1)
    eng.apply_quantum_move(1, 2, "X", 2)
    assert eng.check_winner() is None

    # Classical row win
    eng.reset()
    eng.board = ["X", "X", "X", "O", "O", None, None, None, None]
    assert eng.check_winner() == "X"
    assert eng.winning_line == [0, 1, 2]

    # Classical diagonal win
    eng.reset()
    eng.board = ["O", "X", "X", None, "O", None, "X", None, "O"]
    assert eng.check_winner() == "O"
    assert eng.winning_line == [0, 4, 8]

    # Classical full-board draw
    eng.reset()
    eng.board = ["X", "O", "X", "X", "O", "O", "O", "X", "X"]
    assert eng.check_winner() == "DRAW"


def test_fastapi_endpoints_and_cors() -> None:
    client = TestClient(app)

    res = client.post("/new-game")
    assert res.status_code == 200
    data = res.json()
    assert data["current_player"] == "X"
    assert data["classical_marks"] == [None] * 9
    assert len(data["quantum_marks"]) == 9

    # Check CORS header
    res_state = client.get("/state", headers={"Origin": "http://localhost:3000"})
    assert res_state.status_code == 200
    assert res_state.headers.get("access-control-allow-origin") in ("*", "http://localhost:3000")

    # Invalid same-cell move
    bad_same = client.post("/move", json={"cell_a": 2, "cell_b": 2})
    assert bad_same.status_code == 400

    # Invalid out-of-range move
    bad_range = client.post("/move", json={"cell_a": 0, "cell_b": 9})
    assert bad_range.status_code == 422

    # Valid moves creating a cycle
    r1 = client.post("/move", json={"cell_a": 0, "cell_b": 1})
    assert r1.status_code == 200
    assert r1.json()["current_player"] == "O"
    assert len(r1.json()["quantum_marks"][0]) == 1

    r2 = client.post("/move", json={"cell_a": 0, "cell_b": 1})
    assert r2.status_code == 200
    collapsed = r2.json()
    assert collapsed["last_collapse"] is not None
    assert collapsed["classical_marks"][0] in ("X", "O")
    assert collapsed["classical_marks"][1] in ("X", "O")
    assert collapsed["graph"]["edges"] == []

    # Reject move onto collapsed cell
    bad_collapsed = client.post("/move", json={"cell_a": 0, "cell_b": 4})
    assert bad_collapsed.status_code == 400

    # Check /circuit endpoint
    res_circ = client.get("/circuit")
    assert res_circ.status_code == 200
    circ_json = res_circ.json()
    assert "q_0:" in circ_json["circuit"]
    assert "m_0:" in circ_json["circuit"]
    assert circ_json["num_qubits"] == 18
    assert circ_json["num_clbits"] == 9
    assert engine.move_count == 2


def test_three_move_loop_event_log_and_win_detection() -> None:
    client = TestClient(app)
    reset_res = client.post("/new-game")
    assert reset_res.status_code == 200
    assert len(reset_res.json()["event_log"]) == 1
    assert reset_res.json()["event_log"][0]["type"] == "info"

    # (0,1) -> (1,2) -> (2,0) forms a 3-cycle
    m1 = client.post("/move", json={"cell_a": 0, "cell_b": 1}).json()
    assert m1["last_collapse"] is None
    assert len(m1["graph"]["edges"]) == 1

    m2 = client.post("/move", json={"cell_a": 1, "cell_b": 2}).json()
    assert m2["last_collapse"] is None
    assert len(m2["graph"]["edges"]) == 2

    m3 = client.post("/move", json={"cell_a": 2, "cell_b": 0}).json()
    assert m3["last_collapse"] is not None
    assert set(m3["last_collapse"]["cycle_nodes"]) == {0, 1, 2}
    assert m3["graph"]["edges"] == []
    for cell in (0, 1, 2):
        assert m3["classical_marks"][cell] in ("X", "O")

    event_types = [entry["type"] for entry in m3["event_log"]]
    assert event_types == ["info", "move", "move", "move", "collapse"]

    # Force a deterministic classical win flow for X via 2-cycles on remaining rows
    client.post("/new-game")
    # X gets (0,1), O gets (3,4), X gets (1,2), O gets (4,5), X gets (2,0) -> wait:
    # Let's place X on (0,1), O on (3,4), X on (0,2), O on (3,5)... wait:
    # Easiest guaranteed X win: X plays (0,1), O plays (3,4), X plays (0,1) -> wait:
    # If X plays (0,1) and O plays (0,1), one gets 0 and one gets 1.
    # Instead: X(0,1), O(3,4), X(1,2), O(4,5), X(2,0) puts 2 X's and 1 O? No, O is on (3,4) and (4,5),
    # so cycle {0,1,2} has X1(0,1), X3(1,2), X5(2,0) -> ALL THREE cells 0, 1, 2 are X!
    client.post("/move", json={"cell_a": 0, "cell_b": 1})  # X1
    client.post("/move", json={"cell_a": 3, "cell_b": 4})  # O2
    client.post("/move", json={"cell_a": 1, "cell_b": 2})  # X3
    client.post("/move", json={"cell_a": 4, "cell_b": 5})  # O4
    win_state = client.post("/move", json={"cell_a": 2, "cell_b": 0}).json()  # X5 closes {0,1,2}

    assert win_state["last_collapse"] is not None
    assert win_state["classical_marks"][0:3] == ["X", "X", "X"]
    assert win_state["winner"] == "X"
    assert win_state["winning_line"] == [0, 1, 2]
    assert win_state["game_over"] is True
    assert win_state["event_log"][-1]["type"] == "win"
    assert "Player X wins" in win_state["event_log"][-1]["message"]

