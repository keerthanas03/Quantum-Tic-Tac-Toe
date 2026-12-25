"""Tests for step-by-step Qiskit circuit execution and intermediate state inspection."""

from __future__ import annotations

import math

from fastapi.testclient import TestClient

from main import create_app


def test_circuit_execution_timeline_and_step_states_for_single_move() -> None:
    client = TestClient(create_app())
    gid = client.post("/games").json()["game_id"]

    # Place 1 move across cells (0, 1) -> H(m0), CX(m0, q0), X(m0), CX(m0, q1), X(m0)
    client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 1})

    timeline = client.get(f"/games/{gid}/circuit-execution").json()
    assert timeline["game_id"] == gid
    assert timeline["total_operations"] == 5
    assert timeline["total_depth"] == 5

    ops = timeline["operations"]
    assert [op["operation_number"] for op in ops] == [1, 2, 3, 4, 5]
    assert [op["gate_name"] for op in ops] == ["H", "CX", "X", "CX", "X"]
    assert [op["circuit_depth"] for op in ops] == [1, 2, 3, 4, 5]
    assert all(op["is_unitary"] is True for op in ops)
    assert all(op["operation_category"] == "unitary_gate" for op in ops)

    # Verify control & target qubits on CX gates
    assert ops[0]["target_label"] == "m0"
    assert ops[0]["control_qubit"] is None
    assert ops[1]["control_label"] == "m0"
    assert ops[1]["target_label"] == "q0"
    assert ops[3]["control_label"] == "m0"
    assert ops[3]["target_label"] == "q1"

    # Step 0: initial state
    s0 = client.get(f"/games/{gid}/circuit-execution/step/0").json()
    assert s0["before_state"] is None
    assert s0["after_state"]["is_pure"] is True
    assert s0["after_state"]["basis_states"][0]["probability"] == 1.0

    # Step 1: H(m0) -> 50/50 |0> and |1> on m0 (alone)
    s1 = client.get(f"/games/{gid}/circuit-execution/step/1").json()
    assert s1["current_operation"]["gate_name"] == "H"
    assert s1["before_state"]["inspected_qubit_labels"] == ["m0"]
    assert s1["after_state"]["is_pure"] is True
    probs_s1 = {b["binary"]: b["probability"] for b in s1["after_state"]["basis_states"]}
    assert math.isclose(probs_s1["0"], 0.5, abs_tol=1e-12)
    assert math.isclose(probs_s1["1"], 0.5, abs_tol=1e-12)

    # Step 5: final state of move 1 on (q0, q1, m0) -> |010> and |101>
    s5 = client.get(f"/games/{gid}/circuit-execution/step/5").json()
    assert s5["after_state"]["inspected_qubit_labels"] == ["q0", "q1", "m0"]
    probs_s5 = {b["binary"]: b["probability"] for b in s5["after_state"]["basis_states"]}
    assert math.isclose(probs_s5["010"], 0.5, abs_tol=1e-12)
    assert math.isclose(probs_s5["101"], 0.5, abs_tol=1e-12)


def test_unitary_vs_non_unitary_measurement_steps_and_isolation() -> None:
    client = TestClient(create_app())
    gid_a = client.post("/games").json()["game_id"]
    gid_b = client.post("/games").json()["game_id"]

    # Create a 3-cycle in Game A: 3 moves * 5 gates + 3 measurements = 18 operations
    client.post(f"/games/{gid_a}/move", json={"cell_a": 0, "cell_b": 1})
    client.post(f"/games/{gid_a}/move", json={"cell_a": 1, "cell_b": 2})
    client.post(f"/games/{gid_a}/move", json={"cell_a": 2, "cell_b": 0})

    timeline = client.get(f"/games/{gid_a}/circuit-execution").json()
    assert timeline["total_operations"] == 18

    unitary_ops = [op for op in timeline["operations"] if op["is_unitary"]]
    measure_ops = [op for op in timeline["operations"] if not op["is_unitary"]]
    assert len(unitary_ops) == 15
    assert len(measure_ops) == 3
    assert all(op["gate_name"] == "MEASURE" for op in measure_ops)
    assert all(op["operation_category"] == "non_unitary_measurement" for op in measure_ops)
    assert all(op["clbit"] is not None for op in measure_ops)

    # Step 15 (last unitary gate before measurement) vs Step 18 (after all 3 measurements)
    s15 = client.get(f"/games/{gid_a}/circuit-execution/step/15").json()
    assert s15["current_operation"]["is_unitary"] is True
    assert s15["after_state"]["is_pure"] is True
    assert s15["after_state"]["non_zero_basis_states"] == 8  # 2^3 superposition branches

    s18 = client.get(f"/games/{gid_a}/circuit-execution/step/18").json()
    assert s18["current_operation"]["is_unitary"] is False
    assert "Non-unitary measurement" in s18["transition_note"]
    assert s18["after_state"]["is_pure"] is True

    # Session B remains isolated with 0 operations
    b_timeline = client.get(f"/games/{gid_b}/circuit-execution").json()
    assert b_timeline["total_operations"] == 0

    # Validation checks
    assert client.get(f"/games/{gid_a}/circuit-execution/step/99").status_code == 400
    assert client.get(f"/games/{gid_a}/circuit-execution/step/-1").status_code == 400
    assert client.get("/games/missing/circuit-execution").status_code == 404
    assert client.get("/games/missing/circuit-execution/step/0").status_code == 404
