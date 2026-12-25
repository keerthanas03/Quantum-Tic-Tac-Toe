"""Comprehensive integration, cross-module isolation, security, and performance tests."""

from __future__ import annotations

from pathlib import Path
import time

from fastapi.testclient import TestClient

from backend.config import Settings, load_settings
from main import create_app


def _client_with_db(db_path: Path) -> TestClient:
    app = create_app(
        Settings(
            app_env="testing",
            cors_origins=["http://localhost:5173"],
            cors_allow_credentials=True,
            analytics_db_path=str(db_path),
        )
    )
    return TestClient(app)


def test_end_to_end_cross_module_workflow_and_isolation(tmp_path: Path) -> None:
    db_path = tmp_path / "e2e_audit.db"
    client = _client_with_db(db_path)

    # Health & metadata endpoints
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # Game A: Quantum game driven through entanglement, cycle collapse, and win
    g_a = client.post(
        "/games",
        headers={"X-Player-Id": "audit_user"},
        json={"mode": "quantum", "opponent": "human"},
    ).json()["game_id"]

    # Game B: Separate active incomplete session (must stay independent & excluded from analytics)
    g_b = client.post(
        "/games",
        headers={"X-Player-Id": "audit_user"},
        json={"mode": "quantum", "opponent": "human"},
    ).json()["game_id"]
    assert client.post(f"/games/{g_b}/move", json={"cell_a": 6, "cell_b": 7}).status_code == 200
    snap_b_before = client.get(f"/games/{g_b}").json()

    # Play Game A to completion via a cycle on cells (0,1), (1,2), (2,0) + intermediate O moves
    for ca, cb in [(0, 1), (3, 4), (1, 2), (4, 5), (2, 0)]:
        r = client.post(f"/games/{g_a}/move", json={"cell_a": ca, "cell_b": cb})
        assert r.status_code == 200, r.text
    final_a = client.get(f"/games/{g_a}").json()
    assert final_a["winner"] == "X"
    assert final_a["move_count"] == 5

    # Run Quantum Lab inspections & simulations on Game A (must NOT mutate Game A or Game B)
    assert client.get(f"/games/{g_a}/quantum-state").status_code == 200
    assert client.get(f"/games/{g_a}/bloch-sphere?qubit=0").status_code == 200
    assert client.get(f"/games/{g_a}/circuit-execution").status_code == 200
    assert client.get(f"/games/{g_a}/circuit-execution/step/1").status_code == 200
    assert (
        client.post(
            f"/games/{g_a}/simulate-measurement",
            json={"qubits": [0, 1], "shots": 256, "basis": "Z"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/games/{g_a}/simulate-noise",
            json={
                "channel": "depolarizing",
                "probability": 0.1,
                "qubits": [0],
                "shots": 128,
                "seed": 7,
                "source": "session",
            },
        ).status_code
        == 200
    )

    # Run isolated Experiment Studio & Learning Mode actions
    exp = client.post(
        "/experiments",
        headers={"X-Player-Id": "audit_user"},
        json={
            "name": "Audit Bell Circuit",
            "description": "Isolated studio test",
            "execute": True,
            "config": {
                "num_qubits": 2,
                "initial_states": ["0", "0"],
                "gate_sequence": [
                    {"gate": "H", "target": 0},
                    {"gate": "CX", "control": 0, "target": 1},
                ],
                "measurement_basis": "Z",
                "shots": 512,
                "seed": 12,
                "noise": {"enabled": False, "channel": "depolarizing", "probability": 0.0},
            },
        },
    )
    assert exp.status_code == 201
    exp_id = exp.json()["experiment_id"]

    learn = client.post(
        "/learning/modules/superposition/run",
        json={"shots": 256},
    )
    assert learn.status_code == 200
    quiz = client.post(
        "/learning/modules/superposition/quiz",
        json={"selected_index": 0},
    )
    assert quiz.status_code == 200

    # Verify Replay preserves exact immutable history & matches session/legacy replay contracts
    replay_start = client.get(f"/games/{g_a}/replay/start").json()
    assert replay_start["current_event_index"] == 0
    assert client.get("/replay/start").status_code == 200
    replay_full = client.get(f"/games/{g_a}/replay").json()
    assert replay_full["total_events"] >= 6

    # Game A and Game B states must remain completely unchanged
    assert client.get(f"/games/{g_a}").json() == final_a
    assert client.get(f"/games/{g_b}").json() == snap_b_before

    # Analytics reflects only completed Game A (1) + 1 saved experiment, excluding incomplete Game B (1)
    dash = client.get("/analytics/dashboard", headers={"X-Player-Id": "audit_user"}).json()
    assert dash["metrics"]["total_games_played"] == 1
    assert dash["metrics"]["quantum_games"] == 1
    assert dash["metrics"]["experiment_count"] == 1
    assert dash["metrics"]["incomplete_games_excluded"] == 1

    # Report generation + PDF/CSV export
    rep = client.get(f"/analytics/reports/{exp_id}", headers={"X-Player-Id": "audit_user"})
    assert rep.status_code == 200
    pdf = client.get(
        f"/analytics/reports/{exp_id}/export?format=pdf",
        headers={"X-Player-Id": "audit_user"},
    )
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-1.4")


def test_security_validation_and_openapi_frontend_contract(tmp_path: Path, monkeypatch) -> None:
    # 1. Production CORS hardening
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CORS_ORIGINS", "*,https://quantum.example.com")
    prod_settings = load_settings()
    assert "*" not in prod_settings.cors_origins
    assert prod_settings.cors_origins == ["https://quantum.example.com"]
    assert prod_settings.cors_allow_credentials is True

    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("CORS_ORIGINS", raising=False)

    client = _client_with_db(tmp_path / "sec.db")

    # 2. Player ID validation rejects SQLi/path-traversal payloads cleanly
    for bad_pid in ["../secret", "alice; DROP TABLE game_records;", "a" * 80]:
        res = client.get("/analytics/dashboard", headers={"X-Player-Id": bad_pid})
        assert res.status_code == 400

    # 3. Invalid inputs return structured 4xx instead of 500
    assert client.post("/games", json={"mode": "invalid_mode"}).status_code == 422
    assert client.post("/games/missing-id/move", json={"cell_a": 0, "cell_b": 1}).status_code == 404
    assert (
        client.post(
            "/experiments/run",
            json={
                "num_qubits": 1,
                "initial_states": ["0"],
                "gate_sequence": [{"gate": "EXEC_SHELL", "target": 0}],
            },
        ).status_code
        == 400
    )

    # 4. OpenAPI route presence check matching every endpoint used in frontend/src/api.js
    schema = client.get("/openapi.json").json()
    paths = set(schema["paths"].keys())
    expected_paths = {
        "/health",
        "/games",
        "/games/{game_id}",
        "/games/{game_id}/reset",
        "/games/{game_id}/move",
        "/games/{game_id}/circuit",
        "/games/{game_id}/quantum-state",
        "/games/{game_id}/bloch-sphere",
        "/games/{game_id}/bloch-sphere/gate-demo",
        "/games/{game_id}/circuit-execution",
        "/games/{game_id}/circuit-execution/step/{step}",
        "/games/{game_id}/simulate-measurement",
        "/games/{game_id}/simulate-noise",
        "/games/{game_id}/replay",
        "/games/{game_id}/replay/start",
        "/games/{game_id}/replay/events/{event_index}",
        "/replays",
        "/replay",
        "/replay/start",
        "/replay/events/{event_index}",
        "/rooms",
        "/rooms/{room_code}/join",
        "/rooms/{room_code}",
        "/experiments/metadata",
        "/experiments/preview",
        "/experiments/run",
        "/experiments/compare",
        "/experiments",
        "/experiments/{experiment_id}",
        "/experiments/{experiment_id}/execute",
        "/learning/modules",
        "/learning/modules/{lesson_id}",
        "/learning/modules/{lesson_id}/run",
        "/learning/modules/{lesson_id}/quiz",
        "/learning/progress/reset",
        "/analytics/dashboard",
        "/analytics/reports",
        "/analytics/reports/{experiment_id}",
        "/analytics/reports/{experiment_id}/export",
    }
    missing = expected_paths - paths
    assert not missing, f"Missing API routes: {missing}"


def test_performance_latency_benchmarks(tmp_path: Path) -> None:
    client = _client_with_db(tmp_path / "perf.db")

    # 1. Quantum move + Qiskit cycle collapse latency
    gid = client.post("/games", json={"mode": "quantum"}).json()["game_id"]
    for ca, cb in [(0, 1), (3, 4), (1, 2), (4, 5)]:
        assert client.post(f"/games/{gid}/move", json={"cell_a": ca, "cell_b": cb}).status_code == 200

    t0 = time.perf_counter()
    collapse_resp = client.post(f"/games/{gid}/move", json={"cell_a": 2, "cell_b": 0})
    collapse_ms = (time.perf_counter() - t0) * 1000.0
    assert collapse_resp.status_code == 200
    assert collapse_ms < 2000.0

    # 2. Experiment Studio 3-qubit GHZ + depolarizing noise (1024 shots)
    t1 = time.perf_counter()
    exp_resp = client.post(
        "/experiments/run",
        json={
            "num_qubits": 3,
            "initial_states": ["0", "0", "0"],
            "gate_sequence": [
                {"gate": "H", "target": 0},
                {"gate": "CX", "control": 0, "target": 1},
                {"gate": "CX", "control": 1, "target": 2},
            ],
            "measurement_basis": "Z",
            "shots": 1024,
            "seed": 42,
            "noise": {"enabled": True, "channel": "depolarizing", "probability": 0.05},
        },
    )
    exp_ms = (time.perf_counter() - t1) * 1000.0
    assert exp_resp.status_code == 200
    assert exp_ms < 3000.0

    # 3. Analytics Dashboard query latency
    t2 = time.perf_counter()
    dash_resp = client.get("/analytics/dashboard")
    dash_ms = (time.perf_counter() - t2) * 1000.0
    assert dash_resp.status_code == 200
    assert dash_ms < 500.0
