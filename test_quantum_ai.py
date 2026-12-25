"""Tests for QuantumAI, StrategyEvaluator, difficulty tiers, reproducibility, and speed."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient

from main import create_app
from quantum_ai import QuantumAI
from quantum_engine import QuantumTicTacToeEngine
from strategy_evaluator import QuantumGameSnapshot, evaluate_candidate_move


def test_ai_recognizes_guaranteed_winning_collapse() -> None:
    # Construct a snapshot where O has spooky moves (0,1) and (1,2), and X has (3,4)
    snap = QuantumGameSnapshot(
        board=[None] * 9,
        edges=[
            {"move_id": 1, "player": "X", "cell_a": 3, "cell_b": 4},
            {"move_id": 2, "player": "O", "cell_a": 0, "cell_b": 1},
            {"move_id": 3, "player": "X", "cell_a": 6, "cell_b": 7},
            {"move_id": 4, "player": "O", "cell_a": 1, "cell_b": 2},
        ],
        current_player="O",
        move_count=4,
    )

    # Note: (0, 2) closes 3-cycle {0, 1, 2} where O owns all 3 cycle edges?
    # Wait: move 2 (O: 0,1), move 4 (O: 1,2), plus candidate (O: 0,2) -> ALL 3 cells get O in BOTH orientations!
    ev = evaluate_candidate_move(snap, 0, 2, "O")
    assert ev["triggers_collapse"] is True
    assert ev["collapse_branches_evaluated"] == 2
    assert ev["win_probability"] == 1.0

    for diff in ("beginner", "intermediate", "advanced"):
        ai = QuantumAI(difficulty=diff, seed=42)
        decision = ai.select_move_from_snapshot(snap)
        # Closing {0,1}, {1,2}, or {0,2} collapses component {0,1,2} to three O marks
        assert {decision["cell_a"], decision["cell_b"]} in ({0, 1}, {1, 2}, {0, 2})
        assert decision["explanation"]["difficulty"] == diff
        assert decision["explanation"]["win_probability"] == 1.0
        assert len(decision["explanation"]["reasons"]) >= 1

    # Unique winning 2-cycle: classical O on 2, spooky O on (0, 1) -> ONLY (0, 1) guarantees win
    unique_snap = QuantumGameSnapshot(
        board=[None, None, "O", "X", "X", None, None, None, None],
        edges=[
            {"move_id": 5, "player": "O", "cell_a": 0, "cell_b": 1},
        ],
        current_player="O",
        move_count=5,
    )
    for diff in ("beginner", "intermediate", "advanced"):
        decision = QuantumAI(difficulty=diff, seed=42).select_move_from_snapshot(unique_snap)
        assert {decision["cell_a"], decision["cell_b"]} == {0, 1}
        assert decision["explanation"]["win_probability"] == 1.0


def test_ai_never_accesses_hidden_quantum_circuit_data() -> None:
    eng = QuantumTicTacToeEngine()
    eng.make_move(0, 1)  # X
    eng.make_move(3, 4)  # O
    eng.make_move(1, 2)  # X

    snap = QuantumGameSnapshot.from_engine(eng)
    # Remove circuit_service access by verifying select_move_from_snapshot matches select_move
    ai1 = QuantumAI(difficulty="intermediate", seed=77)
    ai2 = QuantumAI(difficulty="intermediate", seed=77)

    d_engine = ai1.select_move(eng)
    d_snap = ai2.select_move_from_snapshot(snap)
    assert d_engine["cell_a"] == d_snap["cell_a"]
    assert d_engine["cell_b"] == d_snap["cell_b"]
    assert d_engine["explanation"]["expected_value"] == d_snap["explanation"]["expected_value"]


def test_ai_reproducibility_and_performance_limits() -> None:
    eng = QuantumTicTacToeEngine()
    eng.make_move(0, 4)

    # Reproducible across all 3 difficulties
    for diff in ("beginner", "intermediate", "advanced"):
        d1 = QuantumAI(difficulty=diff, seed=123).select_move(eng)
        d2 = QuantumAI(difficulty=diff, seed=123).select_move(eng)
        assert (d1["cell_a"], d1["cell_b"]) == (d2["cell_a"], d2["cell_b"])
        assert d1["explanation"]["top_candidates"] == d2["explanation"]["top_candidates"]

    # Advanced rollout budget keeps latency responsive (< 1000 ms)
    t0 = time.perf_counter()
    adv = QuantumAI(difficulty="advanced", seed=99).select_move(eng)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 1000.0
    assert adv["explanation"]["rollouts_run"] > 0
    assert adv["explanation"]["candidates_evaluated"] == 36


def test_ai_api_difficulties_and_legal_moves() -> None:
    client = TestClient(create_app())

    for diff in ("beginner", "intermediate", "advanced"):
        created = client.post(
            "/games",
            json={"mode": "quantum", "opponent": "ai", "difficulty": diff, "ai_seed": 42},
        )
        assert created.status_code == 201
        gid = created.json()["game_id"]
        assert created.json()["difficulty"] == diff

        resp = client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 4})
        assert resp.status_code == 200
        state = resp.json()
        assert state["difficulty"] == diff
        assert state["ai_move"] is not None
        assert state["ai_move"]["player"] == "O"
        a, b = state["ai_move"]["cell_a"], state["ai_move"]["cell_b"]
        assert 0 <= a <= 8 and 0 <= b <= 8 and a != b

        exp = state["ai_move"]["explanation"]
        assert exp["difficulty"] == diff
        assert exp["selected_move"] == {"cell_a": a, "cell_b": b}
        assert len(exp["reasons"]) >= 1
        assert isinstance(exp["summary"], str) and len(exp["summary"]) > 0
        assert len(exp["top_candidates"]) >= 1
