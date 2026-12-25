"""Tests for Analytics Dashboard, SQLite persistence, player isolation, and PDF/CSV reports."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import Settings
from main import create_app


def _make_client(db_path: Path) -> TestClient:
    app = create_app(
        Settings(
            app_env="testing",
            cors_origins=["http://localhost:5173"],
            cors_allow_credentials=True,
            analytics_db_path=str(db_path),
        )
    )
    return TestClient(app)


def _play_classical_x_win(client: TestClient, game_id: str) -> dict:
    # X: 0, O: 3, X: 1, O: 4, X: 2
    last = {}
    for cell in [0, 3, 1, 4, 2]:
        res = client.post(
            f"/games/{game_id}/move",
            json={"cell": cell},
        )
        assert res.status_code == 200, res.text
        last = res.json()
    assert last["winner"] == "X"
    return last


def test_empty_state_and_incomplete_games_excluded(tmp_path: Path) -> None:
    db_path = tmp_path / "analytics.db"
    client = _make_client(db_path)

    # Empty state for brand new player
    empty = client.get("/analytics/dashboard", headers={"X-Player-Id": "alice"}).json()
    assert empty["has_data"] is False
    assert "No completed games" in empty["empty_state_message"]
    assert empty["metrics"]["total_games_played"] == 0
    assert empty["metrics"]["experiment_count"] == 0

    # Incomplete solo game should NOT increment total_games_played
    created = client.post(
        "/games",
        headers={"X-Player-Id": "alice"},
        json={"mode": "quantum", "opponent": "human"},
    ).json()
    gid = created["game_id"]
    move = client.post(
        f"/games/{gid}/move",
        json={"cell_a": 0, "cell_b": 1},
    )
    assert move.status_code == 200, move.text

    dash = client.get("/analytics/dashboard", headers={"X-Player-Id": "alice"}).json()
    assert dash["has_data"] is False
    assert dash["metrics"]["total_games_played"] == 0
    assert dash["metrics"]["incomplete_games_excluded"] == 1


def test_real_game_metrics_ai_multiplayer_and_deduplication(tmp_path: Path) -> None:
    db_path = tmp_path / "analytics.db"
    client = _make_client(db_path)

    # 1. Classical solo win + reset rematch win (should count as 2 distinct rounds)
    g1 = client.post(
        "/games",
        headers={"X-Player-Id": "alice"},
        json={"mode": "classical", "opponent": "human"},
    ).json()["game_id"]
    _play_classical_x_win(client, g1)

    client.post(f"/games/{g1}/reset")
    _play_classical_x_win(client, g1)

    # 2. Classical AI match until completion
    ai_game = client.post(
        "/games",
        headers={"X-Player-Id": "alice"},
        json={"mode": "classical", "opponent": "ai", "difficulty": "beginner", "ai_seed": 7},
    ).json()["game_id"]
    state = client.get(f"/games/{ai_game}").json()
    while state["winner"] is None:
        played = False
        for cell in range(9):
            resp = client.post(
                f"/games/{ai_game}/move",
                json={"cell": cell},
            )
            if resp.status_code == 200:
                state = resp.json()
                played = True
                break
        assert played

    # 3. Quantum solo game triggering cycle collapses & measurements automatically
    q_game = client.post(
        "/games",
        headers={"X-Player-Id": "alice"},
        json={"mode": "quantum", "opponent": "human"},
    ).json()["game_id"]
    q_state = client.get(f"/games/{q_game}").json()
    # Play pairs from available non-collapsed cells until winner is decided
    while q_state["winner"] is None:
        free = [
            idx
            for idx, mark in enumerate(q_state["classical_marks"])
            if mark is None
        ]
        if len(free) >= 2:
            c1, c2 = free[0], free[1]
        else:
            c1, c2 = free[0], free[0]
        resp = client.post(
            f"/games/{q_game}/move",
            json={"cell_a": c1, "cell_b": c2},
        )
        assert resp.status_code == 200, resp.text
        q_state = resp.json()

    # 4. Multiplayer room between alice (X) and bob (O) over WebSocket
    room_x = client.post(
        "/rooms",
        headers={"X-Player-Id": "alice"},
        json={"mode": "classical", "player_name": "Alice"},
    ).json()
    room_code = room_x["room_code"]
    room_o = client.post(
        f"/rooms/{room_code}/join",
        headers={"X-Player-Id": "bob"},
        json={"player_name": "Bob"},
    ).json()

    with (
        client.websocket_connect(
            f"/ws/rooms/{room_code}?token={room_x['player_token']}"
        ) as ws_x,
        client.websocket_connect(
            f"/ws/rooms/{room_code}?token={room_o['player_token']}"
        ) as ws_o,
    ):
        def _drain_move(ws, target_count: int) -> None:
            for _ in range(10):
                msg = ws.receive_json()
                if msg.get("type") == "room_state" and msg["game_state"]["move_count"] == target_count:
                    return
            raise AssertionError(f"Never received move_count={target_count}")

        _drain_move(ws_x, 0)
        _drain_move(ws_o, 0)
        for idx, (ws, cell) in enumerate(
            [
                (ws_x, 0),
                (ws_o, 3),
                (ws_x, 1),
                (ws_o, 4),
                (ws_x, 2),
            ],
            start=1,
        ):
            ws.send_json({"type": "move", "cell": cell})
            _drain_move(ws_x, idx)
            _drain_move(ws_o, idx)

    alice_dash = client.get("/analytics/dashboard", headers={"X-Player-Id": "alice"}).json()
    m_alice = alice_dash["metrics"]
    assert m_alice["total_games_played"] == 5  # 2 classical + 1 ai + 1 quantum + 1 room
    assert m_alice["classical_games"] == 4
    assert m_alice["quantum_games"] == 1
    assert m_alice["ai_matches"] == 1
    assert m_alice["multiplayer_matches"] == 1
    assert m_alice["wins"] + m_alice["losses"] + m_alice["draws"] == 5
    assert m_alice["total_quantum_moves"] > 0
    assert m_alice["entanglement_events"] == m_alice["total_quantum_moves"]
    assert m_alice["measurement_events"] > 0
    assert m_alice["collapse_events"] == m_alice["measurement_events"]

    bob_dash = client.get("/analytics/dashboard", headers={"X-Player-Id": "bob"}).json()
    m_bob = bob_dash["metrics"]
    assert m_bob["total_games_played"] == 1
    assert m_bob["multiplayer_matches"] == 1
    assert m_bob["losses"] == 1
    assert m_bob["wins"] == 0


def test_same_player_multiplayer_no_double_count_and_restart_persistence(tmp_path: Path) -> None:
    db_path = tmp_path / "analytics.db"
    client1 = _make_client(db_path)

    # Same player plays both seats in a room -> must count once, not twice
    room_x = client1.post(
        "/rooms",
        headers={"X-Player-Id": "solo_tester"},
        json={"mode": "classical"},
    ).json()
    code = room_x["room_code"]
    room_o = client1.post(
        f"/rooms/{code}/join",
        headers={"X-Player-Id": "solo_tester"},
        json={},
    ).json()

    with (
        client1.websocket_connect(
            f"/ws/rooms/{code}?token={room_x['player_token']}"
        ) as ws_x,
        client1.websocket_connect(
            f"/ws/rooms/{code}?token={room_o['player_token']}"
        ) as ws_o,
    ):
        def _drain_move(ws, target_count: int) -> None:
            for _ in range(10):
                msg = ws.receive_json()
                if msg.get("type") == "room_state" and msg["game_state"]["move_count"] == target_count:
                    return
            raise AssertionError(f"Never received move_count={target_count}")

        _drain_move(ws_x, 0)
        _drain_move(ws_o, 0)
        for idx, (ws, cell) in enumerate(
            [
                (ws_x, 0),
                (ws_o, 3),
                (ws_x, 1),
                (ws_o, 4),
                (ws_x, 2),
            ],
            start=1,
        ):
            ws.send_json({"type": "move", "cell": cell})
            _drain_move(ws_x, idx)
            _drain_move(ws_o, idx)

    # Save an experiment for solo_tester
    exp = client1.post(
        "/experiments",
        headers={"X-Player-Id": "solo_tester"},
        json={
            "name": "Noisy Bell Pair",
            "description": "Bell state with depolarizing noise.",
            "execute": True,
            "config": {
                "num_qubits": 2,
                "initial_states": ["0", "0"],
                "gate_sequence": [
                    {"gate": "H", "target": 0},
                    {"gate": "CX", "control": 0, "target": 1},
                ],
                "measurement_basis": "Z",
                "shots": 256,
                "seed": 42,
                "noise": {"enabled": True, "channel": "depolarizing", "probability": 0.08},
            },
        },
    )
    assert exp.status_code == 201, exp.text
    exp_id = exp.json()["experiment_id"]

    # Restart app pointing to the exact same SQLite DB
    client2 = _make_client(db_path)
    dash = client2.get("/analytics/dashboard", headers={"X-Player-Id": "solo_tester"}).json()
    assert dash["metrics"]["total_games_played"] == 1
    assert dash["metrics"]["multiplayer_matches"] == 1
    assert dash["metrics"]["experiment_count"] == 1

    # Reopening experiment from studio works after restart
    reopened = client2.get(
        f"/experiments/{exp_id}",
        headers={"X-Player-Id": "solo_tester"},
    )
    assert reopened.status_code == 200
    assert reopened.json()["name"] == "Noisy Bell Pair"


def test_player_isolation_date_filtering_and_report_pdf_csv_export(tmp_path: Path) -> None:
    db_path = tmp_path / "analytics.db"
    app = create_app(
        Settings(
            app_env="testing",
            cors_origins=["http://localhost:5173"],
            cors_allow_credentials=True,
            analytics_db_path=str(db_path),
        )
    )
    client = TestClient(app)

    # Create experiment under alice
    created = client.post(
        "/experiments",
        headers={"X-Player-Id": "alice"},
        json={
            "name": "GHZ-3 Verification",
            "description": "Three-qubit entanglement benchmark.",
            "execute": True,
            "config": {
                "num_qubits": 3,
                "initial_states": ["0", "0", "0"],
                "gate_sequence": [
                    {"gate": "H", "target": 0},
                    {"gate": "CX", "control": 0, "target": 1},
                    {"gate": "CX", "control": 1, "target": 2},
                ],
                "measurement_basis": "Z",
                "shots": 512,
                "seed": 11,
                "noise": {"enabled": False, "channel": "depolarizing", "probability": 0.0},
            },
        },
    ).json()
    exp_id = created["experiment_id"]

    # Bob cannot see or export Alice's experiment
    assert (
        client.get("/analytics/reports", headers={"X-Player-Id": "bob"}).json()["count"]
        == 0
    )
    assert (
        client.get(f"/analytics/reports/{exp_id}", headers={"X-Player-Id": "bob"}).status_code
        == 404
    )
    assert (
        client.get(f"/experiments/{exp_id}", headers={"X-Player-Id": "bob"}).status_code
        == 404
    )

    # Report payload contains all required fields derived from Qiskit data
    report = client.get(
        f"/analytics/reports/{exp_id}",
        headers={"X-Player-Id": "alice"},
    )
    assert report.status_code == 200, report.text
    rdata = report.json()
    assert rdata["experiment_configuration"]["num_qubits"] == 3
    assert len(rdata["initial_quantum_state"]) == 3
    assert len(rdata["circuit_operations"]["operations"]) == 3
    assert rdata["measurement_settings"]["shots"] == 512
    assert rdata["noise_configuration"]["enabled"] is False
    assert abs(rdata["theoretical_probabilities"]["000"] - 0.5) < 1e-6
    assert abs(rdata["theoretical_probabilities"]["111"] - 0.5) < 1e-6
    assert sum(rdata["observed_measurement_results"]["observed_counts"].values()) == 512
    assert len(rdata["conclusions"]) >= 2

    # CSV export
    csv_resp = client.get(
        f"/analytics/reports/{exp_id}/export?format=csv",
        headers={"X-Player-Id": "alice"},
    )
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "attachment;" in csv_resp.headers["content-disposition"]
    assert "GHZ-3 Verification" in csv_resp.text
    assert "|000⟩" in csv_resp.text or "|000>" in csv_resp.text

    # PDF export
    pdf_resp = client.get(
        f"/analytics/reports/{exp_id}/export?format=pdf",
        headers={"X-Player-Id": "alice"},
    )
    assert pdf_resp.status_code == 200
    assert "application/pdf" in pdf_resp.headers["content-type"]
    assert ".pdf" in pdf_resp.headers["content-disposition"]
    assert pdf_resp.content.startswith(b"%PDF-1.4")
    assert b"%%EOF" in pdf_resp.content
    assert b"GHZ-3 Verification" in pdf_resp.content

    # Date filtering check
    today = datetime.now(timezone.utc).date().isoformat()
    tomorrow = (datetime.now(timezone.utc).date() + timedelta(days=2)).isoformat()
    in_range = client.get(
        f"/analytics/dashboard?start_date={today}&end_date={today}",
        headers={"X-Player-Id": "alice"},
    ).json()
    assert in_range["metrics"]["experiment_count"] == 1

    future_range = client.get(
        f"/analytics/dashboard?start_date={tomorrow}",
        headers={"X-Player-Id": "alice"},
    ).json()
    assert future_range["has_data"] is False
    assert future_range["metrics"]["experiment_count"] == 0

    bad_range = client.get(
        f"/analytics/dashboard?start_date={tomorrow}&end_date={today}",
        headers={"X-Player-Id": "alice"},
    )
    assert bad_range.status_code == 400
