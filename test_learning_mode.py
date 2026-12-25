"""Tests for beginner Quantum Learning Mode modules, live Qiskit experiments, quizzes, and isolation."""

from __future__ import annotations

import copy
import math

from fastapi.testclient import TestClient

from main import create_app


def test_all_ten_learning_modules_present_with_required_sections() -> None:
    client = TestClient(create_app())

    listing = client.get("/learning/modules")
    assert listing.status_code == 200
    data = listing.json()
    assert data["progress"]["total_lessons"] == 10
    assert data["progress"]["completed_count"] == 0
    assert data["progress"]["quiz_score"] == 0

    expected_titles = [
        "Introduction to Qubits",
        "Classical Bit vs Qubit",
        "Superposition",
        "Hadamard Gate",
        "Quantum Entanglement",
        "CNOT Gate",
        "Quantum Measurement",
        "Wavefunction Collapse",
        "Quantum Noise",
        "Quantum Circuits",
    ]
    assert [m["title"] for m in data["modules"]] == expected_titles

    for mod in data["modules"]:
        detail = client.get(f"/learning/modules/{mod['lesson_id']}")
        assert detail.status_code == 200
        lesson = detail.json()["lesson"]
        assert lesson["short_explanation"]
        assert lesson["practical_example"]
        assert lesson["hint"]
        assert len(lesson["key_terms"]) >= 2
        assert len(lesson["experiment_options"]) >= 2
        assert lesson["quiz"]["question"]
        assert len(lesson["quiz"]["options"]) == 4
        assert lesson["quiz"]["hint"]

        # Initial demonstration is simulated in real Qiskit
        sim = detail.json()["initial_experiment"]["simulation"]
        assert sim["isolated_from_games"] is True
        assert sim["final_state"]["is_normalized"] is True


def test_learning_experiments_use_real_qiskit_and_update_quiz_progress() -> None:
    client = TestClient(create_app())

    # 1. Hadamard double-H interference experiment
    h2_res = client.post(
        "/learning/modules/hadamard-gate/run",
        json={"option_id": "double_h"},
    )
    assert h2_res.status_code == 200
    h2 = h2_res.json()
    assert math.isclose(
        h2["simulation"]["measurement"]["theoretical_probabilities"]["0"],
        1.0,
        abs_tol=1e-12,
    )
    assert "double_h" in h2["progress"]["explored_experiments"]["hadamard-gate"]

    # 2. Entanglement Bell pair experiment: global pure, local mixed (purity 0.5)
    bell_res = client.post(
        "/learning/modules/quantum-entanglement/run",
        json={"option_id": "bell_phi_plus"},
    ).json()
    assert bell_res["simulation"]["final_state"]["is_pure"] is True
    assert math.isclose(
        bell_res["simulation"]["qubit_bloch_states"][0]["purity"], 0.5, abs_tol=1e-9
    )

    # 3. Quantum noise experiment with noise_probability override
    noise_res = client.post(
        "/learning/modules/quantum-noise/run",
        json={"option_id": "depol_mild", "noise_probability": 0.4},
    ).json()
    assert noise_res["simulation"]["final_state"]["is_pure"] is False
    assert noise_res["simulation"]["noise_summary"]["state_fidelity"] < 1.0

    # 4. Quiz grading, explanations, score, and completed indicator
    wrong = client.post(
        "/learning/modules/hadamard-gate/quiz",
        json={"selected_index": 0},
    ).json()
    assert wrong["correct"] is False
    assert wrong["completed"] is False
    assert wrong["explanation"]
    assert wrong["progress"]["quiz_score"] == 0

    right = client.post(
        "/learning/modules/hadamard-gate/quiz",
        json={"selected_index": 1},
    ).json()
    assert right["correct"] is True
    assert right["completed"] is True
    assert right["progress"]["quiz_score"] == 1
    assert right["progress"]["completed_count"] == 1
    assert "hadamard-gate" in right["progress"]["completed_lessons"]

    # Reset progress
    reset = client.post("/learning/progress/reset").json()
    assert reset["completed_count"] == 0
    assert reset["quiz_score"] == 0


def test_learning_mode_errors_and_isolation_from_games() -> None:
    client = TestClient(create_app())

    gid = client.post("/games").json()["game_id"]
    client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 1})
    before_game = copy.deepcopy(client.get(f"/games/{gid}").json())

    # Run several learning experiments and quizzes
    client.post("/learning/modules/wavefunction-collapse/run", json={"option_id": "collapse_seed_3"})
    client.post("/learning/modules/quantum-circuits/run", json={"option_id": "ghz_3q"})
    client.post("/learning/modules/intro-qubits/quiz", json={"selected_index": 1})

    # Active game must remain unaltered
    assert client.get(f"/games/{gid}").json() == before_game

    # Invalid IDs and parameters
    assert client.get("/learning/modules/nope").status_code == 404
    assert client.post("/learning/modules/intro-qubits/run", json={"option_id": "bad"}).status_code == 400
    assert client.post("/learning/modules/intro-qubits/quiz", json={"selected_index": 9}).status_code == 400
