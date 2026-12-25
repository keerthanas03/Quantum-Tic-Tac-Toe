"""Tests for Quantum Experiment Studio validation, execution, comparison, and game isolation."""

from __future__ import annotations

import copy
import math

from fastapi.testclient import TestClient

from main import create_app


def test_experiment_metadata_and_validation_prevents_invalid_circuits_and_code() -> None:
    client = TestClient(create_app())

    meta = client.get("/experiments/metadata").json()
    assert meta["arbitrary_code_execution_allowed"] is False
    gate_ids = {g["id"] for g in meta["gates"]}
    assert {"H", "X", "Y", "Z", "S", "T", "CX"}.issubset(gate_ids)

    # Arbitrary code / unsupported gate rejected
    bad_gate = client.post(
        "/experiments/preview",
        json={
            "num_qubits": 2,
            "gate_sequence": [{"gate": "__import__('os').system('echo hi')", "target": 0}],
        },
    )
    assert bad_gate.status_code == 400

    # Two-qubit gate on 1-qubit circuit rejected
    bad_cx_1q = client.post(
        "/experiments/preview",
        json={
            "num_qubits": 1,
            "gate_sequence": [{"gate": "CX", "control": 0, "target": 0}],
        },
    )
    assert bad_cx_1q.status_code == 400

    # CX with control == target rejected
    bad_same_q = client.post(
        "/experiments/preview",
        json={
            "num_qubits": 2,
            "gate_sequence": [{"gate": "CX", "control": 1, "target": 1}],
        },
    )
    assert bad_same_q.status_code == 400

    # Single-qubit gate specifying control rejected
    bad_ctrl_on_h = client.post(
        "/experiments/preview",
        json={
            "num_qubits": 2,
            "gate_sequence": [{"gate": "H", "control": 0, "target": 1}],
        },
    )
    assert bad_ctrl_on_h.status_code == 400

    # Target qubit out of range rejected
    bad_range = client.post(
        "/experiments/preview",
        json={
            "num_qubits": 2,
            "gate_sequence": [{"gate": "X", "target": 2}],
        },
    )
    assert bad_range.status_code == 400

    # Mismatched initial_states length rejected
    bad_init = client.post(
        "/experiments/run",
        json={
            "num_qubits": 3,
            "initial_states": ["0", "+"],
            "gate_sequence": [],
        },
    )
    assert bad_init.status_code == 400

    # Unsupported initial state rejected
    bad_init_val = client.post(
        "/experiments/run",
        json={
            "num_qubits": 1,
            "initial_states": ["invalid_ket"],
            "gate_sequence": [],
        },
    )
    assert bad_init_val.status_code == 400


def test_experiment_execution_initial_states_gates_bases_and_noise() -> None:
    client = TestClient(create_app())

    # 1. Bell state: H(0), CX(0->1) -> |00> + |11> / sqrt(2)
    bell_res = client.post(
        "/experiments/run",
        json={
            "num_qubits": 2,
            "initial_states": ["0", "0"],
            "gate_sequence": [
                {"gate": "H", "target": 0},
                {"gate": "CX", "control": 0, "target": 1},
            ],
            "measurement_basis": "Z",
            "shots": 2000,
            "seed": 42,
        },
    )
    assert bell_res.status_code == 200
    bell = bell_res.json()
    assert bell["isolated_from_games"] is True
    assert bell["final_state"]["is_pure"] is True
    assert math.isclose(bell["final_state"]["purity"], 1.0, abs_tol=1e-9)
    probs = bell["measurement"]["theoretical_probabilities"]
    assert math.isclose(probs["00"], 0.5, abs_tol=1e-12)
    assert math.isclose(probs["11"], 0.5, abs_tol=1e-12)
    assert math.isclose(probs["01"], 0.0, abs_tol=1e-12)
    assert math.isclose(probs["10"], 0.0, abs_tol=1e-12)
    # Reduced Bloch states of an entangled Bell pair are maximally mixed (r = 0, purity = 0.5)
    assert math.isclose(bell["qubit_bloch_states"][0]["bloch_length"], 0.0, abs_tol=1e-9)
    assert math.isclose(bell["qubit_bloch_states"][0]["purity"], 0.5, abs_tol=1e-9)

    # 2. Initial |+> + S gate + T gate + Y basis measurement
    phase_res = client.post(
        "/experiments/run",
        json={
            "num_qubits": 1,
            "initial_states": ["+"],
            "gate_sequence": [{"gate": "S", "target": 0}],
            "measurement_basis": "Y",
            "shots": 500,
            "seed": 7,
        },
    )
    assert phase_res.status_code == 200
    phase = phase_res.json()
    # S|+> = |+i>, which measures 100% |0> in the Y basis (S^dg then H maps |+i> -> |0>)
    assert math.isclose(
        phase["measurement"]["theoretical_probabilities"]["0"], 1.0, abs_tol=1e-12
    )
    assert phase["measurement"]["observed_counts"]["0"] == 500

    # T gate changes relative phase on |+> by pi/4
    t_res = client.post(
        "/experiments/run",
        json={
            "num_qubits": 1,
            "initial_states": ["+"],
            "gate_sequence": [{"gate": "T", "target": 0}],
            "measurement_basis": "Z",
            "shots": 100,
            "seed": 1,
        },
    ).json()
    ket1 = next(b for b in t_res["final_state"]["basis_states"] if b["binary"] == "1")
    assert math.isclose(ket1["phase_radians"], math.pi / 4, abs_tol=1e-9)

    # 3. Optional Kraus depolarizing noise reduces purity & fidelity
    noisy_res = client.post(
        "/experiments/run",
        json={
            "num_qubits": 2,
            "initial_states": ["0", "0"],
            "gate_sequence": [
                {"gate": "H", "target": 0},
                {"gate": "CX", "control": 0, "target": 1},
            ],
            "measurement_basis": "Z",
            "shots": 1000,
            "seed": 42,
            "noise": {"enabled": True, "channel": "depolarizing", "probability": 0.25},
        },
    )
    assert noisy_res.status_code == 200
    noisy = noisy_res.json()
    assert noisy["final_state"]["is_pure"] is False
    assert noisy["final_state"]["purity"] < 1.0
    assert noisy["noise_summary"]["state_fidelity"] < 1.0


def test_save_reopen_execute_compare_and_delete_experiments() -> None:
    client = TestClient(create_app())

    # Save Ideal Bell experiment
    exp1_res = client.post(
        "/experiments",
        json={
            "name": "Ideal Bell Pair",
            "description": "H + CX baseline",
            "config": {
                "num_qubits": 2,
                "initial_states": ["0", "0"],
                "gate_sequence": [
                    {"gate": "H", "target": 0},
                    {"gate": "CX", "control": 0, "target": 1},
                ],
                "measurement_basis": "Z",
                "shots": 1000,
                "seed": 42,
                "noise": {"enabled": False, "channel": "depolarizing", "probability": 0.2},
            },
            "execute": True,
        },
    )
    assert exp1_res.status_code == 201
    exp1 = exp1_res.json()
    id1 = exp1["experiment_id"]
    assert len(exp1["run_history"]) == 1

    # Save Noisy Bell experiment
    exp2_res = client.post(
        "/experiments",
        json={
            "name": "Noisy Bell Pair",
            "description": "Depolarizing noise p=0.3",
            "config": {
                "num_qubits": 2,
                "initial_states": ["0", "0"],
                "gate_sequence": [
                    {"gate": "H", "target": 0},
                    {"gate": "CX", "control": 0, "target": 1},
                ],
                "measurement_basis": "Z",
                "shots": 1000,
                "seed": 42,
                "noise": {"enabled": True, "channel": "depolarizing", "probability": 0.3},
            },
            "execute": True,
        },
    )
    assert exp2_res.status_code == 201
    id2 = exp2_res.json()["experiment_id"]

    # List & reopen
    listed = client.get("/experiments").json()
    assert listed["count"] == 2
    reopened = client.get(f"/experiments/{id1}").json()
    assert reopened["name"] == "Ideal Bell Pair"
    assert reopened["latest_result"]["final_state"]["purity"] == exp1["latest_result"]["final_state"]["purity"]

    # Re-execute saved experiment appends to run_history
    reexec = client.post(f"/experiments/{id1}/execute").json()
    assert len(reexec["run_history"]) == 2

    # Compare the two saved experiments
    cmp_res = client.post("/experiments/compare", json={"experiment_ids": [id1, id2]})
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()
    assert cmp_data["count"] == 2
    pair = cmp_data["pairwise"][0]
    assert pair["same_qubit_count"] is True
    assert 0.0 < pair["state_fidelity"] < 1.0
    assert pair["purity_difference"] < 0.0

    # Delete experiment
    del_res = client.delete(f"/experiments/{id2}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True
    assert client.get(f"/experiments/{id2}").status_code == 404


def test_experiment_studio_is_completely_isolated_from_active_games() -> None:
    client = TestClient(create_app())

    # Start an active Tic-Tac-Toe game and make a quantum move
    gid = client.post("/games").json()["game_id"]
    client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 4})

    before_state = copy.deepcopy(client.get(f"/games/{gid}").json())
    before_circuit = copy.deepcopy(client.get(f"/games/{gid}/circuit").json())
    before_qstate = copy.deepcopy(client.get(f"/games/{gid}/quantum-state?qubits=0,4").json())
    before_replay = copy.deepcopy(client.get(f"/games/{gid}/replay").json())

    # Perform extensive Experiment Studio operations
    exp = client.post(
        "/experiments",
        json={
            "name": "GHZ Isolation Check",
            "config": {
                "num_qubits": 3,
                "initial_states": ["0", "0", "0"],
                "gate_sequence": [
                    {"gate": "H", "target": 0},
                    {"gate": "CX", "control": 0, "target": 1},
                    {"gate": "CX", "control": 1, "target": 2},
                ],
                "measurement_basis": "X",
                "shots": 1000,
                "noise": {"enabled": True, "channel": "amplitude_damping", "probability": 0.4},
            },
            "execute": True,
        },
    ).json()
    client.post(f"/experiments/{exp['experiment_id']}/execute")
    client.delete(f"/experiments/{exp['experiment_id']}")

    # Active game state, circuit, quantum state, and replay must be completely unaltered
    assert client.get(f"/games/{gid}").json() == before_state
    assert client.get(f"/games/{gid}/circuit").json() == before_circuit
    assert client.get(f"/games/{gid}/quantum-state?qubits=0,4").json() == before_qstate
    assert client.get(f"/games/{gid}/replay").json() == before_replay
