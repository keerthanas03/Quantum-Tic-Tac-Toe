"""Integration tests for private rooms, security, and two independent WebSocket sessions."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest
from starlette.websockets import WebSocketDisconnect

from main import create_app


def _drain_until_room_state(ws, predicate) -> dict:
    """Read WebSocket frames until a room_state message satisfies predicate."""
    for _ in range(10):
        msg = ws.receive_json()
        if msg.get("type") == "room_state" and predicate(msg):
            return msg
    raise AssertionError("Expected room_state matching predicate was not received.")


def test_room_creation_security_and_cross_room_isolation() -> None:
    client = TestClient(create_app())

    r1 = client.post("/rooms", json={"mode": "quantum", "player_name": "Alice"})
    r2 = client.post("/rooms", json={"mode": "classical", "player_name": "Bob"})
    assert r1.status_code == 201 and r2.status_code == 201

    d1, d2 = r1.json(), r2.json()
    code1, tok_x1 = d1["room_code"], d1["player_token"]
    code2, tok_x2 = d2["room_code"], d2["player_token"]
    assert code1 != code2
    assert len(code1) == 6
    assert d1["player_symbol"] == "X"

    # Unauthorized room access must be rejected
    assert client.get(f"/rooms/{code1}").status_code == 401
    assert client.get(f"/rooms/{code1}", headers={"X-Player-Token": "wrong"}).status_code == 403
    # Token from Room 2 cannot read Room 1
    assert client.get(f"/rooms/{code1}", headers={"X-Player-Token": tok_x2}).status_code == 403
    assert client.get("/rooms/NOPE99", headers={"X-Player-Token": tok_x1}).status_code == 404

    # Player O joins Room 1; a 3rd player is rejected with 409 Conflict
    j1 = client.post(f"/rooms/{code1}/join", json={"player_name": "Charlie"})
    assert j1.status_code == 200
    assert j1.json()["player_symbol"] == "O"
    assert client.post(f"/rooms/{code1}/join", json={"player_name": "Eve"}).status_code == 409

    # WebSocket rejects missing/unauthorized tokens and unknown rooms
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/rooms/{code1}?token={tok_x2}"):
            pass
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/rooms/NOPE99?token=abc"):
            pass


def test_two_independent_websocket_sessions_gameplay_reconnect_and_rematch() -> None:
    client = TestClient(create_app())

    host = client.post("/rooms", json={"mode": "quantum", "player_name": "Alice"}).json()
    code = host["room_code"]
    tok_x = host["player_token"]

    with client.websocket_connect(f"/ws/rooms/{code}?token={tok_x}") as ws_x:
        init_x = ws_x.receive_json()
        assert init_x["type"] == "room_state"
        assert init_x["room"]["status"] == "waiting_for_opponent"
        assert init_x["room"]["players"]["X"]["connected"] is True

        # Moving before opponent joins is rejected
        ws_x.send_json({"type": "move", "cell_a": 0, "cell_b": 1})
        err_wait = ws_x.receive_json()
        assert err_wait["type"] == "error"
        assert "Waiting for opponent" in err_wait["detail"]

        # Second independent player joins over REST and connects via second WebSocket
        guest = client.post(f"/rooms/{code}/join", json={"player_name": "Bob"}).json()
        tok_o = guest["player_token"]

        with client.websocket_connect(f"/ws/rooms/{code}?token={tok_o}") as ws_o:
            active_x = _drain_until_room_state(
                ws_x, lambda m: m["room"]["status"] == "active"
            )
            active_o = _drain_until_room_state(
                ws_o, lambda m: m["room"]["status"] == "active"
            )
            assert active_x["room"]["players"]["O"]["connected"] is True
            assert active_o["room"]["players"]["X"]["connected"] is True

            # Out-of-turn move by O on X's turn must be rejected
            ws_o.send_json({"type": "move", "cell_a": 3, "cell_b": 4})
            err_turn = ws_o.receive_json()
            assert err_turn["type"] == "error"
            assert "Out of turn" in err_turn["detail"]

            # Client sends forged board/winner fields -> server ignores them and validates move
            ws_x.send_json(
                {
                    "type": "move",
                    "cell_a": 0,
                    "cell_b": 1,
                    "expected_move_count": 0,
                    "winner": "O",
                    "classical_marks": ["O"] * 9,
                }
            )
            m1_x = _drain_until_room_state(ws_x, lambda m: m["game_state"]["move_count"] == 1)
            m1_o = _drain_until_room_state(ws_o, lambda m: m["game_state"]["move_count"] == 1)
            assert m1_x["game_state"]["winner"] is None
            assert m1_x["game_state"]["classical_marks"] == [None] * 9
            assert m1_x["game_state"] == m1_o["game_state"]

            # Stale duplicate expected_move_count is rejected
            ws_o.send_json({"type": "move", "cell_a": 3, "cell_b": 4, "expected_move_count": 0})
            err_stale = ws_o.receive_json()
            assert err_stale["type"] == "error"
            assert "Duplicate or stale" in err_stale["detail"]

            # Valid move by O
            ws_o.send_json({"type": "move", "cell_a": 3, "cell_b": 4, "expected_move_count": 1})
            _drain_until_room_state(ws_x, lambda m: m["game_state"]["move_count"] == 2)
            _drain_until_room_state(ws_o, lambda m: m["game_state"]["move_count"] == 2)

        # ws_o disconnected: ws_x receives disconnect presence update
        disc_x = _drain_until_room_state(
            ws_x, lambda m: m["room"]["status"] == "player_disconnected"
        )
        assert disc_x["room"]["players"]["O"]["connected"] is False

        # Player O reconnects with their token and finishes the game
        with client.websocket_connect(f"/ws/rooms/{code}?token={tok_o}") as ws_o_re:
            re_x = _drain_until_room_state(ws_x, lambda m: m["room"]["status"] == "active")
            re_o = _drain_until_room_state(ws_o_re, lambda m: m["room"]["status"] == "active")
            assert re_o["game_state"]["move_count"] == 2
            assert re_x["room"]["players"]["O"]["connected"] is True

            # Finish X's winning loop: X(1,2) -> O(4,5) -> X(2,0)
            ws_x.send_json({"type": "move", "cell_a": 1, "cell_b": 2})
            _drain_until_room_state(ws_x, lambda m: m["game_state"]["move_count"] == 3)
            _drain_until_room_state(ws_o_re, lambda m: m["game_state"]["move_count"] == 3)

            ws_o_re.send_json({"type": "move", "cell_a": 4, "cell_b": 5})
            _drain_until_room_state(ws_x, lambda m: m["game_state"]["move_count"] == 4)
            _drain_until_room_state(ws_o_re, lambda m: m["game_state"]["move_count"] == 4)

            ws_x.send_json({"type": "move", "cell_a": 2, "cell_b": 0})
            win_x = _drain_until_room_state(ws_x, lambda m: m["game_state"]["game_over"])
            win_o = _drain_until_room_state(ws_o_re, lambda m: m["game_state"]["game_over"])
            assert win_x["game_state"]["winner"] == "X"
            assert win_o["game_state"]["winner"] == "X"
            assert win_x["room"]["status"] == "finished"

            # Rematch: X votes -> pending (1/2), O votes -> both reset cleanly
            ws_x.send_json({"type": "rematch"})
            vote1_o = _drain_until_room_state(
                ws_o_re, lambda m: m["room"]["rematch_votes"] == ["X"]
            )
            assert vote1_o["game_state"]["move_count"] == 5

            ws_o_re.send_json({"type": "rematch"})
            reset_x = _drain_until_room_state(ws_x, lambda m: m["game_state"]["move_count"] == 0)
            reset_o = _drain_until_room_state(ws_o_re, lambda m: m["game_state"]["move_count"] == 0)
            assert reset_x["game_state"]["winner"] is None
            assert reset_o["room"]["rematch_votes"] == []
            assert reset_x["room"]["status"] == "active"
