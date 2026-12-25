"""Numerical Qiskit validation and API tests for Bloch sphere module."""

from __future__ import annotations

import math

from fastapi.testclient import TestClient
import numpy as np
from qiskit import QuantumCircuit
from qiskit.quantum_info import DensityMatrix, Pauli

from bloch_sphere import compute_bloch_from_density_matrix
from main import create_app


def test_pure_cardinal_bloch_states_match_qiskit_paulis() -> None:
    cases = [
        ("zero", lambda qc: None, (0.0, 0.0, 1.0), "|0⟩"),
        ("one", lambda qc: qc.x(0), (0.0, 0.0, -1.0), "|1⟩"),
        ("plus", lambda qc: qc.h(0), (1.0, 0.0, 0.0), "|+⟩"),
        ("minus", lambda qc: (qc.x(0), qc.h(0)), (-1.0, 0.0, 0.0), "|−⟩"),
        ("plus_i", lambda qc: (qc.h(0), qc.s(0)), (0.0, 1.0, 0.0), "|+i⟩"),
        ("minus_i", lambda qc: (qc.h(0), qc.sdg(0)), (0.0, -1.0, 0.0), "|−i⟩"),
    ]

    for _, prep, expected_xyz, expected_label in cases:
        qc = QuantumCircuit(1)
        prep(qc)
        dm = DensityMatrix.from_instruction(qc)
        res = compute_bloch_from_density_matrix(dm)

        assert res["is_pure"] is True
        assert math.isclose(res["purity"], 1.0, abs_tol=1e-12)
        assert math.isclose(res["bloch_length"], 1.0, abs_tol=1e-12)
        assert res["state_label"] == expected_label

        for axis, exp_val in zip(("x", "y", "z"), expected_xyz):
            assert math.isclose(res["coordinates"][axis], exp_val, abs_tol=1e-12)
            assert math.isclose(res["expectation_values"][axis], exp_val, abs_tol=1e-12)
            assert math.isclose(res["normalized_coordinates"][axis], exp_val, abs_tol=1e-12)


def test_partially_decohered_mixed_state_bloch_vector() -> None:
    # Construct rho = 0.75 |+><+| + 0.25 |-><-| -> <X>=0.5, <Y>=0, <Z>=0
    plus_dm = DensityMatrix.from_label("+")
    minus_dm = DensityMatrix.from_label("-")
    mixed_dm = DensityMatrix(0.75 * plus_dm.data + 0.25 * minus_dm.data)

    res = compute_bloch_from_density_matrix(mixed_dm)
    assert res["is_pure"] is False
    assert res["is_mixed"] is True
    assert res["is_maximally_mixed"] is False
    assert res["state_label"] == "Partially Mixed State"

    # Expected purity = (1 + r^2) / 2 = (1 + 0.25) / 2 = 0.625
    assert math.isclose(res["purity"], float(mixed_dm.purity().real), abs_tol=1e-12)
    assert math.isclose(res["purity"], 0.625, abs_tol=1e-12)
    assert math.isclose(res["bloch_length"], 0.5, abs_tol=1e-12)

    assert math.isclose(res["coordinates"]["x"], float(mixed_dm.expectation_value(Pauli("X")).real), abs_tol=1e-12)
    assert math.isclose(res["coordinates"]["y"], 0.0, abs_tol=1e-12)
    assert math.isclose(res["coordinates"]["z"], 0.0, abs_tol=1e-12)

    # Normalized direction points along +X
    assert math.isclose(res["normalized_coordinates"]["x"], 1.0, abs_tol=1e-12)
    assert math.isclose(res["normalized_coordinates"]["y"], 0.0, abs_tol=1e-12)
    assert math.isclose(res["normalized_coordinates"]["z"], 0.0, abs_tol=1e-12)


def test_entangled_game_qubit_is_maximally_mixed_and_collapses_pure() -> None:
    client = TestClient(create_app())
    gid = client.post("/games").json()["game_id"]

    # Initial qubit q0 is pure |0>
    init_bloch = client.get(f"/games/{gid}/bloch-sphere?qubit=0").json()
    assert init_bloch["state_label"] == "|0⟩"
    assert init_bloch["is_pure"] is True
    assert math.isclose(init_bloch["coordinates"]["z"], 1.0, abs_tol=1e-12)

    # After quantum move (0, 1), q0 is maximally entangled with m0 & q1 -> locally I/2
    client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 1})
    ent_bloch = client.get(f"/games/{gid}/bloch-sphere?qubit=0").json()
    assert ent_bloch["is_pure"] is False
    assert ent_bloch["is_mixed"] is True
    assert ent_bloch["is_maximally_mixed"] is True
    assert ent_bloch["state_label"] == "Maximally Mixed (I/2)"
    assert math.isclose(ent_bloch["purity"], 0.5, abs_tol=1e-12)
    assert math.isclose(ent_bloch["bloch_length"], 0.0, abs_tol=1e-12)
    assert ent_bloch["coordinates"] == {"x": 0.0, "y": 0.0, "z": 0.0}
    assert np.allclose(ent_bloch["density_matrix"]["real_matrix"], [[0.5, 0.0], [0.0, 0.5]], atol=1e-12)

    # Complete 3-cycle (0,1)->(1,2)->(2,0) to collapse q0
    client.post(f"/games/{gid}/move", json={"cell_a": 1, "cell_b": 2})
    collapse_res = client.post(f"/games/{gid}/move", json={"cell_a": 2, "cell_b": 0}).json()
    q0_bit = collapse_res["last_collapse"]["measured_bits"]["0"]

    post_bloch = client.get(f"/games/{gid}/bloch-sphere?qubit=0").json()
    assert post_bloch["is_pure"] is True
    assert math.isclose(post_bloch["purity"], 1.0, abs_tol=1e-9)
    assert math.isclose(post_bloch["coordinates"]["z"], 1.0 if q0_bit == 0 else -1.0, abs_tol=1e-9)
    assert post_bloch["state_label"] == ("|0⟩" if q0_bit == 0 else "|1⟩")


def test_bloch_gate_demo_accuracy_non_mutation_and_validation() -> None:
    client = TestClient(create_app())
    gid = client.post("/games").json()["game_id"]

    # H on |0> -> |+>, then Z -> |->
    h_demo = client.post(
        f"/games/{gid}/bloch-sphere/gate-demo",
        json={"qubit": 0, "gates": ["H"], "base_state": "session"},
    ).json()
    assert h_demo["initial_state"]["state_label"] == "|0⟩"
    assert h_demo["final_state"]["state_label"] == "|+⟩"
    assert math.isclose(h_demo["final_state"]["coordinates"]["x"], 1.0, abs_tol=1e-12)
    assert math.isclose(h_demo["angle_radians"], math.pi, abs_tol=1e-12)

    hz_demo = client.post(
        f"/games/{gid}/bloch-sphere/gate-demo",
        json={"qubit": 0, "gates": ["H", "Z"], "base_state": "session"},
    ).json()
    assert hz_demo["initial_state"]["state_label"] == "|+⟩"
    assert hz_demo["final_state"]["state_label"] == "|−⟩"
    assert math.isclose(hz_demo["final_state"]["coordinates"]["x"], -1.0, abs_tol=1e-12)

    # Gate demo must NOT mutate the underlying game session
    live_state = client.get(f"/games/{gid}").json()
    assert live_state["move_count"] == 0
    live_bloch = client.get(f"/games/{gid}/bloch-sphere?qubit=0").json()
    assert live_bloch["state_label"] == "|0⟩"

    # Invalid qubit, invalid gate, and missing game ID
    assert client.get(f"/games/{gid}/bloch-sphere?qubit=99").status_code == 422
    assert client.get("/games/missing/bloch-sphere?qubit=0").status_code == 404
    assert (
        client.post(
            f"/games/{gid}/bloch-sphere/gate-demo",
            json={"qubit": 0, "gates": ["CNOT"], "base_state": "zero"},
        ).status_code
        == 422
    )
