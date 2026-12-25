"""Tests for Quantum Tic-Tac-Toe engine, session isolation, and FastAPI routers."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from backend.config import load_settings
from backend.game_manager import GameManager, SessionNotFoundError
from main import create_app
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
    assert len(eng.measurement_results) == 1

    # All 4 cells in the connected component (0, 1, 2, 3) should now be locked
    for cell in (0, 1, 2, 3):
        assert eng.board[cell] in ("X", "O")
    for cell in range(4, 9):
        assert eng.board[cell] is None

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
    assert len(state["measurement_results"]) == 2
    for cell in (3, 4, 5):
        assert state["classical_marks"][cell] in ("X", "O")


def test_classical_only_win_and_draw() -> None:
    eng = QuantumTicTacToeEngine()
    eng.apply_quantum_move(0, 1, "X", 1)
    eng.apply_quantum_move(1, 2, "X", 2)
    assert eng.check_winner() is None

    eng.reset()
    eng.board = ["X", "X", "X", "O", "O", None, None, None, None]
    assert eng.check_winner() == "X"
    assert eng.winning_line == [0, 1, 2]

    eng.reset()
    eng.board = ["O", "X", "X", None, "O", None, "X", None, "O"]
    assert eng.check_winner() == "O"
    assert eng.winning_line == [0, 4, 8]

    eng.reset()
    eng.board = ["X", "O", "X", "X", "O", "O", "O", "X", "X"]
    assert eng.check_winner() == "DRAW"


def test_legacy_endpoints_and_cors() -> None:
    client = TestClient(create_app())

    res = client.post("/new-game")
    assert res.status_code == 200
    data = res.json()
    assert data["game_id"] == "default"
    assert data["current_player"] == "X"
    assert data["classical_marks"] == [None] * 9
    assert len(data["quantum_marks"]) == 9

    res_state = client.get("/state", headers={"Origin": "http://localhost:3000"})
    assert res_state.status_code == 200
    assert res_state.headers.get("access-control-allow-origin") == "http://localhost:3000"

    bad_same = client.post("/move", json={"cell_a": 2, "cell_b": 2})
    assert bad_same.status_code == 400

    bad_range = client.post("/move", json={"cell_a": 0, "cell_b": 9})
    assert bad_range.status_code == 422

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

    bad_collapsed = client.post("/move", json={"cell_a": 0, "cell_b": 4})
    assert bad_collapsed.status_code == 400

    res_circ = client.get("/circuit")
    assert res_circ.status_code == 200
    circ_json = res_circ.json()
    assert circ_json["game_id"] == "default"
    assert "q_0:" in circ_json["circuit"]
    assert "m_0:" in circ_json["circuit"]
    assert circ_json["num_qubits"] == 18
    assert circ_json["num_clbits"] == 9
    assert client.get("/state").json()["move_count"] == 2


def test_three_move_loop_event_log_and_win_detection() -> None:
    client = TestClient(create_app())
    reset_res = client.post("/new-game")
    assert reset_res.status_code == 200
    assert len(reset_res.json()["event_log"]) == 1
    assert reset_res.json()["event_log"][0]["type"] == "info"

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

    # Deterministic classical win flow for X
    client.post("/new-game")
    client.post("/move", json={"cell_a": 0, "cell_b": 1})  # X1
    client.post("/move", json={"cell_a": 3, "cell_b": 4})  # O2
    client.post("/move", json={"cell_a": 1, "cell_b": 2})  # X3
    client.post("/move", json={"cell_a": 4, "cell_b": 5})  # O4
    win_state = client.post("/move", json={"cell_a": 2, "cell_b": 0}).json()  # X5

    assert win_state["last_collapse"] is not None
    assert win_state["classical_marks"][0:3] == ["X", "X", "X"]
    assert win_state["winner"] == "X"
    assert win_state["winning_line"] == [0, 1, 2]
    assert win_state["game_over"] is True
    assert win_state["event_log"][-1]["type"] == "win"
    assert "Player X wins" in win_state["event_log"][-1]["message"]


def test_create_multiple_independent_games_and_cross_session_isolation() -> None:
    client = TestClient(create_app())

    g1 = client.post("/games").json()
    g2 = client.post("/games").json()
    g3 = client.post("/games", json={"game_id": "lab-room-1"}).json()

    assert g1["game_id"] != g2["game_id"]
    assert g3["game_id"] == "lab-room-1"

    # Duplicate custom ID must return 409 Conflict
    dup = client.post("/games", json={"game_id": "lab-room-1"})
    assert dup.status_code == 409

    listing = client.get("/games").json()
    assert listing["count"] == 3

    # Play moves and collapse/win inside game 1
    client.post(f"/games/{g1['game_id']}/move", json={"cell_a": 0, "cell_b": 1})  # X1
    client.post(f"/games/{g1['game_id']}/move", json={"cell_a": 3, "cell_b": 4})  # O2
    client.post(f"/games/{g1['game_id']}/move", json={"cell_a": 1, "cell_b": 2})  # X3
    client.post(f"/games/{g1['game_id']}/move", json={"cell_a": 4, "cell_b": 5})  # O4
    g1_win = client.post(f"/games/{g1['game_id']}/move", json={"cell_a": 2, "cell_b": 0}).json()

    assert g1_win["winner"] == "X"
    assert g1_win["move_count"] == 5
    assert len(g1_win["measurement_results"]) == 1

    # Game 2 must remain completely untouched
    g2_state = client.get(f"/games/{g2['game_id']}").json()
    assert g2_state["classical_marks"] == [None] * 9
    assert g2_state["move_count"] == 0
    assert g2_state["current_player"] == "X"
    assert g2_state["winner"] is None
    assert g2_state["graph"]["edges"] == []
    assert g2_state["measurement_results"] == []
    assert len(g2_state["event_log"]) == 1

    g2_circ = client.get(f"/games/{g2['game_id']}/circuit").json()
    assert g2_circ["depth"] == 0

    # Play a different move in Game 2 and verify Game 3 stays untouched
    g2_after = client.post(f"/games/{g2['game_id']}/move", json={"cell_a": 6, "cell_b": 8}).json()
    assert g2_after["move_count"] == 1
    assert g2_after["current_player"] == "O"
    assert g2_after["graph"]["edges"] == [
        {"source": 6, "target": 8, "move_id": 1, "player": "X"}
    ]

    g3_state = client.get(f"/games/{g3['game_id']}").json()
    assert g3_state["move_count"] == 0
    assert g3_state["graph"]["edges"] == []


def test_reset_one_session_does_not_affect_other_sessions() -> None:
    client = TestClient(create_app())
    s1 = client.post("/games").json()["game_id"]
    s2 = client.post("/games").json()["game_id"]

    client.post(f"/games/{s1}/move", json={"cell_a": 0, "cell_b": 4})
    client.post(f"/games/{s1}/move", json={"cell_a": 0, "cell_b": 4})  # collapse in s1
    client.post(f"/games/{s2}/move", json={"cell_a": 2, "cell_b": 6})

    # Reset s1 only
    reset_s1 = client.post(f"/games/{s1}/reset").json()
    assert reset_s1["move_count"] == 0
    assert reset_s1["classical_marks"] == [None] * 9
    assert reset_s1["current_player"] == "X"
    assert reset_s1["measurement_results"] == []
    assert len(reset_s1["event_log"]) == 1

    # s2 must retain its move and state
    s2_state = client.get(f"/games/{s2}").json()
    assert s2_state["move_count"] == 1
    assert s2_state["current_player"] == "O"
    assert s2_state["graph"]["edges"] == [
        {"source": 2, "target": 6, "move_id": 1, "player": "X"}
    ]


def test_invalid_game_ids_and_session_deletion() -> None:
    client = TestClient(create_app())

    assert client.get("/games/missing-id").status_code == 404
    assert client.post("/games/missing-id/reset").status_code == 404
    assert client.post("/games/missing-id/move", json={"cell_a": 0, "cell_b": 1}).status_code == 404
    assert client.get("/games/missing-id/circuit").status_code == 404
    assert client.delete("/games/missing-id").status_code == 404
    assert client.get("/state?game_id=missing-id").status_code == 404

    created = client.post("/games").json()
    gid = created["game_id"]

    deleted = client.delete(f"/games/{gid}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert client.get(f"/games/{gid}").status_code == 404

    # Direct GameManager unit check
    mgr = GameManager()
    with pytest.raises(SessionNotFoundError):
        mgr.get_session("nope")


def test_session_invalid_moves() -> None:
    client = TestClient(create_app())
    gid = client.post("/games").json()["game_id"]

    # Same cell
    assert client.post(f"/games/{gid}/move", json={"cell_a": 4, "cell_b": 4}).status_code == 400
    # Out of range
    assert client.post(f"/games/{gid}/move", json={"cell_a": -1, "cell_b": 4}).status_code == 422
    assert client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 9}).status_code == 422

    # Collapse cells 0 and 1, then reject moves targeting collapsed cell or after game win
    client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 1})
    client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 1})
    assert client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 2}).status_code == 400


def test_environment_based_cors_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CORS_ORIGINS", "*,https://quantum.example.com")
    prod_settings = load_settings()
    assert prod_settings.cors_origins == ["https://quantum.example.com"]
    assert prod_settings.cors_allow_credentials is True

    prod_client = TestClient(create_app(prod_settings))
    allowed = prod_client.get("/health", headers={"Origin": "https://quantum.example.com"})
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "https://quantum.example.com"

    blocked = prod_client.get("/health", headers={"Origin": "https://evil.example.com"})
    assert blocked.status_code == 200
    assert "access-control-allow-origin" not in blocked.headers
