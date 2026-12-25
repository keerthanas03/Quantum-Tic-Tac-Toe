"""Tests for Quantum Measurement Probability Simulator and statistical convergence."""

from __future__ import annotations

import math

from fastapi.testclient import TestClient

from main import create_app


def test_non_mutation_shot_presets_and_bases() -> None:
    client = TestClient(create_app())
    gid = client.post("/games").json()["game_id"]

    # Place one move across cells (0, 1)
    before_game = client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 1}).json()
    before_circuit = client.get(f"/games/{gid}/circuit").json()

    for shot_count in (1, 10, 100, 1000):
        for basis in ("Z", "X", "Y"):
            res = client.post(
                f"/games/{gid}/simulate-measurement",
                json={"qubits": [0, 1], "shots": shot_count, "basis": basis},
            )
            assert res.status_code == 200
            data = res.json()
            assert data["experiment_type"] == "independent_repeated_shots"
            assert data["session_mutated"] is False
            assert data["shots"] == shot_count
            assert data["basis"] == basis
            assert sum(data["observed_counts"].values()) == shot_count
            assert math.isclose(sum(data["observed_frequencies"].values()), 1.0, abs_tol=1e-12)
            assert math.isclose(sum(data["theoretical_probabilities"].values()), 1.0, abs_tol=1e-12)

    # Active game state and circuit must be completely unmodified
    after_game = client.get(f"/games/{gid}").json()
    after_circuit = client.get(f"/games/{gid}/circuit").json()
    assert after_game == before_game
    assert after_circuit == before_circuit


def test_statistical_convergence_with_increasing_shots() -> None:
    client = TestClient(create_app())
    gid = client.post("/games").json()["game_id"]

    # Move 1 across (0, 1) creates 50/50 probabilities for |01> and |10> on [q0, q1]
    client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 1})

    high_shot = client.post(
        f"/games/{gid}/simulate-measurement",
        json={"qubits": [0, 1], "shots": 10000, "basis": "Z"},
    ).json()

    theo = high_shot["theoretical_probabilities"]
    obs_freq = high_shot["observed_frequencies"]
    assert math.isclose(theo["01"], 0.5, abs_tol=1e-12)
    assert math.isclose(theo["10"], 0.5, abs_tol=1e-12)
    assert math.isclose(theo["00"], 0.0, abs_tol=1e-12)
    assert math.isclose(theo["11"], 0.0, abs_tol=1e-12)

    # At N=10,000, sigma = sqrt(0.5*0.5/10000) = 0.005; 7*sigma = 0.035 gives >99.9999% certainty
    assert abs(obs_freq["01"] - 0.5) < 0.035
    assert abs(obs_freq["10"] - 0.5) < 0.035
    assert high_shot["observed_counts"]["00"] == 0
    assert high_shot["observed_counts"]["11"] == 0
    assert high_shot["max_abs_error"] < 0.035
    assert high_shot["total_variation_distance"] < 0.035


def test_post_collapse_experiment_and_validation_errors() -> None:
    client = TestClient(create_app())
    gid = client.post("/games").json()["game_id"]

    client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 1})
    client.post(f"/games/{gid}/move", json={"cell_a": 1, "cell_b": 2})
    collapsed = client.post(f"/games/{gid}/move", json={"cell_a": 2, "cell_b": 0}).json()

    bits = collapsed["last_collapse"]["measured_bits"]
    expected_key = f"{bits['2']}{bits['1']}{bits['0']}"

    sim = client.post(
        f"/games/{gid}/simulate-measurement",
        json={"qubits": [0, 1, 2], "shots": 1000, "basis": "Z"},
    ).json()

    assert math.isclose(sim["theoretical_probabilities"][expected_key], 1.0, abs_tol=1e-12)
    assert sim["observed_counts"][expected_key] == 1000
    assert math.isclose(sim["observed_frequencies"][expected_key], 1.0, abs_tol=1e-12)
    assert math.isclose(sim["max_abs_error"], 0.0, abs_tol=1e-12)

    # Error handling
    assert client.post("/games/missing/simulate-measurement", json={"shots": 100}).status_code == 404
    assert client.post(f"/games/{gid}/simulate-measurement", json={"shots": 0}).status_code == 422
    assert client.post(f"/games/{gid}/simulate-measurement", json={"basis": "W"}).status_code == 422
    assert (
        client.post(
            f"/games/{gid}/simulate-measurement",
            json={"qubits": [0, 1, 2, 3, 4, 5, 6, 7, 8], "shots": 100},
        ).status_code
        == 400
    )
