"""Tests for ReplayService, immutable historical snapshots, and Replay REST API."""

from __future__ import annotations

import copy
from dataclasses import FrozenInstanceError
import math

from fastapi.testclient import TestClient
import pytest

from main import create_app
from replay_service import ReplayEventNotFoundError, ReplayNotFoundError, ReplayService


def _play_winning_quantum_game(client: TestClient, game_id: str) -> dict:
    """Play a deterministic 5-move quantum game where Player X wins on [0, 1, 2]."""
    client.post(f"/games/{game_id}/move", json={"cell_a": 0, "cell_b": 1})  # X1
    client.post(f"/games/{game_id}/move", json={"cell_a": 3, "cell_b": 4})  # O2
    client.post(f"/games/{game_id}/move", json={"cell_a": 1, "cell_b": 2})  # X3
    client.post(f"/games/{game_id}/move", json={"cell_a": 4, "cell_b": 5})  # O4
    res = client.post(f"/games/{game_id}/move", json={"cell_a": 2, "cell_b": 0})  # X5 -> collapse + win
    assert res.status_code == 200
    return res.json()


def test_replay_records_all_immutable_events_in_order() -> None:
    app = create_app()
    client = TestClient(app)
    gid = client.post("/games").json()["game_id"]

    final_state = _play_winning_quantum_game(client, gid)
    assert final_state["winner"] == "X"
    assert final_state["game_over"] is True

    replay = client.get(f"/games/{gid}/replay").json()
    assert replay["game_id"] == gid
    assert replay["is_immutable"] is True
    assert replay["total_moves"] == 5
    assert replay["winner"] == "X"
    assert replay["winning_line"] == [0, 1, 2]
    assert replay["game_over"] is True

    events = replay["events"]
    assert [e["event_index"] for e in events] == list(range(len(events)))

    event_types = {e["event_type"] for e in events}
    # All required quantum event categories must be recorded
    assert {
        "player_turn",
        "move_selection",
        "gate_operation",
        "entanglement_change",
        "cycle_detected",
        "measurement",
        "collapse_result",
        "game_win",
    }.issubset(event_types)

    # First event is game start (move 0, player X), last event is game_win
    assert events[0]["event_type"] == "player_turn"
    assert events[0]["move_id"] == 0
    assert events[0]["player"] == "X"
    assert events[-1]["event_type"] == "game_win"
    assert events[-1]["player"] == "X"
    assert events[-1]["details"]["winning_line"] == [0, 1, 2]

    # Verify move milestones cover Start + Moves 1..5
    milestones = replay["move_milestones"]
    assert [m["move_id"] for m in milestones] == [0, 1, 2, 3, 4, 5]
    assert milestones[5]["has_collapse"] is True
    assert milestones[5]["has_outcome"] is True


def test_replay_preserves_historical_snapshots_and_quantum_states_without_final_board_reconstruction() -> None:
    app = create_app()
    client = TestClient(app)
    gid = client.post("/games").json()["game_id"]

    _play_winning_quantum_game(client, gid)

    replay = client.get(f"/games/{gid}/replay").json()
    events = replay["events"]

    # Locate Move 1's entanglement_change event (after 5 gates, before Move 2 or final collapse)
    move1_entangle = next(
        e for e in events if e["move_id"] == 1 and e["event_type"] == "entanglement_change"
    )
    snap1 = move1_entangle["snapshot"]

    # At Move 1, board was STILL completely empty, only edge (0, 1) existed, depth was 5!
    assert snap1["classical_marks"] == [None] * 9
    assert snap1["move_count"] == 1
    assert snap1["winner"] is None
    assert snap1["game_over"] is False
    assert snap1["graph"]["edges"] == [
        {"source": 0, "target": 1, "move_id": 1, "player": "X"}
    ]
    assert snap1["circuit"]["depth"] == 5
    assert len(snap1["circuit"]["operations"]) == 5

    # Fetch individual event & verify exact historical Qiskit quantum state at Move 1
    evt1_detail = client.get(
        f"/games/{gid}/replay/events/{move1_entangle['event_index']}"
    ).json()
    qstate1 = evt1_detail["quantum_state"]
    assert qstate1 is not None
    assert qstate1["is_pure"] is True
    assert qstate1["inspected_qubit_labels"] == ["q0", "q1", "m0"]
    probs1 = {b["binary"]: b["probability"] for b in qstate1["basis_states"]}
    assert math.isclose(probs1["010"], 0.5, abs_tol=1e-12)
    assert math.isclose(probs1["101"], 0.5, abs_tol=1e-12)

    # Verify cycle_detected snapshot still has uncollapsed board + cycle_nodes highlighted
    cycle_evt = next(e for e in events if e["event_type"] == "cycle_detected")
    assert cycle_evt["snapshot"]["classical_marks"] == [None] * 9
    assert set(cycle_evt["snapshot"]["cycle_nodes"]) == {0, 1, 2}
    assert len(cycle_evt["snapshot"]["graph"]["edges"]) == 5

    # Verify measurement event recorded bitstring and collapse_result updated classical marks
    meas_evt = next(e for e in events if e["event_type"] == "measurement")
    collapse_evt = next(e for e in events if e["event_type"] == "collapse_result")
    assert meas_evt["details"]["bitstring"] == collapse_evt["details"]["bitstring"]
    assert collapse_evt["snapshot"]["classical_marks"][0:3] == ["X", "X", "X"]
    assert len(collapse_evt["snapshot"]["graph"]["edges"]) == 2  # {3,4} and {4,5} remain


def test_disjoint_collapses_preserve_independent_historical_bitstrings() -> None:
    app = create_app()
    client = TestClient(app)
    gid = client.post("/games").json()["game_id"]

    # Collapse 1 on {0, 1}
    client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 1})
    client.post(f"/games/{gid}/move", json={"cell_a": 0, "cell_b": 1})

    # Collapse 2 on {3, 4, 5}
    client.post(f"/games/{gid}/move", json={"cell_a": 3, "cell_b": 4})
    client.post(f"/games/{gid}/move", json={"cell_a": 4, "cell_b": 5})
    client.post(f"/games/{gid}/move", json={"cell_a": 5, "cell_b": 3})

    replay = client.get(f"/games/{gid}/replay").json()
    measurements = [e for e in replay["events"] if e["event_type"] == "measurement"]
    assert len(measurements) == 2

    # Inspecting the FIRST measurement event after Collapse 2 must use Collapse 1's own snapshot & circuit
    first_meas = client.get(
        f"/games/{gid}/replay/events/{measurements[0]['event_index']}"
    ).json()
    assert first_meas["snapshot"]["move_count"] == 2
    assert len(first_meas["snapshot"]["circuit"]["operations"]) == 12  # 2*5 + 2 measurements
    assert first_meas["quantum_state"]["is_pure"] is True


def test_replay_draw_event_and_classical_mode_replay() -> None:
    app = create_app()
    client = TestClient(app)

    # Classical draw game
    cgid = client.post("/games", json={"mode": "classical", "opponent": "human"}).json()["game_id"]
    for cell in [0, 1, 2, 4, 3, 5, 7, 6, 8]:
        client.post(f"/games/{cgid}/move", json={"cell": cell})

    creplay = client.get(f"/games/{cgid}/replay").json()
    assert creplay["mode"] == "classical"
    assert creplay["winner"] == "DRAW"
    assert creplay["events"][-1]["event_type"] == "game_draw"
    assert creplay["events"][-1]["snapshot"]["game_over"] is True

    evt0 = client.get(f"/games/{cgid}/replay/events/0").json()
    assert evt0["quantum_state"] is None


def test_replay_immutability_and_non_mutation_of_completed_game() -> None:
    app = create_app()
    client = TestClient(app)
    gid = client.post("/games").json()["game_id"]

    _play_winning_quantum_game(client, gid)

    # Capture complete completed-game state before replay
    before_game = copy.deepcopy(client.get(f"/games/{gid}").json())
    before_circuit = copy.deepcopy(client.get(f"/games/{gid}/circuit").json())
    before_qstate = copy.deepcopy(client.get(f"/games/{gid}/quantum-state?qubits=0,1,2").json())

    # Replay from beginning and retrieve every single event
    start_payload = client.get(f"/games/{gid}/replay/start").json()
    assert start_payload["current_event_index"] == 0
    assert start_payload["current_event"]["snapshot"]["move_count"] == 0

    total = start_payload["total_events"]
    for idx in range(total):
        ev = client.get(f"/games/{gid}/replay/events/{idx}").json()
        assert ev["event_index"] == idx

    # Verify completed game was NOT altered in any way
    after_game = client.get(f"/games/{gid}").json()
    after_circuit = client.get(f"/games/{gid}/circuit").json()
    after_qstate = client.get(f"/games/{gid}/quantum-state?qubits=0,1,2").json()

    assert after_game == before_game
    assert after_circuit == before_circuit
    assert after_qstate == before_qstate

    # Verify Python-level immutability inside ReplayService
    replay_svc: ReplayService = app.state.replay_service
    raw_event = replay_svc._timelines[gid][1]
    with pytest.raises(FrozenInstanceError):
        raw_event.move_id = 999  # type: ignore[misc]
    with pytest.raises(TypeError):
        raw_event.details["cell_a"] = 8  # type: ignore[index]
    with pytest.raises(TypeError):
        raw_event.snapshot.classical_marks[0] = "O"  # type: ignore[index]


def test_replay_session_isolation_and_error_handling() -> None:
    app = create_app()
    client = TestClient(app)

    g1 = client.post("/games").json()["game_id"]
    g2 = client.post("/games").json()["game_id"]

    client.post(f"/games/{g1}/move", json={"cell_a": 0, "cell_b": 4})
    client.post(f"/games/{g2}/move", json={"cell_a": 6, "cell_b": 8})

    r1 = client.get(f"/games/{g1}/replay").json()
    r2 = client.get(f"/games/{g2}/replay").json()
    assert r1["game_id"] == g1
    assert r2["game_id"] == g2
    assert r1["events"][-1]["snapshot"]["graph"]["edges"][0]["source"] == 0
    assert r2["events"][-1]["snapshot"]["graph"]["edges"][0]["source"] == 6

    # Invalid game IDs and event indices
    assert client.get("/games/missing-id/replay").status_code == 404
    assert client.get("/games/missing-id/replay/start").status_code == 404
    assert client.get("/games/missing-id/replay/events/0").status_code == 404
    assert client.get(f"/games/{g1}/replay/events/999").status_code == 404
    assert client.get(f"/games/{g1}/replay/events/-1").status_code == 404

    # Direct ReplayService error checks
    from classical_engine import ClassicalTicTacToeEngine

    svc = ReplayService()
    with pytest.raises(ReplayNotFoundError):
        svc.get_replay("nope")
    svc.initialize_game("g", ClassicalTicTacToeEngine(), mode="classical")
    with pytest.raises(ReplayEventNotFoundError):
        svc.get_event("g", 5)


def test_legacy_replay_endpoints_ai_replay_and_replays_listing() -> None:
    app = create_app()
    client = TestClient(app)

    # Legacy default session replay
    client.post("/new-game")
    client.post("/move", json={"cell_a": 0, "cell_b": 1})

    legacy_replay = client.get("/replay").json()
    assert legacy_replay["game_id"] == "default"
    assert legacy_replay["total_moves"] == 1

    legacy_evt = client.get("/replay/events/1").json()
    assert legacy_evt["game_id"] == "default"
    assert legacy_evt["event_index"] == 1

    # AI session replay records both human and AI moves
    ai_game = client.post(
        "/games",
        json={"mode": "quantum", "opponent": "ai", "difficulty": "beginner", "ai_seed": 42},
    ).json()
    ai_gid = ai_game["game_id"]
    after_ai = client.post(f"/games/{ai_gid}/move", json={"cell_a": 0, "cell_b": 1}).json()
    assert after_ai["move_count"] == 2  # Human move 1 + AI move 2

    ai_replay = client.get(f"/games/{ai_gid}/replay").json()
    assert ai_replay["total_moves"] == 2
    assert [m["move_id"] for m in ai_replay["move_milestones"]] == [0, 1, 2]

    # /replays lists all recorded games
    replays_list = client.get("/replays").json()
    listed_ids = {r["game_id"] for r in replays_list["replays"]}
    assert {"default", ai_gid}.issubset(listed_ids)
