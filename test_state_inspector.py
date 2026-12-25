"""Numerical validation and session-isolation tests for Quantum State Inspector."""

from __future__ import annotations

import math

from fastapi.testclient import TestClient
import numpy as np
from qiskit import QuantumCircuit
from qiskit.quantum_info import DensityMatrix, Statevector, partial_trace

from main import create_app
from state_inspector import inspect_circuit_state


def test_numerical_match_with_qiskit_complex_statevector() -> None:
    qc = QuantumCircuit(2)
    qc.h(0)
    qc.s(0)  # Introduces +i phase on |1>
    qc.rx(math.pi / 3, 1)  # Introduces imaginary amplitudes on qubit 1

    expected_sv = Statevector.from_instruction(qc)
    inspected = inspect_circuit_state(qc)

    assert inspected["total_qubits"] == 2
    assert inspected["state_type"] == "statevector"
    assert inspected["is_pure"] is True
    assert math.isclose(inspected["norm"], 1.0, abs_tol=1e-12)
    assert math.isclose(inspected["purity"], 1.0, abs_tol=1e-12)
    assert inspected["is_normalized"] is True

    by_index = {entry["index"]: entry for entry in inspected["basis_states"]}
    assert len(by_index) == 4

    for idx in range(4):
        expected_amp = complex(expected_sv.data[idx])
        entry = by_index[idx]
        assert entry["binary"] == format(idx, "02b")
        assert entry["ket"] == f"|{idx:02b}⟩"
        assert math.isclose(entry["amplitude_real"], expected_amp.real, abs_tol=1e-12)
        assert math.isclose(entry["amplitude_imag"], expected_amp.imag, abs_tol=1e-12)
        assert math.isclose(entry["magnitude"], abs(expected_amp), abs_tol=1e-12)
        assert math.isclose(entry["probability"], abs(expected_amp) ** 2, abs_tol=1e-12)


def test_mixed_reduced_density_matrix_against_qiskit_partial_trace() -> None:
    client = TestClient(create_app())
    gid = client.post("/games").json()["game_id"]

    # Place one quantum move across cells (0, 1) -> entangles q0, q1 with m0 (qubit 9)
    client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 1})

    # Inspect pure subsystem [0, 1, 9] = [q0, q1, m0]
    pure_res = client.get(f"/games/{gid}/quantum-state?qubits=0,1,9")
    assert pure_res.status_code == 200
    pure_data = pure_res.json()
    assert pure_data["state_type"] == "statevector"
    assert pure_data["is_pure"] is True
    assert math.isclose(pure_data["purity"], 1.0, abs_tol=1e-9)
    pure_probs = {s["binary"]: s["probability"] for s in pure_data["basis_states"]}
    assert math.isclose(pure_probs["010"], 0.5, abs_tol=1e-12)
    assert math.isclose(pure_probs["101"], 0.5, abs_tol=1e-12)

    # Inspect reduced subsystem [0, 1] = [q0, q1] -> MUST be a non-pure DensityMatrix!
    mixed_res = client.get(f"/games/{gid}/quantum-state?qubits=0,1")
    assert mixed_res.status_code == 200
    mixed_data = mixed_res.json()
    assert mixed_data["state_type"] == "density_matrix"
    assert mixed_data["is_pure"] is False
    assert math.isclose(mixed_data["purity"], 0.5, abs_tol=1e-9)
    assert math.isclose(mixed_data["trace"], 1.0, abs_tol=1e-9)
    assert mixed_data["is_normalized"] is True

    # Build reference Qiskit partial_trace DensityMatrix independently
    ref_qc = QuantumCircuit(18)
    ref_qc.h(9)
    ref_qc.cx(9, 0)
    ref_qc.x(9)
    ref_qc.cx(9, 1)
    ref_qc.x(9)
    ref_dm = partial_trace(Statevector.from_instruction(ref_qc), [i for i in range(18) if i not in (0, 1)])

    # Ensure mixed state never fabricates coherent statevector amplitudes
    for s in mixed_data["basis_states"]:
        assert s["amplitude_real"] is None
        assert s["amplitude_imag"] is None
        assert s["magnitude"] is None

    mixed_probs = {s["binary"]: s["probability"] for s in mixed_data["basis_states"]}
    assert math.isclose(mixed_probs["01"], 0.5, abs_tol=1e-12)
    assert math.isclose(mixed_probs["10"], 0.5, abs_tol=1e-12)
    assert math.isclose(mixed_probs["00"], 0.0, abs_tol=1e-12)
    assert math.isclose(mixed_probs["11"], 0.0, abs_tol=1e-12)

    actual_real = np.array(mixed_data["density_matrix"]["real_matrix"])
    actual_imag = np.array(mixed_data["density_matrix"]["imag_matrix"])
    assert np.allclose(actual_real, ref_dm.data.real, atol=1e-12)
    assert np.allclose(actual_imag, ref_dm.data.imag, atol=1e-12)


def test_unconditional_post_measurement_mixed_state() -> None:
    qc = QuantumCircuit(2, 2)
    qc.h(0)
    qc.cx(0, 1)
    qc.measure([0, 1], [0, 1])

    inspected = inspect_circuit_state(qc)
    assert inspected["state_type"] == "density_matrix"
    assert inspected["is_pure"] is False
    assert math.isclose(inspected["purity"], 0.5, abs_tol=1e-12)
    assert math.isclose(inspected["trace"], 1.0, abs_tol=1e-12)

    # Diagonal entries should match ideal Bell measurement probabilities (0.5 on 00 and 11)
    probs = {s["binary"]: s["probability"] for s in inspected["basis_states"]}
    assert math.isclose(probs["00"], 0.5, abs_tol=1e-12)
    assert math.isclose(probs["11"], 0.5, abs_tol=1e-12)

    # Off-diagonal coherences must be 0 after unconditional measurement
    expected_dm = DensityMatrix(np.diag([0.5, 0.0, 0.0, 0.5]))
    assert np.allclose(inspected["density_matrix"]["real_matrix"], expected_dm.data.real, atol=1e-12)


def test_post_collapse_projection_and_session_isolation() -> None:
    client = TestClient(create_app())
    gid_a = client.post("/games").json()["game_id"]
    gid_b = client.post("/games").json()["game_id"]

    # Game A collapses a 3-cycle
    client.post(f"/games/{gid_a}/move", json={"cell_a": 0, "cell_b": 1})
    client.post(f"/games/{gid_a}/move", json={"cell_a": 1, "cell_b": 2})
    collapse_state = client.post(f"/games/{gid_a}/move", json={"cell_a": 2, "cell_b": 0}).json()

    measured_bits = collapse_state["last_collapse"]["measured_bits"]
    expected_binary = f"{measured_bits['2']}{measured_bits['1']}{measured_bits['0']}"

    inspected_a = client.get(f"/games/{gid_a}/quantum-state?qubits=0,1,2").json()
    assert inspected_a["game_id"] == gid_a
    assert inspected_a["is_pure"] is True
    assert math.isclose(inspected_a["purity"], 1.0, abs_tol=1e-9)
    assert len(inspected_a["measurement_results"]) == 1

    probs_a = {s["binary"]: s["probability"] for s in inspected_a["basis_states"]}
    assert math.isclose(probs_a[expected_binary], 1.0, abs_tol=1e-12)

    # Game B must never expose Game A's state or measurement results
    inspected_b = client.get(f"/games/{gid_b}/quantum-state").json()
    assert inspected_b["game_id"] == gid_b
    assert inspected_b["measurement_results"] == []
    assert inspected_b["game_summary"]["move_count"] == 0
    assert inspected_b["non_zero_basis_states"] == 1
    assert inspected_b["basis_states"][0]["binary"] == "0" * 18
    assert math.isclose(inspected_b["basis_states"][0]["probability"], 1.0, abs_tol=1e-12)

    # Error handling for invalid game ID and invalid qubit selections
    assert client.get("/games/nonexistent/quantum-state").status_code == 404
    assert client.get(f"/games/{gid_a}/quantum-state?qubits=99").status_code == 400
    assert client.get(f"/games/{gid_a}/quantum-state?qubits=abc").status_code == 400
    assert client.get(f"/games/{gid_a}/quantum-state?qubits=0,1,2,3,4,5,6,7,8").status_code == 400
