"""Unit and API tests for Quantum Noise and Decoherence Simulator."""

from __future__ import annotations

import math

from fastapi.testclient import TestClient
import pytest
from qiskit import QuantumCircuit

from main import create_app
from noise_simulator import build_kraus_channel, simulate_noise_experiment


def test_bit_flip_channel() -> None:
    qc = QuantumCircuit(1)  # |0>
    res = simulate_noise_experiment(qc, channel="bit_flip", probability=0.25, qubits=[0], shots=1000, seed=42)
    assert math.isclose(res["ideal"]["probabilities"]["0"], 1.0, abs_tol=1e-12)
    assert math.isclose(res["noisy"]["probabilities"]["0"], 0.75, abs_tol=1e-12)
    assert math.isclose(res["noisy"]["probabilities"]["1"], 0.25, abs_tol=1e-12)
    assert math.isclose(res["noisy"]["bloch"]["coordinates"]["z"], 0.5, abs_tol=1e-12)
    assert math.isclose(res["noisy"]["density_matrix"]["purity"], 0.625, abs_tol=1e-12)


def test_phase_flip_channel_on_plus_state() -> None:
    qc = QuantumCircuit(1)
    qc.h(0)  # |+>
    res = simulate_noise_experiment(qc, channel="phase_flip", probability=0.25, qubits=[0], shots=1000, seed=42)
    # Z-flip preserves Z-basis probabilities (0.5/0.5) while shrinking Bloch X -> 1 - 2p = 0.5
    assert math.isclose(res["noisy"]["probabilities"]["0"], 0.5, abs_tol=1e-12)
    assert math.isclose(res["noisy"]["probabilities"]["1"], 0.5, abs_tol=1e-12)
    assert math.isclose(res["noisy"]["bloch"]["coordinates"]["x"], 0.5, abs_tol=1e-12)
    assert math.isclose(res["noisy"]["density_matrix"]["purity"], 0.625, abs_tol=1e-12)


def test_depolarizing_channel() -> None:
    qc = QuantumCircuit(1)
    qc.h(0)  # |+>
    res_half = simulate_noise_experiment(qc, channel="depolarizing", probability=0.5, qubits=[0], shots=1000, seed=42)
    assert math.isclose(res_half["noisy"]["bloch"]["coordinates"]["x"], 0.5, abs_tol=1e-12)
    assert math.isclose(res_half["noisy"]["density_matrix"]["purity"], 0.625, abs_tol=1e-12)

    res_full = simulate_noise_experiment(qc, channel="depolarizing", probability=1.0, qubits=[0], shots=1000, seed=42)
    assert math.isclose(res_full["noisy"]["bloch"]["bloch_length"], 0.0, abs_tol=1e-12)
    assert math.isclose(res_full["noisy"]["density_matrix"]["purity"], 0.5, abs_tol=1e-12)


def test_amplitude_damping_channel() -> None:
    qc = QuantumCircuit(1)
    qc.x(0)  # |1>
    res = simulate_noise_experiment(qc, channel="amplitude_damping", probability=0.4, qubits=[0], shots=1000, seed=42)
    # |1> decays to |0> with gamma=0.4 -> P(0)=0.4, P(1)=0.6, <Z>=-0.2
    assert math.isclose(res["noisy"]["probabilities"]["0"], 0.4, abs_tol=1e-12)
    assert math.isclose(res["noisy"]["probabilities"]["1"], 0.6, abs_tol=1e-12)
    assert math.isclose(res["noisy"]["bloch"]["coordinates"]["z"], -0.2, abs_tol=1e-12)

    res_full = simulate_noise_experiment(qc, channel="amplitude_damping", probability=1.0, qubits=[0], shots=1000, seed=42)
    assert math.isclose(res_full["noisy"]["probabilities"]["0"], 1.0, abs_tol=1e-12)
    assert math.isclose(res_full["noisy"]["bloch"]["coordinates"]["z"], 1.0, abs_tol=1e-12)
    assert math.isclose(res_full["noisy"]["density_matrix"]["purity"], 1.0, abs_tol=1e-12)


def test_phase_damping_channel() -> None:
    qc = QuantumCircuit(1)
    qc.h(0)  # |+>
    res = simulate_noise_experiment(qc, channel="phase_damping", probability=0.75, qubits=[0], shots=1000, seed=42)
    # Off-diagonal coherence shrinks by sqrt(1 - 0.75) = 0.5 -> Bloch x = 0.5, purity = 0.625
    assert math.isclose(res["noisy"]["probabilities"]["0"], 0.5, abs_tol=1e-12)
    assert math.isclose(res["noisy"]["bloch"]["coordinates"]["x"], 0.5, abs_tol=1e-12)
    assert math.isclose(res["noisy"]["density_matrix"]["purity"], 0.625, abs_tol=1e-12)


def test_reproducibility_seed_non_mutation_and_game_circuit_noise() -> None:
    client = TestClient(create_app())
    gid = client.post("/games").json()["game_id"]

    before = client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 1}).json()

    run1 = client.post(
        f"/games/{gid}/simulate-noise",
        json={"channel": "bit_flip", "probability": 0.2, "qubits": [0, 1], "shots": 1000, "seed": 123},
    ).json()
    run2 = client.post(
        f"/games/{gid}/simulate-noise",
        json={"channel": "bit_flip", "probability": 0.2, "qubits": [0, 1], "shots": 1000, "seed": 123},
    ).json()

    # Exact reproducibility for same seed
    assert run1["noisy"]["counts"] == run2["noisy"]["counts"]
    assert run1["ideal"]["counts"] == run2["ideal"]["counts"]
    assert run1["session_mutated"] is False
    assert run1["application_mode"] == "gate_level_kraus"

    # Ideal move (0, 1) has zero probability on |00> and |11>; bit-flip noise introduces errors!
    assert math.isclose(run1["ideal"]["probabilities"]["00"], 0.0, abs_tol=1e-12)
    assert math.isclose(run1["ideal"]["probabilities"]["11"], 0.0, abs_tol=1e-12)
    assert run1["noisy"]["probabilities"]["00"] > 0.05
    assert run1["noisy"]["probabilities"]["11"] > 0.05
    assert run1["state_fidelity"] < 0.9

    # Active game state must remain untouched
    after = client.get(f"/games/{gid}").json()
    assert after == before


def test_noise_validation_errors() -> None:
    with pytest.raises(ValueError):
        build_kraus_channel("bit_flip", -0.05)
    with pytest.raises(ValueError):
        build_kraus_channel("phase_damping", 1.1)
    with pytest.raises(ValueError):
        build_kraus_channel("unknown_channel", 0.2)

    client = TestClient(create_app())
    gid = client.post("/games").json()["game_id"]

    assert (
        client.post(
            f"/games/{gid}/simulate-noise",
            json={"channel": "bit_flip", "probability": 1.5},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/games/{gid}/simulate-noise",
            json={"channel": "invalid", "probability": 0.2},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/games/missing/simulate-noise",
            json={"channel": "depolarizing", "probability": 0.2},
        ).status_code
        == 404
    )
