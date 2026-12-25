"""Multiplayer private room REST and WebSocket router."""

from __future__ import annotations

from typing import Any

from fastapi import (
    APIRouter,
    Body,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
    status,
)

from backend.schemas import (
    CreateRoomRequest,
    JoinRoomRequest,
    RoomCredentialsResponse,
    RoomSnapshotResponse,
)
from backend.routers.dependencies import get_player_id
from room_manager import (
    GameRoom,
    OutOfTurnError,
    RoomFullError,
    RoomManager,
    RoomNotFoundError,
    RoomStateError,
    UnauthorizedRoomAccessError,
)
from websocket_manager import WebSocketManager

router = APIRouter(tags=["Multiplayer Rooms"])


def get_room_manager(request: Request) -> RoomManager:
    return request.app.state.room_manager


def get_ws_manager(request: Request) -> WebSocketManager:
    return request.app.state.ws_manager


def _resolve_room_or_404(manager: RoomManager, room_code: str) -> GameRoom:
    try:
        return manager.get_room(room_code)
    except RoomNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _extract_token(
    header_token: str | None,
    query_token: str | None,
) -> str:
    token = header_token or query_token
    if not token:
        raise HTTPException(status_code=401, detail="Player authentication token required.")
    return token


@router.post(
    "/rooms",
    response_model=RoomCredentialsResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_private_room(
    payload: CreateRoomRequest | None = Body(default=None),
    manager: RoomManager = Depends(get_room_manager),
    player_id: str = Depends(get_player_id),
) -> dict[str, Any]:
    """Create a private 2-player room and issue Player X's secret token."""
    mode = payload.mode if payload is not None else "quantum"
    player_name = payload.player_name if payload is not None else None
    room, slot_x = manager.create_room(
        mode=mode,
        player_name=player_name,
        player_id=player_id,
    )
    snap = room.snapshot()
    return {
        "room_code": room.room_code,
        "player_symbol": slot_x.symbol,
        "player_token": slot_x.token,
        **snap,
    }


@router.post("/rooms/{room_code}/join", response_model=RoomCredentialsResponse)
async def join_private_room(
    room_code: str,
    payload: JoinRoomRequest | None = Body(default=None),
    manager: RoomManager = Depends(get_room_manager),
    ws_manager: WebSocketManager = Depends(get_ws_manager),
    player_id: str = Depends(get_player_id),
) -> dict[str, Any]:
    """Join an existing private room as Player O and notify Player X."""
    player_name = payload.player_name if payload is not None else None
    try:
        room, slot_o = manager.join_room(
            room_code,
            player_name=player_name,
            player_id=player_id,
        )
    except RoomNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RoomFullError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    snap = room.snapshot()
    await ws_manager.broadcast_room(room.room_code, {"type": "room_state", **snap})
    return {
        "room_code": room.room_code,
        "player_symbol": slot_o.symbol,
        "player_token": slot_o.token,
        **snap,
    }


@router.get("/rooms/{room_code}", response_model=RoomSnapshotResponse)
def get_private_room(
    room_code: str,
    x_player_token: str | None = Header(default=None),
    token: str | None = Query(default=None),
    manager: RoomManager = Depends(get_room_manager),
) -> dict[str, Any]:
    """Fetch authorized room state for a member holding a valid player token."""
    room = _resolve_room_or_404(manager, room_code)
    resolved_token = _extract_token(x_player_token, token)
    try:
        room.authenticate(resolved_token)
    except UnauthorizedRoomAccessError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return room.snapshot()


@router.post("/rooms/{room_code}/rematch", response_model=RoomSnapshotResponse)
async def request_room_rematch(
    room_code: str,
    x_player_token: str | None = Header(default=None),
    token: str | None = Query(default=None),
    manager: RoomManager = Depends(get_room_manager),
    ws_manager: WebSocketManager = Depends(get_ws_manager),
) -> dict[str, Any]:
    """Vote for a rematch; resets and broadcasts when both players agree."""
    room = _resolve_room_or_404(manager, room_code)
    resolved_token = _extract_token(x_player_token, token)
    try:
        _, snap = room.request_rematch(resolved_token)
    except UnauthorizedRoomAccessError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RoomStateError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    await ws_manager.broadcast_room(room.room_code, {"type": "room_state", **snap})
    return snap


@router.websocket("/ws/rooms/{room_code}")
async def room_websocket(
    websocket: WebSocket,
    room_code: str,
    token: str | None = Query(default=None),
) -> None:
    """Real-time authenticated WebSocket channel for 2-player synchronized gameplay."""
    room_manager: RoomManager = websocket.app.state.room_manager
    ws_manager: WebSocketManager = websocket.app.state.ws_manager

    try:
        room = room_manager.get_room(room_code)
        slot = room.authenticate(token)
    except (RoomNotFoundError, UnauthorizedRoomAccessError):
        await websocket.close(code=1008, reason="Unauthorized or invalid room.")
        return

    await ws_manager.connect(room.room_code, slot.symbol, websocket)
    snap = room.set_presence(slot.symbol, True)
    await ws_manager.broadcast_room(room.room_code, {"type": "room_state", **snap})

    try:
        while True:
            raw_msg = await websocket.receive_json()
            if not isinstance(raw_msg, dict):
                await ws_manager.send_personal(
                    websocket,
                    {"type": "error", "detail": "Invalid message payload."},
                )
                continue

            msg_type = raw_msg.get("type")

            if msg_type == "ping":
                await ws_manager.send_personal(websocket, {"type": "pong"})
                continue

            if msg_type == "move":
                # Server ignores any client-submitted board, player, turn, or winner fields.
                try:
                    updated = room.submit_move(
                        token=token or "",
                        cell=raw_msg.get("cell"),
                        cell_a=raw_msg.get("cell_a"),
                        cell_b=raw_msg.get("cell_b"),
                        expected_move_count=raw_msg.get("expected_move_count"),
                    )
                except (
                    UnauthorizedRoomAccessError,
                    OutOfTurnError,
                    RoomStateError,
                    ValueError,
                ) as exc:
                    await ws_manager.send_personal(
                        websocket,
                        {"type": "error", "detail": str(exc)},
                    )
                    continue

                await ws_manager.broadcast_room(
                    room.room_code,
                    {"type": "room_state", **updated},
                )
                continue

            if msg_type == "rematch":
                try:
                    _, updated = room.request_rematch(token or "")
                except (UnauthorizedRoomAccessError, RoomStateError) as exc:
                    await ws_manager.send_personal(
                        websocket,
                        {"type": "error", "detail": str(exc)},
                    )
                    continue

                await ws_manager.broadcast_room(
                    room.room_code,
                    {"type": "room_state", **updated},
                )
                continue

            await ws_manager.send_personal(
                websocket,
                {"type": "error", "detail": f"Unsupported message type '{msg_type}'."},
            )
    except WebSocketDisconnect:
        removed = await ws_manager.disconnect(room.room_code, slot.symbol, websocket)
        if removed:
            snap = room.set_presence(slot.symbol, False)
            await ws_manager.broadcast_room(room.room_code, {"type": "room_state", **snap})
